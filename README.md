# cms-core-api

API REST de **Gestión de Contenido (CMS)** para un blog de espeleología y una landing profesional. Construida con **FastAPI**, diseñada con enfoque **API-First** y pensada para desplegarse en **Vercel**.

## 1. Contexto y objetivo (Bloque 1)

| | |
|---|---|
| **Servicio** | API de Gestión de Contenido (`cms-core-api`) |
| **Objetivo** | Administrar el ciclo de vida de plantillas y documentos estructurados por bloques (blog y landing profesional). |
| **No hace** | No sirve contenido a los visitantes, no compila el sitio estático, no renderiza previsualizaciones y no calcula métricas analíticas. |
| **Consumidores** | Consola de Administración Web, Agente Experto de Revisión, Pipeline de Compilación Estática. |

## 2. Tecnologías

- Python 3.10+ y **FastAPI** (rutas, validación y documentación automática)
- **Pydantic** (esquemas del contrato)
- **Uvicorn** (servidor ASGI local)
- **Vercel** (despliegue) y **GitHub** (repositorio)
- Datos en **memoria** (ver sección de limitaciones)

## 3. Ejecutar en local

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (CMD)
source .venv/bin/activate       # Linux / macOS
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

- API: http://localhost:8000
- **Documentación interactiva (Swagger UI): http://localhost:8000/docs**
- Especificación OpenAPI: http://localhost:8000/openapi.json
- Healthcheck: http://localhost:8000/health

### Variables de entorno (opcionales)

| Variable | Para qué sirve | Por defecto |
|---|---|---|
| `CORS_ORIGINS` | Dominios permitidos, separados por coma. En producción, el dominio real de la consola. | `*` |
| `API_KEY` | Si se define, todas las rutas `/api/v1` exigen la cabecera `X-API-Key`. | sin protección |

## 4. Despliegue en Vercel

1. Subir el proyecto a GitHub.
2. En vercel.com: **Add New → Project** e importar el repositorio.
3. Vercel detecta FastAPI (`main.py` + `requirements.txt`). Pulsar **Deploy**.
4. Probar `https://<tu-proyecto>.vercel.app/docs`.
5. (Opcional) En *Settings → Environment Variables* definir `CORS_ORIGINS` y `API_KEY`.

## 5. Glosario del dominio (Bloque 2)

| Entidad | Definición en este contexto | ID |
|---|---|---|
| **Template** | Estructura reutilizable: diseño, contrato de metadatos y política de edición tras publicar. | `template_id` |
| **Document** | Unidad de contenido (artículo de blog o landing) con lienzo de bloques y ciclo de estados. | `document_id` |
| **CanvasBlock** | Bloque atómico ordenado del lienzo (encabezado, párrafo, código, imagen, sección). | `block_id` |
| **ReviewReport** | Dictamen del agente de revisión con los hallazgos del documento. | `report_id` |

## 6. Modelo de datos e invariantes (Bloque 3 y 4)

Simbología: `!` obligatorio · `?` opcional · `#` solo lectura (lo genera el sistema) · `@` inmutable tras crearse.


