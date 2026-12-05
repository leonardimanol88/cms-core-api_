"""cms-core-api: API de Gestion de Contenido (blog y landing profesional).

Esta API ADMINISTRA contenido (plantillas y documentos). NO lo sirve al publico:
el sitio estatico lo construye otro sistema (pipeline de compilacion).
Ejecutar en local:  python -m uvicorn main:app --reload
Documentacion interactiva (Swagger UI): http://localhost:8000/docs
"""
import os
from copy import deepcopy
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import store
from models import (
    ArchiveOut, BlockIn, ContentType, DocStatus, DocumentCreate, DocumentCreateOut,
    DocumentList, DocumentOut, DocumentUpdate, DocumentUpdateOut, PublishIn, PublishOut,
    ReviewReportIn, ReviewReportOut, SubmitReviewOut, TemplateCreate, TemplateDeleteOut,
    TemplateList, TemplateOut, TemplateUpdate,
)
from store import (
    ARCHIVADO, BORRADOR, EN_REVISION, PUBLICADO, documents, new_uuid7, now, templates,
    validate_metadata,
)

app = FastAPI(
    title="cms-core-api",
    version="1.0.0",
    description=(
        "API de Gestion de Contenido para un blog de espeleologia y una landing profesional. "
        "Administra el ciclo de vida de plantillas y documentos "
        "(BORRADOR -> EN_REVISION -> PUBLICADO -> ARCHIVADO). No sirve contenido al publico."
    ),
)

# --- Configuracion por variables de entorno  -----------------
# CORS_ORIGINS: dominios permitidos separados por coma. En produccion, el dominio real.
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",")]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

# API_KEY: si esta definida, todas las rutas /api/v1 exigen la cabecera X-API-Key.
API_KEY = os.getenv("API_KEY")


def check_api_key(x_api_key: Optional[str] = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="API key invalida o ausente")


api = APIRouter(prefix="/api/v1", dependencies=[Depends(check_api_key)])


# ------------------------------------------------------------------- Utilidades
def replay(key: Optional[str], scope: str):
    """Idempotencia: si ya procesamos esta Idempotency-Key, devolvemos la respuesta original."""
    if key and f"{scope}:{key}" in store.idempotency:
        code, payload = store.idempotency[f"{scope}:{key}"]
        return JSONResponse(status_code=code, content=payload)
    return None


def finish(key: Optional[str], scope: str, code: int, model):
    payload = jsonable_encoder(model)
    if key:
        store.idempotency[f"{scope}:{key}"] = (code, payload)
    return payload


def get_template_or_404(template_id: str) -> dict:
    tpl = templates.get(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="Plantilla no encontrada")
    return tpl


def get_document_or_404(document_id: str) -> dict:
    doc = documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return doc


def slug_taken(slug: str, exclude_id: Optional[str] = None) -> bool:
    return any(d["slug"] == slug and d["document_id"] != exclude_id for d in documents.values())


def build_blocks(blocks: list[BlockIn]) -> list[dict]:
    return [
        {
            "block_id": new_uuid7(),
            "block_type": b.block_type.value,
            "order_index": i,
            "content_payload": b.content_payload,
            "style_config": b.style_config,
        }
        for i, b in enumerate(blocks, start=1)
    ]


def paginate(items: list, cursor: Optional[str], limit: int):
    start = 0
    if cursor is not None:
        if not cursor.isdigit():
            raise HTTPException(status_code=422, detail="cursor invalido")
        start = int(cursor)
    page = items[start:start + limit]
    next_cursor = str(start + limit) if start + limit < len(items) else None
    return page, next_cursor


# ----------------------------------------------------------------------- Sistema
@app.get("/", tags=["Sistema"])
def raiz():
    return {"servicio": "cms-core-api", "version": "1.0.0", "docs": "/docs", "salud": "/health"}


@app.get("/health", tags=["Sistema"])
def salud():
    """Healthcheck para la plataforma de despliegue."""
    return {"status": "ok", "templates": len(templates), "documents": len(documents)}


# --------------------------------------------------------------------- Plantillas
@api.post("/templates", response_model=TemplateOut, status_code=201, tags=["Plantillas"])
def crear_plantilla(data: TemplateCreate, idempotency_key: Optional[str] = Header(default=None)):
    """Crea una plantilla. 409 si el nombre ya existe; 422 si metadata_contract viene vacio."""
    cached = replay(idempotency_key, "templates:create")
    if cached:
        return cached
    if any(t["name"].lower() == data.name.lower() for t in templates.values()):
        raise HTTPException(status_code=409, detail="Ya existe una plantilla con ese nombre")

    # Invariante: siempre exactamente UNA plantilla por defecto
    make_default = data.is_default or len(templates) == 0
    if make_default:
        for t in templates.values():
            t["is_default"] = False

    tpl = {
        "template_id": new_uuid7(),
        "name": data.name,
        "target_type": data.target_type.value,
        "is_default": make_default,
        "allow_published_edit": data.allow_published_edit,
        "metadata_contract": [r.model_dump(mode="json") for r in data.metadata_contract],
        "layout_structure": data.layout_structure,
        "created_at": now(),
    }
    templates[tpl["template_id"]] = tpl
    return finish(idempotency_key, "templates:create", 201, tpl)


