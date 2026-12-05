"""'Base de datos' en memoria + reglas de dominio reutilizables.

IMPORTANTE: en Vercel (serverless) el disco y la memoria son efimeros: los datos
se reinician cuando la funcion se apaga o se despliega una version nueva.
Para persistencia real, esta capa se cambiaria por una base externa (Supabase,
MongoDB Atlas, Neon...) sin tocar las rutas.
"""
import os
import time
import uuid
from datetime import datetime, timezone

BORRADOR = "BORRADOR"
EN_REVISION = "EN_REVISION"
PUBLICADO = "PUBLICADO"
ARCHIVADO = "ARCHIVADO"

templates: dict[str, dict] = {}
documents: dict[str, dict] = {}
idempotency: dict[str, tuple] = {}  # "alcance:clave" -> (status_code, respuesta)


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid7() -> str:
    """UUID version 7: los primeros 48 bits son el tiempo, asi quedan ordenables."""
    ts = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_a = int.from_bytes(os.urandom(2), "big") & 0x0FFF
    rand_b = int.from_bytes(os.urandom(8), "big") & 0x3FFFFFFFFFFFFFFF
    value = (ts << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    return str(uuid.UUID(int=value))


_TYPE_CHECKS = {
    "STRING": lambda v: isinstance(v, str),
    "INT": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "BOOLEAN": lambda v: isinstance(v, bool),
}


def validate_metadata(contract: list[dict], values: dict) -> list[str]:
    """Compara metadata_values contra el metadata_contract. Devuelve la lista de errores."""
    errores = []
    for rule in contract:
        key = rule["field_key"]
        if key not in values or values[key] is None:
            if rule["is_required"]:
                errores.append(f'Falta el campo obligatorio "{key}"')
            continue
        if not _TYPE_CHECKS[rule["expected_type"]](values[key]):
            errores.append(f'El campo "{key}" debe ser de tipo {rule["expected_type"]}')
    return errores


def has_text_content(blocks: list[dict]) -> bool:
    """True si algun bloque de texto/codigo trae contenido (requisito para pedir revision)."""
    for b in blocks:
        if b["block_type"] in ("HEADING", "PARAGRAPH", "CODE"):
            if any(isinstance(v, str) and v.strip() for v in b["content_payload"].values()):
                return True
    return False


def seed() -> None:
    """Datos iniciales. Garantiza el invariante: siempre existe al menos 1 plantilla
    y exactamente una es la plantilla por defecto."""
    t_blog = {
        "template_id": new_uuid7(),
        "name": "Plantilla Blog Espeleologia",
        "target_type": "BLOG",
        "is_default": True,
        "allow_published_edit": False,
        "metadata_contract": [
            {"field_key": "reading_time", "expected_type": "INT", "is_required": True},
            {"field_key": "canonical_tag", "expected_type": "STRING", "is_required": False},
        ],
        "layout_structure": {"regions": ["header", "main_canvas", "footer"]},
        "created_at": now(),
    }
    t_landing = {
        "template_id": new_uuid7(),
        "name": "Plantilla Perfil Profesional",
        "target_type": "LANDING_PROFESIONAL",
        "is_default": False,
        "allow_published_edit": True,
        "metadata_contract": [
            {"field_key": "headline", "expected_type": "STRING", "is_required": True},
            {"field_key": "contact_email", "expected_type": "STRING", "is_required": True},
            {"field_key": "open_to_work", "expected_type": "BOOLEAN", "is_required": False},
        ],
        "layout_structure": {"regions": ["hero", "about", "projects", "contact"]},
        "created_at": now(),
    }
    templates[t_blog["template_id"]] = t_blog
    templates[t_landing["template_id"]] = t_landing

    doc_id = new_uuid7()
    documents[doc_id] = {
        "document_id": doc_id,
        "title": "Introduccion a la espeleologia",
        "slug": "introduccion-a-la-espeleologia",
        "content_type": "BLOG",
        "status": BORRADOR,
        "template_id": t_blog["template_id"],
        "frozen_template": None,
        "metadata_values": {"reading_time": 4},
        "canvas_blocks": [
            {"block_id": new_uuid7(), "block_type": "HEADING", "order_index": 1,
             "content_payload": {"text": "Que es la espeleologia"}, "style_config": None},
            {"block_id": new_uuid7(), "block_type": "PARAGRAPH", "order_index": 2,
             "content_payload": {"text": "La espeleologia es la ciencia y deporte de explorar cuevas."},
             "style_config": None},
        ],
        "latest_review": None,
        "updated_at": now(),
        "published_at": None,
    }


seed()
