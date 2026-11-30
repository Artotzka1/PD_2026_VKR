"""Paragraph indent validation rule."""

import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.document_layout import paragraph_layout
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import cover_header_end

# Требуется тире после цифры — это отличает подпись от обычного текста
FIGURE_CAPTION_REGEX = re.compile(r"^Рисунок\s+\d+(?:\.\d+)*\s*[—–-]", re.IGNORECASE)
TABLE_CAPTION_REGEX = re.compile(r"^Таблица\s+\d+(?:\.\d+)*\s*[—–-]", re.IGNORECASE)
LISTING_CAPTION_REGEX = re.compile(r"^Листинг\s+\d+(?:\.\d+)*\s*[—–-]", re.IGNORECASE)
STEP_TITLE = re.compile(r"^этап\s+\d+\s*(?:\(продолжение\)\s*)?:", re.IGNORECASE)


@register_rule("PARAGRAPH_INDENT")
class ParagraphIndentRule(BaseRule):
    """Validates that normal body paragraphs adhere to expected first-line indent."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Check all body paragraphs for correct first line indent in millimeters.

        Args:
            doc: Extracted document DTO.
            params: Parameters including 'expected_mm' (default 12.5) and 'tolerance_mm' (default 1.0).

        Returns:
            List of detected ViolationDTO instances.
        """
        expected_mm = float(params.get("expected_mm", 12.5))
        tolerance_mm = float(params.get("tolerance_mm", 1.0))
        violations: list[ViolationDTO] = []

        for i in range(cover_header_end(doc), len(doc.paragraphs)):
            p = doc.paragraphs[i]
            text = p.text.strip()
            # 1. Skip empty paragraphs and headings
            if not text or p.is_heading:
                continue
            layout = paragraph_layout(doc, i)
            if layout and layout.bold and (
                (p.alignment == "CENTER" and text.casefold() == "контрольные вопросы")
                or STEP_TITLE.match(text)
            ):
                continue

            # 2. Skip paragraphs containing embedded images
            if getattr(p, "has_image", False):
                continue

            # 3. Skip figure, table, and listing captions (they have their own rules)
            if FIGURE_CAPTION_REGEX.match(text) or TABLE_CAPTION_REGEX.match(text) or LISTING_CAPTION_REGEX.match(text):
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
