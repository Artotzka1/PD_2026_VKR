"""Validate a manually supplied originality score from the official certificate."""

from math import isfinite

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("ORIGINALITY_PERCENT")
class OriginalityPercentRule(BaseRule):
    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        minimum = float(params.get("min_percent", 80))
        expected = f"Не менее {minimum:g}% по справке"
        reported = params.get("reported_percent")
        if reported is None:
            return [ViolationDTO(
                self.rule_id, "Процент оригинальности по справке не указан.", expected_value=expected,
            )]
        try:
            percent = float(reported)
        except (TypeError, ValueError):
            percent = float("nan")
        if not isfinite(percent) or not 0 <= percent <= 100 or isinstance(reported, bool):
            return [ViolationDTO(
                self.rule_id, "Некорректное значение процента оригинальности по справке.",
                actual_value=str(reported), expected_value="Число от 0 до 100",
            )]
        if percent < minimum:
            return [ViolationDTO(
                self.rule_id, "Процент оригинальности по справке ниже допустимого.",
                severity="ERROR", actual_value=f"{percent:g}%", expected_value=expected,
            )]
        return []
