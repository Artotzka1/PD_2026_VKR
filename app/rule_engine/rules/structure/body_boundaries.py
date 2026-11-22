"""Identify the main text and appendices without counting table-of-contents entries."""

import re
from collections.abc import Iterator

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.rule_engine.utils import normalize_whitespace

APPENDIX_HEADER = re.compile(r"^приложение\s+([а-яёa-z])\b([\s\S]*)$", re.IGNORECASE)
TOC_PAGE = re.compile(r"(?:\t|\.{2,})\s*\d+\s*$")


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
        if match and (not in_toc or paragraph.is_heading):
            yield index, match
