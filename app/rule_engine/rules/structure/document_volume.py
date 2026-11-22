"""Validate the size of the counted part of the thesis."""

from app.domain.dto.document import DocumentDTO
from app.domain.dto.document_layout import DocumentWithLayout
from app.domain.dto.violation import ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule


@register_rule("DOCUMENT_VOLUME")
class DocumentVolumeRule(BaseRule):
    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        minimum = int(params.get("min_pages", 70))
        maximum = int(params.get("max_pages", 80))
        violations = []
        pages = doc.body_pages if isinstance(doc, DocumentWithLayout) else None
        expected = f"{minimum}–{maximum} страниц А4"
        if pages is None:
            violations.append(ViolationDTO(
                self.rule_id, "Не удалось определить объём без титула, задания, аннотации и приложений.",
                actual_value="Нет согласованных данных о границах страниц в DOCX", expected_value=expected,
            ))
        elif not minimum <= pages <= maximum:
            violations.append(ViolationDTO(
                self.rule_id, "Объём текста выходит за допустимый диапазон.",
                severity="ERROR", actual_value=f"{pages} стр.", expected_value=expected,
            ))
        if isinstance(doc, DocumentWithLayout) and doc.body_is_a4 is False:
            violations.append(ViolationDTO(
                self.rule_id, "Для основного текста используется формат страницы, отличный от А4.",
                severity="ERROR", expected_value="А4 (210 × 297 мм)",
            ))
        return violations
