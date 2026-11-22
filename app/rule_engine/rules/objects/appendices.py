"""Appendices validation rule."""

import re
from collections.abc import Iterator

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import APPENDIX_HEADER, appendix_headers, is_toc_entry
from app.rule_engine.utils import normalize_whitespace

TECHNICAL_ASSIGNMENT = re.compile(r"^(?:техническое задание|тз)(?:$|\s+(?:на|для)\s+|[:—–-])", re.IGNORECASE)


def _is_technical_assignment(title: str) -> bool:
    return bool(TECHNICAL_ASSIGNMENT.match(normalize_whitespace(title)))


def technical_assignment_ranges(doc: DocumentDTO) -> Iterator[range]:
    headers = list(appendix_headers(doc))
    ends = [index for index, _ in headers[1:]] + [len(doc.paragraphs)]
    for (index, match), end in zip(headers, ends):
        title = match.group(2).strip(". \t\r\n—–-")
        title_index = index + 1
        while title_index < end and not doc.paragraphs[title_index].text.strip():
            title_index += 1
        if _is_technical_assignment(title) or (
            not title and title_index < end and _is_technical_assignment(doc.paragraphs[title_index].text)
        ):
            yield range(index, end)


@register_rule("APPENDICES_FORMAT")
class AppendicesRule(BaseRule):
    """Validates that appendices have meaningful titles on the same line or immediate next line."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify that every appendix has an informative title.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        violations: list[ViolationDTO] = []

        for i, match in appendix_headers(doc):
            text = doc.paragraphs[i].text.strip()
            letter = match.group(1).upper()
            remainder = match.group(2).strip()

            # Check if title is present in the same paragraph
            same_line_title = re.sub(r"^[\.\s—–-]+", "", remainder).strip()
            has_title = False

            if same_line_title:
                has_title = True
            else:
                next_index = i + 1
                while next_index < len(doc.paragraphs) and not doc.paragraphs[next_index].text.strip():
                    next_index += 1
                if next_index < len(doc.paragraphs):
                    next_text = doc.paragraphs[next_index].text.strip()

                    # Title cannot be empty or another appendix header
                    if next_text and not APPENDIX_HEADER.match(next_text):
                        # A title is typically concise (<= 20 words) and not a multi-sentence body paragraph
                        words = next_text.split()
                        if len(words) <= 20:
                            has_title = True

            if not has_title:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message="Приложение должно иметь содержательное название",
                        location=LocationDTO(
                            paragraph_index=i,
                            item_title=f"Приложение {letter}",
                            snippet=text[:60],
                        ),
                        actual_value=text,
                        expected_value=f"ПРИЛОЖЕНИЕ {letter} — Содержательное название",
                    )
                )

        if params.get("check_technical_assignment", False):
            first_appendix = next((i for i, _ in appendix_headers(doc)), len(doc.paragraphs))
            for i, paragraph in enumerate(doc.paragraphs[:first_appendix]):
                title = normalize_whitespace(paragraph.text)
                if is_toc_entry(paragraph) or not _is_technical_assignment(title):
                    continue
                if paragraph.is_heading or title.casefold() in {"техническое задание", "тз"} or title.isupper():
                    violations.append(ViolationDTO(
                        self.rule_id, "Техническое задание ВКР следует разместить в приложении.",
                        LocationDTO(paragraph_index=i, snippet=title[:60]),
                        severity="ERROR", expected_value="Техническое задание в приложении",
                    ))

        return violations
