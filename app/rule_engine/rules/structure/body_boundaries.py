"""Identify the main text and appendices without counting table-of-contents entries."""

import re
from collections.abc import Iterator

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.document_layout import DocumentWithLayout
from app.rule_engine.utils import normalize_whitespace

APPENDIX_HEADER = re.compile(r"^приложение\s+([а-яёa-z])\b([\s\S]*)$", re.IGNORECASE)
TOC_PAGE = re.compile(r"(?:\t|\.{2,}|…)\s*\d+\s*$")
WORK_TITLE = re.compile(
    r"^(?:отч[её]т\s+по\s+(?:лабораторной|практической)\s+работе|"
    r"выпускная\s+квалификационная\s+работа)\b", re.IGNORECASE,
)
INSTITUTION = re.compile(r"\b(?:министерство|университет|институт|академия)\b", re.IGNORECASE)
COVER_END_TITLES = frozenset({"аннотация", "реферат", "содержание", "оглавление", "введение"})


def cover_header_end(doc: DocumentDTO) -> int:
    """Recognize the centered institution, work title and topic on the first page."""
    if not isinstance(doc, DocumentWithLayout):
        return 0
    institution = work_title = False
    end = 0
    for i, paragraph in enumerate(doc.paragraphs):
        layout = doc.layout.get(i)
        if layout is None:
            break
        pages = layout.rendered_pages if doc.has_rendered_pagination else layout.explicit_pages
        if pages != (1, 1):
            break
        text = normalize_whitespace(paragraph.text)
        if not text:
            continue
        if paragraph.alignment != "CENTER" or text.casefold().rstrip(":.") in COVER_END_TITLES:
            break
        is_institution = bool(INSTITUTION.search(text))
        is_work_title = bool(WORK_TITLE.match(text))
        if paragraph.is_heading and not (is_work_title or (is_institution and not work_title)):
            break
        institution |= is_institution
        work_title |= is_work_title
        end = i + 1
    return end if institution and work_title else 0


def is_toc_entry(paragraph: ParagraphDTO) -> bool:
    style = (paragraph.style_name or "").lower()
    return bool(
        re.fullmatch(r"(?:toc|оглавление|содержание)\s*\d+", style)
        or TOC_PAGE.search(paragraph.text)
    )


def main_text_start(doc: DocumentDTO) -> int | None:
    for index, paragraph in enumerate(doc.paragraphs):
        if is_toc_entry(paragraph):
            continue
        title = normalize_whitespace(paragraph.text).casefold()
        if title in {"содержание", "оглавление", "введение"}:
            return index
    return None


def appendix_headers(doc: DocumentDTO) -> Iterator[tuple[int, re.Match[str]]]:
    in_toc = False
    for index, paragraph in enumerate(doc.paragraphs):
        if is_toc_entry(paragraph):
            continue
        text = paragraph.text.strip()
        title = normalize_whitespace(text).casefold()
        if title in {"содержание", "оглавление"}:
            in_toc = True
        elif title == "введение":
            in_toc = False
        match = APPENDIX_HEADER.fullmatch(text)
        if not match or (in_toc and not paragraph.is_heading):
            continue
        tail = match.group(2)
        title = tail.strip()
        # An unstyled inline title starts with a separator or a title word.
        # A lowercase continuation such as "Приложение А содержит ..." is prose.
        separate_line = tail.lstrip(" \t").startswith(("\n", "\r"))
        if (
            paragraph.is_heading or not title or separate_line
            or title.startswith((".", ":", "—", "–", "-", "«", '"', "(")) or title[0].isupper()
        ):
            yield index, match
