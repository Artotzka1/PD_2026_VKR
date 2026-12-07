"""Table of contents (TOC) matching validation rule."""

import re

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import is_toc_entry
from app.rule_engine.utils import matches_heading_fuzzy, normalize_whitespace

FORBIDDEN_TOC_ITEMS: tuple[str, ...] = (
    "титульный лист",
    "задание",
    "аннотация",
    "содержание",
    "оглавление",
)


def _is_real_heading(p: ParagraphDTO) -> bool:
    """Determine whether paragraph is a real body heading (Level 1, Level 2 or Appendix)."""
    text = p.text.strip()
    if not text:
        return False

    style_lower = (p.style_name or "").lower()
    if p.is_heading or "heading" in style_lower or "заголовок" in style_lower:
        return True

    # Check for appendices (e.g. "ПРИЛОЖЕНИЕ А — Исходный код")
    is_appendix = bool(re.match(r"^\s*ПРИЛОЖЕНИЕ\s+[А-ЯA-Z]\b", text, re.IGNORECASE))
    if is_appendix and len(text.split()) <= 25:
        return True

    # Check structural section or chapter pattern
    is_numbered_chapter = bool(re.match(r"^\s*(?:глава|раздел)?\s*\d+[\.\s]+", text, re.IGNORECASE))
    is_numbered_sub = bool(re.match(r"^\s*(?:подраздел\s+)?\d+\.\d+", text, re.IGNORECASE))
    is_structural = bool(
        re.match(
            r"^\s*(?:заключение|список\s+(?:использованных\s+)?источников|список\s+литературы|библиографический\s+список|библиография)\b",
            text,
            re.IGNORECASE,
        )
    )

    if (is_numbered_chapter or is_structural) and (text.isupper() or len(text.split()) <= 10):
        return True
    if is_numbered_sub and len(text.split()) <= 15 and not text.endswith("."):
        return True

    return False


@register_rule("TOC_MATCHING")
class TocMatchingRule(BaseRule):
    """Validates Table of Contents boundaries, forbidden items, and bidirectional consistency with body headings."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify Table of Contents items against document structure.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        violations: list[ViolationDTO] = []

        forbidden_titles = {
            normalize_whitespace(title).casefold()
            for title in params.get("forbidden_titles", FORBIDDEN_TOC_ITEMS)
        }
        toc_start_idx: int | None = None
        intro_idx: int | None = None

        # 1. Locate boundaries: 'СОДЕРЖАНИЕ' and 'ВВЕДЕНИЕ'
        for i, p in enumerate(doc.paragraphs):
            text = normalize_whitespace(p.text).casefold().rstrip(":")
            if not text or is_toc_entry(p):
                continue

            if toc_start_idx is None and text in {"содержание", "оглавление"}:
                toc_start_idx = i
                continue

            if toc_start_idx is not None and text == "введение":
                intro_idx = i
                break

        if toc_start_idx is None:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="ERROR",
                    message="Раздел 'СОДЕРЖАНИЕ' не найден в документе.",
                    location=LocationDTO(item_title="Содержание"),
                    actual_value="Не найдено",
                    expected_value="Наличие раздела 'СОДЕРЖАНИЕ'",
                )
            )
            return violations

        if intro_idx is None:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="ERROR",
                    message="Раздел 'ВВЕДЕНИЕ' не найден после раздела 'СОДЕРЖАНИЕ'.",
                    location=LocationDTO(item_title="Введение"),
                    actual_value="Не найдено",
                    expected_value="Наличие раздела 'ВВЕДЕНИЕ'",
                )
            )
            return violations

        # 2. Extract and clean TOC lines between 'СОДЕРЖАНИЕ' and 'ВВЕДЕНИЕ'
        toc_entries: list[tuple[int, str, str]] = []  # (paragraph_index, raw_line, cleaned_title)

        for p_idx in range(toc_start_idx + 1, intro_idx):
            p = doc.paragraphs[p_idx]
            raw_text = p.text.strip()
            if not raw_text:
                continue

            for line in raw_text.splitlines():
                line_str = line.strip()
                if not line_str:
                    continue

                # Strip trailing dots/tabs/underscores/dashes and page numbers
                cleaned = re.sub(r"[.…\s_—–-]+\d+\s*$", "", line_str)
                cleaned = cleaned.rstrip(".… \t_—–-")
                if cleaned:
                    toc_entries.append((p_idx, line_str, cleaned))

        # 3. Check forbidden TOC items (п. 9 регламента)
        for p_idx, raw_line, cleaned in toc_entries:
            if normalize_whitespace(cleaned).casefold() in forbidden_titles:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"В Содержании запрещено указывать элемент: '{cleaned}' (п. 9 регламента).",
                        location=LocationDTO(paragraph_index=p_idx, snippet=raw_line[:60]),
                        actual_value=cleaned,
                        expected_value="Элемент не должен входить в Содержание",
                    )
                )

        # Collect all real body headings (from Intro onwards)
        real_body_headings: list[tuple[int, str]] = []
        for i in range(intro_idx, len(doc.paragraphs)):
            p = doc.paragraphs[i]
            if i == intro_idx or (not is_toc_entry(p) and _is_real_heading(p)):
                real_body_headings.append((i, p.text.strip()))

        # 4. Check forward: that all real headings after Введение are present in TOC (п. 11 регламента)
        for i, real_heading_text in real_body_headings:
            if i == intro_idx:
                if not params.get("require_introduction_entry", False):
                    continue
                matched = any(normalize_whitespace(title).casefold() == "введение" for _, _, title in toc_entries)
            else:
                matched = any(matches_heading_fuzzy(real_heading_text, cleaned) for _, _, cleaned in toc_entries)
            if not matched:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Заголовок документа отсутствует в Содержании: {real_heading_text}",
                        location=LocationDTO(paragraph_index=i, snippet=real_heading_text[:60]),
                        actual_value=real_heading_text,
                        expected_value="Присутствует в Содержании",
                    )
                )

        # 5. Check reverse: that every TOC entry exists in the actual document body (no phantom headings)
        for p_idx, raw_line, cleaned in toc_entries:
            # Skip checking forbidden items again or common header words
            if normalize_whitespace(cleaned).casefold() in forbidden_titles:
                continue
            matched = any(matches_heading_fuzzy(cleaned, real_title) for _, real_title in real_body_headings)
            if not matched:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Раздел из Содержания отсутствует в основном тексте работы: '{cleaned}'",
                        location=LocationDTO(paragraph_index=p_idx, snippet=raw_line[:60]),
                        actual_value=cleaned,
                        expected_value="Присутствует в тексте документа",
                    )
                )

        return violations
