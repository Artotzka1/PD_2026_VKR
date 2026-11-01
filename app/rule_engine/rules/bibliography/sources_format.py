"""Bibliography sources formatting validation rule according to GOST."""

import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.bibliography.utils import (
    extract_raw_sources_list,
    split_document_by_bibliography,
)

YEAR_REGEX = re.compile(r"\b(19\d\d|20[0-3]\d)\b")
ELECTRONIC_REGEX = re.compile(r"\bURL\b|https?://|\bэлектронный\s+ресурс\b|режим\s+доступа", re.IGNORECASE)


@register_rule("SOURCES_FORMAT")
class SourcesFormatRule(BaseRule):
    """Validates bibliography entries formatting: sequential numbering, non-empty content, and GOST elements."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify sequential numbering and formatting of bibliography entries.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        violations: list[ViolationDTO] = []

        _, bib_paragraphs = split_document_by_bibliography(doc)
        if not bib_paragraphs:
            return violations

        raw_sources = extract_raw_sources_list(bib_paragraphs)
        if not raw_sources:
            return violations

        expected_num = 1
        seen_numbers: set[int] = set()

        for num, text, p_idx in raw_sources:
            # 1. Check if source is numbered
            if num is None:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message="Источник в списке литературы не имеет порядкового номера.",
                        location=LocationDTO(
                            paragraph_index=p_idx,
                            item_title="Список источников",
                            snippet=text[:60],
                        ),
                        actual_value="Без номера",
                        expected_value=f"{expected_num}.",
                    )
                )
                expected_num += 1
                continue

            # 2. Check for duplicate numbers
            is_duplicate = num in seen_numbers
            if is_duplicate:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Дублирование номера источника [{num}] в списке литературы.",
                        location=LocationDTO(
                            paragraph_index=p_idx,
                            item_title=f"Источник [{num}]",
                            snippet=text[:60],
                        ),
                        actual_value=f"[{num}] (повторно)",
                        expected_value="Уникальный порядковый номер",
                    )
                )

            # 3. Check sequential numbering order
            if not is_duplicate:
                if num != expected_num:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                f"Нарушена последовательность нумерации источников. "
                                f"Ожидался номер [{expected_num}], обнаружен [{num}]."
                            ),
                            location=LocationDTO(
                                paragraph_index=p_idx,
                                item_title=f"Источник [{num}]",
                                snippet=text[:60],
                            ),
                            actual_value=f"[{num}]",
                            expected_value=f"[{expected_num}]",
                        )
                    )
                expected_num = max(expected_num, num) + 1

            seen_numbers.add(num)

            # 4. Check entry description length (not a placeholder)
            if len(text.strip()) < 15:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Слишком краткое или неполное описание источника [{num}].",
                        location=LocationDTO(
                            paragraph_index=p_idx,
                            item_title=f"Источник [{num}]",
                            snippet=text[:60],
                        ),
                        actual_value=text,
                        expected_value="Полное библиографическое описание по ГОСТ",
                    )
                )
                continue

            # 5. Check presence of year or URL/electronic tag
            has_year = bool(YEAR_REGEX.search(text))
            has_electronic = bool(ELECTRONIC_REGEX.search(text))
            if not (has_year or has_electronic):
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="WARNING",
                        message=f"В описании источника [{num}] не обнаружен год издания или признак электронного ресурса.",
                        location=LocationDTO(
                            paragraph_index=p_idx,
                            item_title=f"Источник [{num}]",
                            snippet=text[:60],
                        ),
                        actual_value=text[:60],
                        expected_value="Указание года издания или электронного ресурса",
                    )
                )

            # 6. Check trailing period
            if not text.rstrip().endswith("."):
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="WARNING",
                        message=f"Библиографическое описание источника [{num}] должно оканчиваться точкой.",
                        location=LocationDTO(
                            paragraph_index=p_idx,
                            item_title=f"Источник [{num}]",
                            snippet=text[-30:],
                        ),
                        actual_value=text[-10:],
                        expected_value="Точка в конце записи",
                    )
                )

        return violations
