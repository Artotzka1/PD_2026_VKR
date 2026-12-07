"""Shared, deterministic text and evidence helpers for criteria 1–10."""

import re
import unicodedata

from app.domain.dto.violation import LocationDTO, ViolationDTO


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def key(text: str) -> str:
    return clean(text).casefold()


def issue(rule_id, message, location=None, *, status="violation", actual=None, expected=None):
    return ViolationDTO(
        rule_id,
        message,
        location or LocationDTO(),
        severity="WARNING" if status == "not_checked" else "ERROR",
        actual_value=actual,
        expected_value=expected,
        check_status=status,
    )


def unavailable(rule_id, reason):
    return issue(rule_id, reason, status="not_checked")


def evidence(doc):
    return getattr(doc, "inspection", None)


def page_matches(doc, text, *, after_page=0):
    """Return unique starts of complete text matches, joining PDF lines for wrapping."""
    proof = evidence(doc)
    if proof is None:
        return []
    target = key(text)
    if not target:
        return []
    matches = []
    for page in proof.pages:
        if page.number < after_page:
            continue
        for index, line in enumerate(page.lines):
            parts = []
            for candidate in page.lines[index : index + 12]:
                parts.append(candidate.text)
                joined = key(" ".join(parts))
                if joined == target:
                    matches.append((page, line))
                    break
                if len(joined) > len(target) + 10:
                    break
    return matches
