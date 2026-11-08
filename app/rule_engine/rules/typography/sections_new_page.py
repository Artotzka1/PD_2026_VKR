"""Sections new page validation rule (Rule 29)."""
import re
from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


def _is_level1_heading(p: ParagraphDTO) -> bool:
    """Determine if paragraph is a Level 1 heading (chapter, structural section)."""
    if not p.is_heading:
        return False
    
    text = p.text.strip()
    style_lower = (p.style_name or "").lower()
    
    if "heading 1" in style_lower or "заголовок 1" in style_lower:
        return True
        
    structural = (
        "введение", "заключение", "аннотация", "содержание", 
        "список использованных источников", "список источников", 
        "список литературы", "библиографический список"
    )
    if any(text.lower().startswith(sec) for sec in structural):
        return True
        
    if re.match(r"^\s*(?:глава|раздел)?\s*\d+([\.\s]|$)", text, flags=re.IGNORECASE):
        return True
        
    return False


@register_rule("SECTIONS_NEW_PAGE")
class SectionsNewPageRule(BaseRule):
    """Validates that Level 1 headings start on a new page (page break before)."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        violations: list[ViolationDTO] = []

        for i, p in enumerate(doc.paragraphs):
            if not _is_level1_heading(p):
                continue

            if not p.page_break_before:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Раздел '{p.text.strip()[:50]}' должен начинаться с новой страницы. "
                            f"Отсутствует разрыв страницы перед заголовком."
                        ),
                        location=LocationDTO(
                            paragraph_index=i,
                            snippet=p.text.strip()[:60],
                        ),
                        actual_value="Разрыв страницы отсутствует",
                        expected_value="Разрыв страницы перед заголовком",
                    )
                )

        return violations