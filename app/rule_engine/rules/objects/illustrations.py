"""Illustrations quality validation rule."""
import re
from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

FIGURE_CAPTION_REGEX = re.compile(r"^Рисунок\s+\d+", re.IGNORECASE)


@register_rule("ILLUSTRATIONS_QUALITY")
class IllustrationsQualityRule(BaseRule):
    """Validates that illustrations are present and have proper captions."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        violations: list[ViolationDTO] = []
        
        # 1. Check if document has any images at all
        total_images = sum(1 for p in doc.paragraphs if getattr(p, "has_image", False))
        
        if total_images == 0:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="WARNING",
                    message="В документе не обнаружено ни одной иллюстрации. "
                           "Проверьте наличие рисунков согласно требованиям работы.",
                    location=LocationDTO(item_title="Иллюстрации"),
                    actual_value="0 изображений",
                    expected_value="Наличие иллюстраций",
                )
            )
        
        # 2. Check for images without preceding figure captions
        for i, p in enumerate(doc.paragraphs):
            if getattr(p, "has_image", False):
                has_caption = False
                # Look backwards up to 3 paragraphs for a figure caption
                for k in range(i - 1, max(i - 4, -1), -1):
                    prev_p = doc.paragraphs[k]
                    if prev_p.text.strip():
                        if FIGURE_CAPTION_REGEX.match(prev_p.text.strip()):
                            has_caption = True
                        break
                
                if not has_caption:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="WARNING",
                            message=f"Изображение в абзаце {i} не имеет предшествующей подписи 'Рисунок X'.",
                            location=LocationDTO(paragraph_index=i),
                            actual_value="Подпись отсутствует",
                            expected_value="Подпись 'Рисунок X — Название'",
                        )
                    )
        
        return violations