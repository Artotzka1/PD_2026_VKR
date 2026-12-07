"""Required document structural sections validation rule."""

import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import is_toc_entry

DEFAULT_REQUIRED_SECTIONS: list[tuple[str, str]] = [
    ("АННОТАЦИЯ", r"^\s*аннотация\s*[:.]?\s*$"),
    ("ВВЕДЕНИЕ", r"^\s*введение\s*[:.]?\s*$"),
    ("ЗАКЛЮЧЕНИЕ", r"^\s*заключение\s*[:.]?\s*$"),
    (
        "СПИСОК ИСТОЧНИКОВ",
        r"^\s*(?:список\s+(?:использованн(?:ых|ой)|используем(?:ой|ых)|основной)?\s*(?:источников(?:\s+и\s+литературы)?|литературы(?:\s+и\s+источников)?)|список\s+(?:источников|литературы)|библиографический\s+список|библиография|литература)\b",
    ),
]


@register_rule("REQUIRED_SECTIONS")
class RequiredSectionsRule(BaseRule):
    """Validates the presence, ordering, and optional non-emptiness of mandatory structural sections."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify that all mandatory structural elements are present and properly ordered.

        Args:
            doc: Extracted document DTO.
            params: Parameters including optional 'required_sections' list of (name, regex) pairs
                    and 'check_empty' boolean flag.

        Returns:
            List of detected ViolationDTO instances (empty if all sections are compliant).
        """
        required = params.get("required_sections", DEFAULT_REQUIRED_SECTIONS)
        check_empty = bool(params.get("check_empty", False))
        found_sections: dict[str, int] = {}  # sec_name -> paragraph_index

        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text or is_toc_entry(p):
                continue

            # Skip numbered subchapters like "1.1 Введение в технологии" or "2.3 Введение"
            if re.match(r"^\s*(?:подраздел\s+)?\d+\.\d+", text, re.IGNORECASE):
                continue

            style_lower = (p.style_name or "").lower()
            is_heading_or_caps = (
                p.is_heading
                or text.isupper()
                or "heading" in style_lower
                or "заголовок" in style_lower
                or len(text.split()) <= 6
            )
            if not is_heading_or_caps:
                continue

            for sec_name, pattern in required:
                if sec_name in found_sections:
                    continue
                if re.search(pattern, text, re.IGNORECASE):
                    found_sections[sec_name] = i

        violations: list[ViolationDTO] = []

        # 1. Check for missing mandatory sections
        for sec_name, _ in required:
            if sec_name not in found_sections:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Отсутствует обязательный структурный элемент: {sec_name}",
                        location=LocationDTO(item_title=sec_name),
                        actual_value="Не найден",
                        expected_value=f"Наличие раздела '{sec_name}'",
                    )
                )

        # 2. Check logical ordering of found sections
        ordered_keys = [sec_name for sec_name, _ in required if sec_name in found_sections]
        for k in range(len(ordered_keys) - 1):
            curr_sec = ordered_keys[k]
            next_sec = ordered_keys[k + 1]
            if found_sections[curr_sec] > found_sections[next_sec]:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Нарушен порядок обязательных разделов: '{curr_sec}' "
                            f"расположен после раздела '{next_sec}'."
                        ),
                        location=LocationDTO(
                            paragraph_index=found_sections[curr_sec],
                            item_title=curr_sec,
                        ),
                        actual_value=f"Индекс {found_sections[curr_sec]} > {found_sections[next_sec]}",
                        expected_value=f"Раздел '{curr_sec}' должен предшествовать '{next_sec}'",
                    )
                )

        # 3. Optional: check for empty sections
        if check_empty:
            for sec_name in ("ВВЕДЕНИЕ", "ЗАКЛЮЧЕНИЕ"):
                if sec_name in found_sections:
                    p_idx = found_sections[sec_name]
                    has_content = False
                    for j in range(p_idx + 1, min(p_idx + 10, len(doc.paragraphs))):
                        pj = doc.paragraphs[j]
                        pj_text = pj.text.strip()
                        if not pj_text:
                            continue
                        if pj.is_heading or any(re.search(pat, pj_text, re.IGNORECASE) for _, pat in required):
                            break
                        if len(pj_text) >= 15:
                            has_content = True
                            break

                    if not has_content:
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="WARNING",
                                message=f"Раздел '{sec_name}' пуст или не содержит текста.",
                                location=LocationDTO(
                                    paragraph_index=p_idx,
                                    item_title=sec_name,
                                ),
                                actual_value="Текст отсутствует",
                                expected_value="Содержательный текст раздела",
                            )
                        )

        return violations