@api.get("/templates", response_model=TemplateList, tags=["Plantillas"])
def listar_plantillas(
    target_type: Optional[ContentType] = None,
    cursor: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
):
    """Lista plantillas con paginacion por cursor."""
    items = list(templates.values())
    if target_type:
        items = [t for t in items if t["target_type"] == target_type.value]
    page, next_cursor = paginate(items, cursor, limit)
    return {"items": page, "next_cursor": next_cursor}


@api.get("/templates/{template_id}", response_model=TemplateOut, tags=["Plantillas"])
def obtener_plantilla(template_id: str):
    return get_template_or_404(template_id)


@api.put("/templates/{template_id}", response_model=TemplateOut, tags=["Plantillas"])
def actualizar_plantilla(template_id: str, data: TemplateUpdate):
    """Actualiza una plantilla. target_type y allow_published_edit son inmutables (409)."""
    tpl = get_template_or_404(template_id)

    if data.target_type is not None and data.target_type.value != tpl["target_type"]:
        raise HTTPException(status_code=409, detail="target_type es inmutable")
    if data.allow_published_edit is not None and data.allow_published_edit != tpl["allow_published_edit"]:
        raise HTTPException(status_code=409, detail="allow_published_edit es inmutable")
    if data.is_default is False and tpl["is_default"]:
        raise HTTPException(
            status_code=422,
            detail="Es la unica plantilla por defecto; marca otra como por defecto en su lugar",
        )
    if data.name is not None and any(
        t["name"].lower() == data.name.lower() and t["template_id"] != template_id
        for t in templates.values()
    ):
        raise HTTPException(status_code=409, detail="Ya existe una plantilla con ese nombre")

    if data.name is not None:
        tpl["name"] = data.name
    if data.metadata_contract is not None:
        tpl["metadata_contract"] = [r.model_dump(mode="json") for r in data.metadata_contract]
    if data.layout_structure is not None:
        tpl["layout_structure"] = data.layout_structure
    if data.is_default is True:
        for t in templates.values():
            t["is_default"] = False
        tpl["is_default"] = True
    return tpl


@api.delete("/templates/{template_id}", response_model=TemplateDeleteOut, tags=["Plantillas"])
def eliminar_plantilla(template_id: str, fallback_template_id: Optional[str] = None):
    """Elimina una plantilla y reasigna sus documentos BORRADOR/EN_REVISION.

    409 si es la ultima plantilla; 422 si fallback_template_id no existe.
    Los documentos PUBLICADOS no se ven afectados: conservan su frozen_template.
    """
    tpl = get_template_or_404(template_id)
    if len(templates) == 1:
        raise HTTPException(status_code=409, detail="No se puede eliminar la ultima plantilla")

    if fallback_template_id is not None:
        if fallback_template_id == template_id or fallback_template_id not in templates:
            raise HTTPException(status_code=422, detail="fallback_template_id no existe")
        destino = templates[fallback_template_id]
    else:
        restantes = [t for t in templates.values() if t["template_id"] != template_id]
        destino = max(restantes, key=lambda t: t["created_at"])

    reasignados = 0
    for d in documents.values():
        if d["template_id"] == template_id and d["status"] in (BORRADOR, EN_REVISION):
            d["template_id"] = destino["template_id"]
            reasignados += 1

    del templates[template_id]
    if tpl["is_default"]:
        destino["is_default"] = True
    return {
        "deleted_template_id": template_id,
        "reassigned_drafts_count": reasignados,
        "active_fallback_template_id": destino["template_id"],
    }


