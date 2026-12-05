"""Esquemas Pydantic: definen el CONTRATO de la API (lo que entra y lo que sale).

FastAPI usa estas clases para validar automaticamente las peticiones
(si algo no cumple, responde 422) y para generar la documentacion en /docs.
"""
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

SLUG_REGEX = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


# ---------------------------------------------------------------- Enumeraciones
class ContentType(str, Enum):
    BLOG = "BLOG"
    LANDING_PROFESIONAL = "LANDING_PROFESIONAL"


class DocStatus(str, Enum):
    BORRADOR = "BORRADOR"
    EN_REVISION = "EN_REVISION"
    PUBLICADO = "PUBLICADO"
    ARCHIVADO = "ARCHIVADO"


class ExpectedType(str, Enum):
    STRING = "STRING"
    INT = "INT"
    BOOLEAN = "BOOLEAN"


class BlockType(str, Enum):
    HEADING = "HEADING"
    PARAGRAPH = "PARAGRAPH"
    CODE = "CODE"
    IMAGE = "IMAGE"
    SECTION = "SECTION"


# ---------------------------------------------------------------- Plantillas
class MetadataRule(BaseModel):
    field_key: str = Field(min_length=1, examples=["reading_time"])
    expected_type: ExpectedType
    is_required: bool


class TemplateCreate(BaseModel):
    name: str = Field(min_length=3, max_length=80, examples=["Plantilla Blog Cuevas"])
    target_type: ContentType
    is_default: bool = False
    allow_published_edit: bool
    # min_length=1 -> lista vacia = 422 (regla del contrato)
    metadata_contract: list[MetadataRule] = Field(min_length=1)
    layout_structure: dict[str, Any] = Field(examples=[{"regions": ["header", "main_canvas", "footer"]}])


class TemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=80)
    is_default: Optional[bool] = None
    metadata_contract: Optional[list[MetadataRule]] = Field(default=None, min_length=1)
    layout_structure: Optional[dict[str, Any]] = None
    # Atributos inmutables (@): se aceptan solo para poder responder 409 si intentan cambiarlos
    target_type: Optional[ContentType] = None
    allow_published_edit: Optional[bool] = None


class TemplateOut(BaseModel):
    template_id: str
    name: str
    target_type: ContentType
    is_default: bool
    allow_published_edit: bool
    metadata_contract: list[MetadataRule]
    layout_structure: dict[str, Any]
    created_at: datetime


class TemplateList(BaseModel):
    items: list[TemplateOut]
    next_cursor: Optional[str] = None


class TemplateDeleteOut(BaseModel):
    deleted_template_id: str
    reassigned_drafts_count: int
    active_fallback_template_id: str


# ---------------------------------------------------------------- Documentos
class BlockIn(BaseModel):
    block_type: BlockType
    content_payload: dict[str, Any] = Field(examples=[{"text": "Contenido del bloque"}])
    style_config: Optional[dict[str, Any]] = None


class BlockOut(BaseModel):
    block_id: str
    block_type: BlockType
    order_index: int
    content_payload: dict[str, Any]
    style_config: Optional[dict[str, Any]] = None


class Finding(BaseModel):
    line: Optional[int] = None
    issue: str


class ReviewReportIn(BaseModel):
    report_id: str
    findings: list[Finding] = []
    audited_at: datetime


class ReviewOut(BaseModel):
    report_id: str
    findings: list[Finding]
    audited_at: datetime


class DocumentCreate(BaseModel):
    title: str = Field(min_length=5, max_length=120)
    slug: str = Field(pattern=SLUG_REGEX, max_length=120)
    content_type: ContentType
    template_id: str
    metadata_values: dict[str, Any] = {}
    canvas_blocks: list[BlockIn] = Field(min_length=1)


class DocumentUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=5, max_length=120)
    slug: Optional[str] = Field(default=None, pattern=SLUG_REGEX, max_length=120)
    template_id: Optional[str] = None
    metadata_values: Optional[dict[str, Any]] = None
    canvas_blocks: Optional[list[BlockIn]] = Field(default=None, min_length=1)


class PublishIn(BaseModel):
    override_review_warnings: bool = False


class DocumentOut(BaseModel):
    document_id: str
    title: str
    slug: str
    content_type: ContentType
    status: DocStatus
    template_id: str
    frozen_template: Optional[dict[str, Any]] = None
    metadata_values: dict[str, Any]
    canvas_blocks: list[BlockOut]
    latest_review: Optional[ReviewOut] = None
    updated_at: datetime
    published_at: Optional[datetime] = None


class DocumentSummary(BaseModel):
    document_id: str
    title: str
    slug: str
    content_type: ContentType
    status: DocStatus
    template_id: str
    updated_at: datetime
    published_at: Optional[datetime] = None


class DocumentList(BaseModel):
    items: list[DocumentSummary]
    next_cursor: Optional[str] = None


class DocumentCreateOut(BaseModel):
    document_id: str
    status: DocStatus
    slug: str
    template_id: str
    updated_at: datetime


class DocumentUpdateOut(BaseModel):
    document_id: str
    status: DocStatus
    updated_at: datetime
    recompilation_triggered: bool


class SubmitReviewOut(BaseModel):
    document_id: str
    status: DocStatus
    latest_review: Optional[ReviewOut] = None


class ReviewReportOut(BaseModel):
    document_id: str
    status: DocStatus
    report_id: str
    updated_at: datetime


class PublishOut(BaseModel):
    document_id: str
    status: DocStatus
    frozen_template: dict[str, Any]
    published_at: datetime


class ArchiveOut(BaseModel):
    document_id: str
    status: DocStatus
    updated_at: datetime
