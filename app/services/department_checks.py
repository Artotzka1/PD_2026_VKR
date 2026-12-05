"""Prepare evidence and summarize execution for each department criterion 1–10."""

import logging

from app.core.config import settings
from app.services.inspection_service import collect_evidence
from app.services.template_service import resolve_template
from app.adapters.converters.gotenberg import GotenbergClient
from app.adapters.extractors.pdf.layout_parser import parse_pdf
from app.adapters.extractors.language import check_language, LanguageCheckUnavailable
from app.adapters.extractors.image_text import extract_image_text
from app.rule_engine.rules.structure.inspection_utils import key

logger = logging.getLogger(__name__)
CRITERIA = {
    1: "TITLE_PAGE_THEME",
    2: "STUDENT_NAME",
    3: "SUPERVISOR_DETAILS",
    4: "TITLE_TEMPLATE",
    5: "ASSIGNMENT_TEMPLATE",
    6: "RUSSIAN_LANGUAGE",
    7: "FORBIDDEN_ANGLICISMS",
    8: "ANNOTATION_PAGE",
    9: "TOC_CONTENT",
    10: "TOC_PAGES",
}


def prepare_evidence(doc, path, config, reference=None):
    active = {name for name, params in config.items() if params.get("enabled", True)}
    if not active.intersection(CRITERIA.values()):
        return
    proof = collect_evidence(path, reference)
    doc.inspection = proof
    for kind, rule, default in (
        ("title", "TITLE_TEMPLATE", "itub_title_2025"),
        ("assignment", "ASSIGNMENT_TEMPLATE", "itub_assignment_2025"),
    ):
        params = config.get(rule, {"template_id": default})
        try:
            proof.templates[kind] = resolve_template(params)
        except (ValueError, OSError) as exc:
            logger.warning("Template unavailable: %s", exc)
    if active.intersection({"ANNOTATION_PAGE", "TOC_PAGES"}):
        try:
            data = GotenbergClient(settings.GOTENBERG_URL, settings.PDF_TIMEOUT_SECONDS).convert(path)
            proof.pages = parse_pdf(data)
        except Exception as exc:
            logger.warning("PDF evidence unavailable: %s", exc)
            proof.rendering_error = "Не удалось получить PDF с исходным оглавлением и необходимыми шрифтами."
    if "FORBIDDEN_ANGLICISMS" in active and config["FORBIDDEN_ANGLICISMS"].get("check_images", True):
        try:
            blocks, error = extract_image_text(path, timeout=settings.OCR_TIMEOUT_SECONDS)
            proof.supplementary.extend(blocks)
            proof.image_error = error
        except Exception as exc:
            logger.warning("OCR unavailable: %s", exc)
            proof.image_error = "Распознавание изображений не завершено."
    if "RUSSIAN_LANGUAGE" in active:
        if not settings.LANGUAGETOOL_URL:
            proof.linguistic_error = "Языковой анализатор не настроен. Орфография и пунктуация не проверены."
            return
        params = config["RUSSIAN_LANGUAGE"]
        # Begin at the annotation or introduction, excluding title metadata and assignment.
        start = next(
            (block.order for block in proof.blocks if key(block.text) in {"аннотация", "введение"}), None
        )
        body = proof.blocks[start:] if start is not None else proof.blocks
        end = next(
            (
                i
                for i, block in enumerate(body)
                if key(block.text).startswith(
                    (
                        "список источников",
                        "список использованных источников",
                        "библиографический список",
                        "приложение ",
                    )
                )
            ),
            len(body),
        )
        try:
            proof.linguistic_matches = check_language(
                body[:end] + [block for block in proof.supplementary if block.kind == "footnote"],
                settings.LANGUAGETOOL_URL,
                params,
                settings.LANGUAGE_TIMEOUT_SECONDS,
            )
        except LanguageCheckUnavailable as exc:
            proof.linguistic_matches = exc.matches
            logger.warning("Language analysis unavailable: %s", exc)
            proof.linguistic_error = "Языковой анализатор недоступен или проверка завершилась не полностью."


def summarize_checks(config, violations):
    results = []
    for number, rule in CRITERIA.items():
        if rule not in config or not config[rule].get("enabled", True):
            results.append({"criterion": number, "rule_id": rule, "status": "disabled", "messages": []})
            continue
        findings = [
            item
            for item in violations
            if item.rule_id == rule or (item.rule_id == "RULE_EXECUTION" and item.location.item_title == rule)
        ]
        failed = any(item.severity == "ERROR" for item in findings)
        unverified = any(
            item.check_status == "not_checked" or item.rule_id == "RULE_EXECUTION" for item in findings
        )
        status = {
            (False, False): "passed",
            (True, False): "failed",
            (False, True): "not_checked",
            (True, True): "partial",
        }[failed, unverified]
        results.append(
            {
                "criterion": number,
                "rule_id": rule,
                "status": status,
                "messages": [item.message for item in findings],
            }
        )
    return results