# --------------------------------------------------------------------- Documentos
@api.post("/documents", response_model=DocumentCreateOut, status_code=201, tags=["Documentos"])
def crear_documento(data: DocumentCreate, idempotency_key: Optional[str] = Header(default=None)):
    """Crea un documento en BORRADOR. 409 si el slug existe; 422 si la plantilla no existe o no coincide el tipo."""
    cached = replay(idempotency_key, "documents:create")
    if cached:
        return cached
    if slug_taken(data.slug):
        raise HTTPException(status_code=409, detail="El slug ya esta registrado")
    tpl = templates.get(data.template_id)
    if not tpl:
        raise HTTPException(status_code=422, detail="template_id no existe")
    if tpl["target_type"] != data.content_type.value:
        raise HTTPException(status_code=422, detail="El target_type de la plantilla no coincide con content_type")

    doc = {
        "document_id": new_uuid7(),
        "title": data.title,
        "slug": data.slug,
        "content_type": data.content_type.value,
        "status": BORRADOR,
        "template_id": data.template_id,
        "frozen_template": None,
        "metadata_values": data.metadata_values,
        "canvas_blocks": build_blocks(data.canvas_blocks),
        "latest_review": None,
        "updated_at": now(),
        "published_at": None,
    }
    documents[doc["document_id"]] = doc
    return finish(idempotency_key, "documents:create", 201, doc)


@api.get("/documents", response_model=DocumentList, tags=["Documentos"])
def listar_documentos(
    status: Optional[DocStatus] = None,
    content_type: Optional[ContentType] = None,
    cursor: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
):
    """Lista documentos (resumen) con filtros opcionales y paginacion por cursor."""
    items = list(documents.values())
    if status:
        items = [d for d in items if d["status"] == status.value]
    if content_type:
        items = [d for d in items if d["content_type"] == content_type.value]
    page, next_cursor = paginate(items, cursor, limit)
    return {"items": page, "next_cursor": next_cursor}


@api.get("/documents/{document_id}", response_model=DocumentOut, tags=["Documentos"])
def obtener_documento(document_id: str):
    return get_document_or_404(document_id)


@api.put("/documents/{document_id}", response_model=DocumentUpdateOut, tags=["Documentos"])
def editar_documento(document_id: str, data: DocumentUpdate):
    """Edita titulo, slug, plantilla, metadatos y bloques.

    409 si esta ARCHIVADO, o PUBLICADO con allow_published_edit == false.
    422 si esta PUBLICADO y los metadatos incumplen el contrato congelado.
    Si estaba EN_REVISION, vuelve a BORRADOR.
    """
    doc = get_document_or_404(document_id)
    if doc["status"] == ARCHIVADO:
        raise HTTPException(status_code=409, detail="Un documento ARCHIVADO no se puede editar")
    published = doc["status"] == PUBLICADO
    if published and not doc["frozen_template"]["allow_published_edit"]:
        raise HTTPException(status_code=409, detail="Esta plantilla no permite editar documentos publicados")

    if data.slug is not None and data.slug != doc["slug"] and slug_taken(data.slug, document_id):
        raise HTTPException(status_code=409, detail="El slug ya esta registrado")

    if data.template_id is not None and data.template_id != doc["template_id"]:
        if published:
            raise HTTPException(status_code=422, detail="No se puede cambiar la plantilla de un documento publicado")
        new_tpl = templates.get(data.template_id)
        if not new_tpl:
            raise HTTPException(status_code=422, detail="template_id no existe")
        if new_tpl["target_type"] != doc["content_type"]:
            raise HTTPException(status_code=422, detail="El target_type de la plantilla no coincide con content_type")

    if published and data.metadata_values is not None:
        errores = validate_metadata(doc["frozen_template"]["metadata_contract"], data.metadata_values)
        if errores:
            raise HTTPException(status_code=422, detail=errores)

    if data.title is not None:
        doc["title"] = data.title
    if data.slug is not None:
        doc["slug"] = data.slug
    if data.template_id is not None:
        doc["template_id"] = data.template_id
    if data.metadata_values is not None:
        doc["metadata_values"] = data.metadata_values
    if data.canvas_blocks is not None:
        doc["canvas_blocks"] = build_blocks(data.canvas_blocks)

    if doc["status"] == EN_REVISION:
        doc["status"] = BORRADOR
    doc["updated_at"] = now()
    # En esta version el disparo al pipeline estatico es simulado no hay llamada real.
    return {
        "document_id": document_id,
        "status": doc["status"],
        "updated_at": doc["updated_at"],
        "recompilation_triggered": published,
    }


@api.post("/documents/{document_id}/submit-review", response_model=SubmitReviewOut, tags=["Flujo editorial"])
def solicitar_revision(document_id: str, idempotency_key: Optional[str] = Header(default=None)):
    """BORRADOR -> EN_REVISION. 409 si no es BORRADOR; 422 si no hay contenido textual."""
    scope = f"submit-review:{document_id}"
    cached = replay(idempotency_key, scope)
    if cached:
        return cached
    doc = get_document_or_404(document_id)
    if doc["status"] != BORRADOR:
        raise HTTPException(status_code=409, detail="Solo un documento en BORRADOR puede enviarse a revision")
    if not store.has_text_content(doc["canvas_blocks"]):
        raise HTTPException(status_code=422, detail="canvas_blocks no tiene contenido textual para revisar")
    doc["status"] = EN_REVISION
    doc["updated_at"] = now()
    out = {"document_id": document_id, "status": doc["status"], "latest_review": doc["latest_review"]}
    return finish(idempotency_key, scope, 200, out)


