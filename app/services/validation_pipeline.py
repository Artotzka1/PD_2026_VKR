import logging
from typing import Any

from app.adapters.extractors.docx.document_parser import DocxExtractor
from app.api.schemas.report import LocationDTO as LocationSchema, ViolationSchema
from app.domain.dto.violation import ViolationDTO
from app.rule_engine import RuleEngine
from app.services.docx_layout import add_docx_layout
from app.services.profile_service import ProfileService
from app.services.department_checks import prepare_evidence, summarize_checks

logger = logging.getLogger(__name__)


class ValidationPipeline:
    """Document compliance validation pipeline orchestrating extraction and rule checking."""

    def __init__(self) -> None:
        self.extractor = DocxExtractor()

    def process_file(
        self,
        file_path: str,
        profile_config: dict[str, Any],
        originality_percent: float | None = None,
        reference_data: dict | None = None,
    ) -> tuple[bool, int, int, list[dict[str, Any]], dict[str, int]]:
        """
        Executes end-to-end extraction and rule validation for a .docx document.

        Args:
            file_path: Filesystem path to the .docx document.
            profile_config: Rule configurations dictionary.
            originality_percent: Optional score entered from the originality certificate.

        Returns:
            tuple containing:
                - is_valid (bool): True when enabled checks are complete and total_errors == 0.
                - total_errors (int): Count of violations with severity == 'ERROR'.
                - total_warnings (int): Count of violations with severity == 'WARNING'.
                - violations_dict_list (list[dict]): Serialized violations according to ViolationSchema.
                - stats (dict): Document statistics: total_paragraphs, total_tables, total_sections.
        """
        profile_config = ProfileService.validate_rules(profile_config)
        # 1. Extract DTO
        doc_dto = self.extractor.extract(file_path)
        layout_rules = (
            "HEADINGS_FORMAT",
            "HEADINGS_SPACING",
            "SECTIONS_NEW_PAGE",
            "ORPHAN_LINES",
            "DOCUMENT_VOLUME",
            "PARAGRAPH_INDENT",
            "AI_GENERATION_CHECK",
        )
        if any(
            rule_id in profile_config and profile_config[rule_id].get("enabled", True)
            for rule_id in layout_rules
        ):
            doc_dto = add_docx_layout(doc_dto, file_path)
        prepare_evidence(doc_dto, file_path, profile_config, reference_data)
        self.applied_templates = doc_dto.inspection.templates if doc_dto.inspection else {}
        if isinstance(profile_config.get("ORIGINALITY_PERCENT"), dict):
            profile_config = {
                **profile_config,
                "ORIGINALITY_PERCENT": {
                    **profile_config["ORIGINALITY_PERCENT"],
                    "reported_percent": originality_percent,
                },
            }

        # 2. Instantiate engine
        engine = RuleEngine(profile_config)

        # 3. Run validation
        violations: list[ViolationDTO] = engine.run(doc_dto, report_failed_rules=True)
        self.check_results = summarize_checks(profile_config, violations)
        self.is_complete = all(
            item["status"] not in {"not_checked", "partial"} for item in self.check_results
        )
        if any(item.rule_id == "RULE_EXECUTION" for item in violations):
            self.is_complete = False

        # 4. Calculate metrics
        total_errors = sum(1 for v in violations if v.severity == "ERROR")
        total_warnings = sum(1 for v in violations if v.severity == "WARNING")
        is_valid = total_errors == 0 and self.is_complete

        # Serialize violations according to ViolationSchema
        violations_dict_list: list[dict[str, Any]] = []
        for v in violations:
            loc = v.location
            loc_schema = LocationSchema(
                page_number=loc.page_number if loc else None,
                paragraph_index=loc.paragraph_index if loc else None,
                item_title=loc.item_title if loc else None,
                snippet=loc.snippet if loc else None,
            )
            violation_schema = ViolationSchema(
                rule_id=v.rule_id,
                severity=v.severity,
                message=v.message,
                location=loc_schema,
                actual_value=v.actual_value,
                expected_value=v.expected_value,
                check_status=v.check_status,
            )
            violations_dict_list.append(violation_schema.model_dump())

        stats = {
            "total_paragraphs": len(doc_dto.paragraphs),
            "total_tables": len(doc_dto.tables),
            "total_sections": len(doc_dto.section_margins) or 1,
        }

        # 5. Return tuple
        return is_valid, total_errors, total_warnings, violations_dict_list, stats
