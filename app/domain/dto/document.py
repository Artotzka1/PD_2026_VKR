from dataclasses import dataclass, field
from app.domain.dto.inspection import InspectionEvidence


@dataclass
class RunDTO:
    """Represents a text run within a paragraph with specific inline formatting."""

    text: str
    is_bold: bool = False
    is_italic: bool = False
    font_size_pt: float | None = None
    font_name: str | None = None


@dataclass
class ParagraphDTO:
    """Represents a paragraph in the document with structural and typographical properties."""

    text: str
    style_name: str
    alignment: str | None = None
    indent_mm: float = 0.0
    is_heading: bool = False
    runs: list[RunDTO] = field(default_factory=list)
    list_level: int | None = None
    has_image: bool = False
    # Новые поля для правил 29 и 30 (добавлены в конец для обратной совместимости)
    page_break_before: bool = False
    spacing_after_mm: float = 0.0


@dataclass
class TableDTO:
    """Represents a table structure and textual content extracted from the document."""

    rows_count: int
    cols_count: int
    text_content: list[list[str]] = field(default_factory=list)


@dataclass
class SectionMarginsDTO:
    left_mm: float | None
    right_mm: float | None
    top_mm: float | None
    bottom_mm: float | None


@dataclass
class DocumentDTO:
    """Represents the complete in-memory snapshot of an extracted document."""

    paragraphs: list[ParagraphDTO] = field(default_factory=list)
    tables: list[TableDTO] = field(default_factory=list)
    total_pages: int | None = None
    words_count: int | None = None
    margin_left_mm: float | None = None
    margin_right_mm: float | None = None
    margin_top_mm: float | None = None
    margin_bottom_mm: float | None = None
    section_margins: list[SectionMarginsDTO] = field(default_factory=list)
    inspection: InspectionEvidence | None = None