@api.post("/documents/{document_id}/review-report", response_model=ReviewReportOut, tags=["Flujo editorial"])
def recibir_dictamen(document_id: str, data: ReviewReportIn, idempotency_key: Optional[str] = Header(default=None)):
    """Callback del Agente Experto de Revision. 409 si el documento no esta EN_REVISION."""
    scope = f"review-report:{document_id}"
    cached = replay(idempotency_key, scope)
    if cached:
        return cached
    doc = get_document_or_404(document_id)
    if doc["status"] != EN_REVISION:
        raise HTTPException(status_code=409, detail="El documento no esta EN_REVISION")
    doc["latest_review"] = {
        "report_id": data.report_id,
        "findings": [f.model_dump() for f in data.findings],
        "audited_at": data.audited_at,
    }
    doc["updated_at"] = now()
    out = {"document_id": document_id, "status": doc["status"], "report_id": data.report_id,
           "updated_at": doc["updated_at"]}
    return finish(idempotency_key, scope, 200, out)


@api.post("/documents/{document_id}/publish", response_model=PublishOut, tags=["Flujo editorial"])
def publicar_documento(
    document_id: str,
    data: Optional[PublishIn] = None,
    idempotency_key: Optional[str] = Header(default=None),
):
    """Publica el documento y congela la plantilla (frozen_template).

    409 si no esta BORRADOR/EN_REVISION. 422 si faltan metadatos obligatorios, o si el
    dictamen tiene observaciones y no se envia override_review_warnings=true.
    """
    scope = f"publish:{document_id}"
    cached = replay(idempotency_key, scope)
    if cached:
        return cached
    doc = get_document_or_404(document_id)
    if doc["status"] not in (BORRADOR, EN_REVISION):
        raise HTTPException(status_code=409, detail="Solo se publica desde BORRADOR o EN_REVISION")
    tpl = templates.get(doc["template_id"])
    if not tpl:
        raise HTTPException(status_code=422, detail="La plantilla del documento ya no existe")

    errores = validate_metadata(tpl["metadata_contract"], doc["metadata_values"])
    if errores:
        raise HTTPException(status_code=422, detail=errores)

    review = doc["latest_review"]
    override = bool(data and data.override_review_warnings)
    if review and review["findings"] and not override:
        raise HTTPException(
            status_code=422,
            detail="El dictamen tiene observaciones; envia override_review_warnings=true para publicar de todos modos",
        )

    doc["frozen_template"] = {
        "layout_structure": deepcopy(tpl["layout_structure"]),
        "metadata_contract": deepcopy(tpl["metadata_contract"]),
        "allow_published_edit": tpl["allow_published_edit"],
    }
    doc["status"] = PUBLICADO
    doc["published_at"] = now()
    doc["updated_at"] = doc["published_at"]
    out = {"document_id": document_id, "status": PUBLICADO, "frozen_template": doc["frozen_template"],
           "published_at": doc["published_at"]}
    return finish(idempotency_key, scope, 200, out)


@api.post("/documents/{document_id}/archive", response_model=ArchiveOut, tags=["Flujo editorial"])
def archivar_documento(document_id: str, idempotency_key: Optional[str] = Header(default=None)):
    """PUBLICADO -> ARCHIVADO (estado terminal). 409 si no esta PUBLICADO."""
    scope = f"archive:{document_id}"
    cached = replay(idempotency_key, scope)
    if cached:
        return cached
    doc = get_document_or_404(document_id)
    if doc["status"] != PUBLICADO:
        raise HTTPException(status_code=409, detail="Solo un documento PUBLICADO puede archivarse")
    doc["status"] = ARCHIVADO
    doc["updated_at"] = now()
    out = {"document_id": document_id, "status": ARCHIVADO, "updated_at": doc["updated_at"]}
    return finish(idempotency_key, scope, 200, out)


@api.delete("/documents/{document_id}", status_code=204, tags=["Documentos"])
def eliminar_documento(document_id: str):
    """Elimina fisicamente un borrador. 409 si esta PUBLICADO o ARCHIVADO."""
    doc = get_document_or_404(document_id)
    if doc["status"] in (PUBLICADO, ARCHIVADO):
        raise HTTPException(status_code=409, detail="Las publicaciones no se pueden eliminar fisicamente")
    del documents[document_id]
    return Response(status_code=204)


app.include_router(api)
