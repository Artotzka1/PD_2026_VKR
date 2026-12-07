"""Parse submitted TOC values once, preserving page numbers and source indices."""

from dataclasses import dataclass
import re
from app.rule_engine.rules.structure.inspection_utils import key, clean
from app.rule_engine.rules.structure.body_boundaries import is_toc_entry


@dataclass
class TocEntry:
    title: str
    page: int | None
    paragraph_index: int


def parse_toc(doc, headings=("СОДЕРЖАНИЕ", "ОГЛАВЛЕНИЕ")):
    titles = {key(title) for title in headings}
    start = next(
        (
            i
            for i, p in enumerate(doc.paragraphs)
            if key(p.text).rstrip(":") in titles and not is_toc_entry(p)
        ),
        None,
    )
    if start is None:
        return None, None, []
    end = next(
        (
            i
            for i in range(start + 1, len(doc.paragraphs))
            if key(doc.paragraphs[i].text).rstrip(":") == "введение" and not is_toc_entry(doc.paragraphs[i])
        ),
        None,
    )
    if end is None:
        return start, None, []
    entries = []
    for i in range(start + 1, end):
        for line in doc.paragraphs[i].text.splitlines():
            if not line.strip():
                continue
            match = re.fullmatch(r"(.+?)[.…_\s–—-]+(\d+)\s*", line.strip())
            title = clean(match.group(1).rstrip(".…_ –—-")) if match else clean(line)
            entries.append(TocEntry(title, int(match.group(2)) if match else None, i))
    return start, end, entries
