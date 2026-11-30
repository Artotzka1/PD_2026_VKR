"""Subsections spacing validation rule (Rule 30)."""
from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("SUBSECTIONS_SPACING")
class SubsectionsSpacingRule(BaseRule):
    """Validates that spacing after headings does not exceed 15 mm."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        max_spacing_mm = float(params.get("max_spacing_mm", 15.0))
        violations: list[ViolationDTO] = []

        for i, p in enumerate(doc.paragraphs):
            if not p.is_heading:
                continue

            if p.spacing_after_mm > max_spacing_mm:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Интервал после заголовка '{p.text.strip()[:40]}' превышает допустимый. "
                            f"Требуется не более {max_spacing_mm:.1f} мм, обнаружено {p.spacing_after_mm:.1f} мм."
                        ),
                        location=LocationDTO(
                            paragraph_index=i,
                            snippet=p.text.strip()[:60],
                        ),
                        actual_value=f"{p.spacing_after_mm:.1f} мм",
                        expected_value=f"≤ {max_spacing_mm:.1f} мм",
                    )
                )

        return violations