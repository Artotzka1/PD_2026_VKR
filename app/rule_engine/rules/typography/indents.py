"""Paragraph indent validation rule."""
import re
from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

FIGURE_CAPTION_REGEX = re.compile(r"^Рисунок\s+\d+", re.IGNORECASE)
TABLE_CAPTION_REGEX = re.compile(r"^Таблица\s+\d+", re.IGNORECASE)
LISTING_CAPTION_REGEX = re.compile(r"^Листинг\s+\d+", re.IGNORECASE)


@register_rule("PARAGRAPH_INDENT")
class ParagraphIndentRule(BaseRule):
    """Validates that normal body paragraphs adhere to expected first-line indent."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        expected_mm = float(params.get("expected_mm", 12.5))
        tolerance_mm = float(params.get("tolerance_mm", 1.0))
        violations: list[ViolationDTO] = []

        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            
            # 1. Skip empty paragraphs and headings
            if not text or p.is_heading:
                continue

            # 2. Skip paragraphs containing embedded images
            if getattr(p, "has_image", False):
                continue

            # 3. Skip figure, table, and listing captions (they have their own rules)
            if FIGURE_CAPTION_REGEX.match(text) or TABLE_CAPTION_REGEX.match(text) or LISTING_CAPTION_REGEX.match(text):
                continue
            
            # Also skip centered figure lines like "Рисунок 1" without dash
            if p.alignment == "CENTER" and re.match(r"^Рисунок\s+\d+", text, re.IGNORECASE):
                continue

            # 4. Skip list items (governed by LISTS_FORMAT rule)
            if p.list_level is not None:
                continue

            # 5. Check indent tolerance
            if abs(p.indent_mm - expected_mm) > tolerance_mm:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Неверный абзацный отступ. Требуется {expected_mm:.1f} мм (допуск ±{tolerance_mm:.1f} мм), "
                            f"обнаружено {p.indent_mm:.1f} мм."
                        ),
                        location=LocationDTO(
                            paragraph_index=i,
                            snippet=text[:60],
                        ),
                        actual_value=f"{p.indent_mm:.1f} мм",
                        expected_value=f"{expected_mm:.1f} мм",
                    )
                )

        return violations