```

**Template:** `template_id (!#)`, `name (!)`, `target_type (!@)`, `is_default (!)`, `allow_published_edit (!@)`, `metadata_contract (! lista 1..N)`, `layout_structure (!)`, `created_at (!#)`.

**Document:** `document_id (!#)`, `slug (!)`, `title (!)`, `content_type (!@)`, `status (!#)`, `template_id (!)`, `frozen_template (?#)`, `metadata_values (?)`, `canvas_blocks (! lista 1..N)`, `latest_review (?#)`, `updated_at (!#)`, `published_at (?#)`.

**Invariantes de Template**

1. Siempre existe al menos una plantilla; la última no se puede eliminar.
2. Exactamente una plantilla tiene `is_default == true`.

**Invariantes de Document**

1. Un documento PUBLICADO nunca regresa a BORRADOR ni a EN_REVISION.
2. ARCHIVADO es terminal: no se edita nada.
3. PUBLICADO o ARCHIVADO nunca se eliminan físicamente.
4. Al publicar, se copia `layout_structure`, `metadata_contract` y `allow_published_edit` de la plantilla a `frozen_template`, desacoplando el documento de cambios futuros de la plantilla.
5. Un documento PUBLICADO solo se puede editar si `frozen_template.allow_published_edit == true` (caso landing; el blog no).
6. Para publicar, `metadata_values` debe cumplir todos los campos obligatorios del contrato.

## 7. Diccionario de tipos (Bloque 5)

| Campo | Tipo | Formato / regla | Ejemplo |
|---|---|---|---|
| `*_id` | string | UUIDv7 (36 caracteres) | `0192a3b4-c5d6-7e8f-9a0b-1c2d3e4f5a6b` |
| `name` | string | 3 a 80 caracteres | `Plantilla Blog Espeleologia` |
| `title` | string | 5 a 120 caracteres | `Las cuevas más profundas` |
| `slug` | string | `^[a-z0-9]+(?:-[a-z0-9]+)*$` | `cuevas-mas-profundas` |
| `target_type` / `content_type` | string | `BLOG`, `LANDING_PROFESIONAL` | `BLOG` |
| `status` | string | `BORRADOR`, `EN_REVISION`, `PUBLICADO`, `ARCHIVADO` | `BORRADOR` |
| `block_type` | string | `HEADING`, `PARAGRAPH`, `CODE`, `IMAGE`, `SECTION` | `PARAGRAPH` |
| `expected_type` | string | `STRING`, `INT`, `BOOLEAN` | `INT` |
| `is_default`, `allow_published_edit`, `is_required` | boolean | `true` / `false` | `false` |
| `order_index` | integer | Entero ≥ 1, asignado por posición | `1` |
| `created_at`, `updated_at`, `published_at` | string | ISO 8601 UTC | `2026-12-04T18:30:00Z` |

## 8. Endpoints (Bloque 6)

Prefijo: `/api/v1`. Las mutaciones aceptan la cabecera opcional `Idempotency-Key`: si se repite la misma clave, se devuelve la respuesta original sin duplicar la operación.

### Plantillas

| Método | Ruta | Descripción | Errores |
|---|---|---|---|
| POST | `/templates` | Crea una plantilla (201). | 409 nombre repetido · 422 `metadata_contract` vacío |
| GET | `/templates` | Lista con `?target_type`, `?cursor`, `?limit`. | 422 cursor inválido |
| GET | `/templates/{id}` | Obtiene una plantilla. | 404 |
| PUT | `/templates/{id}` | Actualiza nombre, contrato, layout o `is_default`. | 409 cambia `target_type`/`allow_published_edit` · 422 quita la única por defecto |
| DELETE | `/templates/{id}?fallback_template_id=` | Elimina y reasigna borradores y revisiones. | 409 última plantilla · 422 fallback inexistente |

### Documentos

| Método | Ruta | Descripción | Errores |
|---|---|---|---|
| POST | `/documents` | Crea un borrador (201). | 409 slug repetido · 422 plantilla inexistente o tipo distinto |
| GET | `/documents` | Lista (resumen) con `?status`, `?content_type`, `?cursor`, `?limit`. | |
| GET | `/documents/{id}` | Documento completo. | 404 |
| PUT | `/documents/{id}` | Edita título, slug, plantilla, metadatos y bloques. | 409 archivado o publicado sin edición · 422 metadatos incumplen el contrato |
| DELETE | `/documents/{id}` | Elimina un borrador (204). | 409 publicado o archivado |

### Flujo editorial

| Método | Ruta | Descripción | Errores |
|---|---|---|---|
| POST | `/documents/{id}/submit-review` | BORRADOR → EN_REVISION. | 409 no es BORRADOR · 422 sin contenido textual |
| POST | `/documents/{id}/review-report` | Callback del agente: guarda el dictamen. | 409 no está EN_REVISION |
| POST | `/documents/{id}/publish` | Publica y congela la plantilla. Body opcional: `override_review_warnings`. | 409 estado inválido · 422 metadatos incompletos u observaciones sin override |
| POST | `/documents/{id}/archive` | PUBLICADO → ARCHIVADO. | 409 no está PUBLICADO |

### Sistema

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/` | Información del servicio. |
| GET | `/health` | Healthcheck. |

## 9. Ejemplos

Crear un documento:

```bash
curl -X POST http://localhost:8000/api/v1/documents \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-001" \
  -d '{
    "title": "Estalactitas y estalagmitas",
    "slug": "estalactitas-y-estalagmitas",
    "content_type": "BLOG",
    "template_id": "<ID de una plantilla BLOG>",
    "metadata_values": {"reading_time": 5},
    "canvas_blocks": [
      {"block_type": "HEADING", "content_payload": {"text": "La diferencia"}},
      {"block_type": "PARAGRAPH", "content_payload": {"text": "Las estalactitas cuelgan del techo."}}
    ]
  }'
```

Respuesta `201`:

```json
{
  "document_id": "0192...",
  "status": "BORRADOR",
  "slug": "estalactitas-y-estalagmitas",
  "template_id": "0192...",
  "updated_at": "2026-12-04T18:30:00Z"
}
```

Error `422` al publicar sin un metadato obligatorio:

```json
{"detail": ["Falta el campo obligatorio \"reading_time\""]}
```

Recorrido completo: `POST /documents` → `POST /documents/{id}/submit-review` → `POST /documents/{id}/review-report` → `POST /documents/{id}/publish` → `POST /documents/{id}/archive`.

## 10. Decisiones y limitaciones

- **Datos en memoria:** en Vercel (serverless) se reinician al apagarse la función o al desplegar. La capa `store.py` es la única que habría que cambiar por una base externa (Supabase, MongoDB Atlas, Neon) para persistir.
- **Pipeline estático simulado:** `recompilation_triggered` indica que se *debería* notificar al pipeline; no hay llamada real.
- **Fuera de esta entrega:** canal WebSocket de previsualización y métricas analíticas. Dependen de sistemas vecinos (ver matriz de relevo).
- **Paginación por cursor:** el cursor es un desplazamiento numérico simple.
- **Orden de bloques:** `order_index` se asigna por la posición en la lista enviada.
- **Observaciones del dictamen:** si hay hallazgos y no se envía `override_review_warnings=true`, la publicación responde 422.

## 11. Matriz de relevo (dependencias vecinas)

| Vecino | Rol | Obligación impuesta | Prioridad |
|---|---|---|---|
| Agente Experto de Revisión | Productor / Soporte | Recibir el documento EN_REVISION y devolver el dictamen al callback con `Idempotency-Key`. | 1 |
| Pipeline de Compilación Estática | Consumidor / Worker | Reaccionar a la publicación, leer el documento con `frozen_template` y responder a tiempo. | 2 |
| Servidor de Previsualización | Soporte (tiempo real) | Sincronizar cambios de bloques sin persistir estado. | 2 |
| Consola de Administración Web | Consumidor / Productor | Enviar `Idempotency-Key` en mutaciones y respetar los bloqueos de edición. | 3 |
