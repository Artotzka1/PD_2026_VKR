"""Appendices validation rule according to GOST 7.32."""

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

FORBIDDEN_CYRILLIC_APP_LETTERS = set("ЁЗЙОЧЬЪЫ")
FORBIDDEN_LATIN_APP_LETTERS = set("IO")

ALLOWED_CYRILLIC_SEQUENCE = "АБВГДЕЖИКЛМНПРСТУФХЦШЩЭЮЯ"
ALLOWED_LATIN_SEQUENCE = "ABCDEFGHJKLMNPQRSTUVWXYZ"


@register_rule("APPENDICES_FORMAT")
class AppendicesRule(BaseRule):
    """Validates appendices formatting: GOST lettering rules, alphabetical sequence, titles, and text references."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify that every appendix complies with GOST 7.32 rules.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        violations: list[ViolationDTO] = []
        found_appendices: list[tuple[int, str, str]] = []  # (p_idx, letter, text)

        for i, match in appendix_headers(doc):
            text = doc.paragraphs[i].text.strip()
            letter = match.group(1).upper()
            found_appendices.append((i, letter, text))
            remainder = match.group(2).strip()

            # 1. Check prohibited letters according to GOST 7.32 (п. 6.17.4)
            if letter in FORBIDDEN_CYRILLIC_APP_LETTERS:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Обозначение приложения недопустимой буквой '{letter}' по ГОСТ 7.32 (п. 6.17.4). "
                            f"Запрещены буквы: Ё, З, Й, О, Ч, Ь, Ъ, Ы."
                        ),
                        location=LocationDTO(
                            paragraph_index=i,
                            item_title=f"Приложение {letter}",
                            snippet=text[:60],
                        ),
                        actual_value=f"Приложение {letter}",
                        expected_value="Допустимая буква алфавита (исключая Ё, З, Й, О, Ч, Ь, Ъ, Ы)",
                    )
                )
            elif letter in FORBIDDEN_LATIN_APP_LETTERS:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Обозначение приложения недопустимой латинской буквой '{letter}' по ГОСТ 7.32 (п. 6.17.4). "
                            f"В латинице запрещены буквы I и O."
                        ),
                        location=LocationDTO(
                            paragraph_index=i,
                            item_title=f"Приложение {letter}",
                            snippet=text[:60],
                        ),
                        actual_value=f"Приложение {letter}",
                        expected_value="Допустимая латинская буква (исключая I, O)",
                    )
                )

            # 2. Check if title is present in the same paragraph or next paragraph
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
                        # A title is typically concise (<= 25 words) and not a multi-sentence body paragraph
                        words = next_text.split()
                        if len(words) <= 25:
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

        # 3. Check sequential alphabetical order when multiple appendices exist
        if len(found_appendices) > 1:
            first_letter = found_appendices[0][1]
            is_cyrillic = first_letter in ALLOWED_CYRILLIC_SEQUENCE
            sequence = ALLOWED_CYRILLIC_SEQUENCE if is_cyrillic else ALLOWED_LATIN_SEQUENCE

            prev_idx = sequence.index(first_letter) if first_letter in sequence else -1
            for p_idx, letter, text in found_appendices[1:]:
                if letter in sequence:
                    curr_idx = sequence.index(letter)
                    if curr_idx <= prev_idx:
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="ERROR",
                                message=(
                                    f"Нарушена алфавитная последовательность приложений: "
                                    f"'{letter}' следует после '{sequence[prev_idx]}'."
                                ),
                                location=LocationDTO(
                                    paragraph_index=p_idx,
                                    item_title=f"Приложение {letter}",
                                    snippet=text[:60],
                                ),
                                actual_value=f"Приложение {letter}",
                                expected_value="Алфавитный порядок",
                            )
                        )
                    prev_idx = curr_idx

        # 4. Check references in preceding document body (if body paragraphs exist before first appendix)
        if found_appendices and found_appendices[0][0] > 0:
            first_app_idx = found_appendices[0][0]
            body_text = "\n".join(
                paragraph.text for paragraph in doc.paragraphs[:first_app_idx]
                if not is_toc_entry(paragraph)
            )

            for p_idx, letter, text in found_appendices:
                ref_pattern = rf"\bприложени[а-я]*\s+{re.escape(letter)}\b"
                if not re.search(ref_pattern, body_text, re.IGNORECASE):
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=f"В тексте работы отсутствует ссылка на Приложение {letter} (ГОСТ 7.32 п. 6.17.2).",
                            location=LocationDTO(
                                paragraph_index=p_idx,
                                item_title=f"Приложение {letter}",
                                snippet=text[:60],
                            ),
                            actual_value="Ссылка отсутствует",
                            expected_value=f"Ссылка на приложение {letter}",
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
