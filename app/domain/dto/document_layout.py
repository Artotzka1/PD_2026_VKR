"""Optional layout evidence used by the departmental formatting rules."""

from dataclasses import dataclass, field

from app.domain.dto.document import DocumentDTO


@dataclass(frozen=True)
class ParagraphLayout:
    space_before_pt: float = 0.0
    space_after_pt: float = 0.0
    blank_line_pt: float = 0.0
    contextual_spacing: bool = False
    keep_with_next: bool = False
    widow_control: bool = True
    bold: bool | None = None
    underlined: bool = False
    soft_hyphen: bool = False
    automatic_hyphenation: bool = False
    outline_level: int | None = None
    automatically_numbered: bool = False
    block_index: int | None = None
    explicit_pages: tuple[int, int] = (1, 1)
    rendered_pages: tuple[int, int] = (1, 1)


@dataclass
class DocumentWithLayout(DocumentDTO):
    layout: dict[int, ParagraphLayout] = field(default_factory=dict)
    body_pages: int | None = None
    body_is_a4: bool | None = None
    has_rendered_pagination: bool = False


def paragraph_layout(doc: DocumentDTO, index: int) -> ParagraphLayout | None:
    if isinstance(doc, DocumentWithLayout):
        return doc.layout.get(index)
    return None
