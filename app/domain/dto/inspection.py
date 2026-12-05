"""Evidence for the department checks, independent of document parsing libraries."""

from dataclasses import dataclass, field

from app.domain.dto.violation import LocationDTO


@dataclass
class TextBlock:
    text: str
    location: LocationDTO
    order: int
    alignment: str | None = None
    font_name: str | None = None
    font_size_pt: float | None = None
    kind: str = "paragraph"
    style_name: str = ""
    table_key: str | None = None
    has_image: bool = False


@dataclass
class PdfLine:
    text: str
    page: int
    top: float
    bottom: float


@dataclass
class PdfPage:
    number: int
    height: float
    lines: list[PdfLine] = field(default_factory=list)
    printed_number: int | None = None


@dataclass
class InspectionEvidence:
    blocks: list[TextBlock] = field(default_factory=list)
    supplementary: list[TextBlock] = field(default_factory=list)
    pages: list[PdfPage] = field(default_factory=list)
    rendering_error: str | None = None
    image_error: str | None = None
    linguistic_error: str | None = None
    linguistic_matches: list[dict] = field(default_factory=list)
    reference: dict = field(default_factory=dict)
    templates: dict = field(default_factory=dict)
    tables: dict[str, tuple[int, int]] = field(default_factory=dict)
    has_page_fields: bool = False
    page_restarts: bool = False
