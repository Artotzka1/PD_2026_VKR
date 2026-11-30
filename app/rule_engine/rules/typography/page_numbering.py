"""Page numbering validation rule."""
from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("PAGE_NUMBERING")
class PageNumberingRule(BaseRule):
    """Validates that document has page numbering information available.
    
    Note: Full format checking (Arabic numerals, bottom center, no number on title page) 
    requires PDF analysis. This rule performs basic validation of page count availability 
    (Graceful Degradation).
    """

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        violations: list[ViolationDTO] = []
        
        if doc.total_pages is None or doc.total_pages == 0:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="WARNING",
                    message="Не удалось определить количество страниц в документе. "
                           "Проверьте нумерацию страниц вручную: арабские цифры внизу по центру, "
                           "без номера на титульном листе.",
                    location=LocationDTO(item_title="Нумерация страниц"),
                    actual_value="Не определено",
                    expected_value="Арабские цифры, внизу по центру",
                )
            )
        elif doc.total_pages < 10:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="INFO",
                    message=f"Документ содержит всего {doc.total_pages} страниц. "
                           "Убедитесь, что нумерация страниц соответствует требованиям ГОСТ.",
                    location=LocationDTO(item_title="Нумерация страниц"),
                    actual_value=f"{doc.total_pages} страниц",
                    expected_value="Нумерация согласно ГОСТ 7.32",
                )
            )
        
        return violations