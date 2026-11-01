"""Appendices validation rule according to GOST 7.32."""

import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

APPENDIX_HEADER_REGEX = re.compile(r"^\s*ПРИЛОЖЕНИЕ\s+([А-ЯA-Z])\b(.*)$", re.IGNORECASE)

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

        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text:
                continue

            match = APPENDIX_HEADER_REGEX.match(text)
            if not match:
                continue

            letter = match.group(1).upper()
            found_appendices.append((i, letter, text))
            remainder = match.group(2).strip()

            # 1. Check prohibited letters according to GOST 7.32 (п. 5.7.2)
            if letter in FORBIDDEN_CYRILLIC_APP_LETTERS:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Обозначение приложения недопустимой буквой '{letter}' по ГОСТ 7.32 (п. 5.7.2). "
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
                            f"Обозначение приложения недопустимой латинской буквой '{letter}' по ГОСТ 7.32 (п. 5.7.2). "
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
                if i + 1 < len(doc.paragraphs):
                    next_p = doc.paragraphs[i + 1]
                    next_text = next_p.text.strip()
                    if next_text and not APPENDIX_HEADER_REGEX.match(next_text):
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
            body_text = "\n".join(doc.paragraphs[j].text for j in range(first_app_idx))

            for p_idx, letter, text in found_appendices:
                ref_pattern = rf"\bприложени[а-я]*\s+{re.escape(letter)}\b"
                if not re.search(ref_pattern, body_text, re.IGNORECASE):
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=f"В тексте работы отсутствует ссылка на Приложение {letter} (ГОСТ 7.32 п. 5.7.1).",
                            location=LocationDTO(
                                paragraph_index=p_idx,
                                item_title=f"Приложение {letter}",
                                snippet=text[:60],
                            ),
                            actual_value="Ссылка отсутствует",
                            expected_value=f"Ссылка на приложение {letter}",
                        )
                    )

        return violations
