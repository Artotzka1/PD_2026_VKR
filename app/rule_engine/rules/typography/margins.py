"""Page margins validation rule."""

from app.domain.dto.document import DocumentDTO, SectionMarginsDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("PAGE_MARGINS")
class MarginsRule(BaseRule):
    """Validates that document page margins match the specified standard requirements."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Check page margins in millimeters.

        Args:
            doc: Extracted document DTO containing margin fields.
            params: Parameters including 'left_mm', 'right_mm', 'top_mm', 'bottom_mm', and 'tolerance_mm'.

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        left_mm = float(params.get("left_mm", 30.0))
        right_mm = float(params.get("right_mm", 15.0))
        top_mm = float(params.get("top_mm", 20.0))
        bottom_mm = float(params.get("bottom_mm", 20.0))
        tolerance_mm = float(params.get("tolerance_mm", 1.0))

        violations: list[ViolationDTO] = []

        sections = doc.section_margins or [SectionMarginsDTO(
            doc.margin_left_mm, doc.margin_right_mm, doc.margin_top_mm, doc.margin_bottom_mm,
        )]
        for number, section in enumerate(sections, start=1):
            fields = (
                ("левое", section.left_mm, left_mm),
                ("правое", section.right_mm, right_mm),
                ("верхнее", section.top_mm, top_mm),
                ("нижнее", section.bottom_mm, bottom_mm),
            )
            for name, actual, expected in fields:
                if actual is not None and abs(actual - expected) <= tolerance_mm:
                    continue
                actual_text = "Не определено" if actual is None else f"{actual:.1f} мм"
                message = (
                    f"Не задан размер поля страницы: {name}. Ожидается {expected:.1f} мм."
                    if actual is None else
                    f"Неверный размер поля страницы ({name}). "
                    f"Требуется {expected:.1f} мм (допуск ±{tolerance_mm:.1f} мм), обнаружено {actual_text}."
                )
                item_title = f"Поле страницы ({name})"
                if len(sections) > 1:
                    item_title = f"Секция {number}, {item_title.lower()}"
                violations.append(ViolationDTO(
                    self.rule_id, message, LocationDTO(item_title=item_title),
                    severity="ERROR", actual_value=actual_text, expected_value=f"{expected:.1f} мм",
                ))

        return violations
