"""Lists formatting validation rule."""
import re
from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("LISTS_FORMAT")
class ListsFormatRule(BaseRule):
    """Validates that document lists are flat (single level) and properly formatted."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        violations: list[ViolationDTO] = []
        list_items: list[tuple[int, str]] = []

        for i, p in enumerate(doc.paragraphs):
            # 1. Check for multi-level lists (Level 1+ is nested)
            if p.list_level is not None and p.list_level > 0:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message="Многоуровневые списки не допускаются",
                        location=LocationDTO(
                            paragraph_index=i,
                            snippet=p.text[:60] if p.text else None,
                        ),
                        actual_value=f"Уровень списка: {p.list_level}",
                        expected_value="Уровень списка <= 0",
                    )
                )
            
            # Collect single-level list items for punctuation/case checks
            if p.list_level is not None and p.list_level == 0 and p.text.strip():
                list_items.append((i, p.text.strip()))

        # 2. Check list item formatting (lowercase start, semicolon end)
        for idx, (i, text) in enumerate(list_items):
            # Remove leading numbers, bullets, dashes to check the first actual letter
            clean_text = re.sub(r"^[\d\.\)\-\•\*\s]+", "", text).strip()
            
            if clean_text and clean_text[0].isupper():
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="WARNING",
                        message="Пункт списка должен начинаться со строчной буквы.",
                        location=LocationDTO(paragraph_index=i, snippet=text[:60]),
                        actual_value=f"Начинается с '{clean_text[0]}'",
                        expected_value="Строчная буква",
                    )
                )
            
            # Check if item ends with semicolon (except last item)
            if text.rstrip():
                last_char = text.rstrip()[-1]
                is_last_item = (idx == len(list_items) - 1)
                
                if is_last_item:
                    if last_char != ".":
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="WARNING",
                                message="Последний пункт списка должен заканчиваться точкой.",
                                location=LocationDTO(paragraph_index=i, snippet=text[:60]),
                                actual_value=f"Оканчивается на '{last_char}'",
                                expected_value="Точка",
                            )
                        )
                else:
                    if last_char != ";":
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="WARNING",
                                message="Пункт списка должен заканчиваться точкой с запятой.",
                                location=LocationDTO(paragraph_index=i, snippet=text[:60]),
                                actual_value=f"Оканчивается на '{last_char}'",
                                expected_value="Точка с запятой",
                            )
                        )

        return violations