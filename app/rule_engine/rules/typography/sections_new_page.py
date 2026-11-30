"""Sections new page validation rule (Rule 29)."""
from app.domain.dto.document import DocumentDTO
from app.domain.dto.document_layout import DocumentWithLayout
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import is_toc_entry
from app.rule_engine.rules.typography.headings import _determine_heading_level, _starts_new_page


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

        preceding_index = None
        for i, p in enumerate(doc.paragraphs):
            if not (p.text.strip() or p.has_image):
                continue
            previous, preceding_index = preceding_index, i
            if is_toc_entry(p) or _determine_heading_level(p) != 1:
                continue
            if p.page_break_before:
                continue
            severity = "ERROR"
            if isinstance(doc, DocumentWithLayout):
                if previous is None:
                    continue
                before, after = doc.layout.get(previous), doc.layout.get(i)
                if before and after and _starts_new_page(doc, before, after):
                    continue
                if not doc.has_rendered_pagination or before is None or after is None:
                    severity = "WARNING"
            if severity == "WARNING":
                message = f"Не удалось подтвердить, что раздел «{p.text.strip()[:50]}» начинается с новой страницы."
            else:
                message = f"Раздел '{p.text.strip()[:50]}' должен начинаться с новой страницы. Отсутствует разрыв страницы перед заголовком."
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity=severity,
                    message=message,
                    location=LocationDTO(paragraph_index=i, snippet=p.text.strip()[:60]),
                    actual_value="Разрыв страницы не подтверждён",
                    expected_value="Разрыв страницы перед заголовком",
                )
            )

        return violations
