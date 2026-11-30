"""Sections new page validation rule (Rule 29)."""
from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.typography.headings import _determine_heading_level


@register_rule("SECTIONS_NEW_PAGE")
class SectionsNewPageRule(BaseRule):
    """Validates that Level 1 headings start on a new page (page break before)."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Check all Level 1 headings for page break before.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances.
        """
        violations: list[ViolationDTO] = []

        for i, p in enumerate(doc.paragraphs):
            # Use the existing heading level classifier from headings.py
            level = _determine_heading_level(p)
            
            # Only check Level 1 headings (chapters, structural sections)
            if level != 1:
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