"""Tables format, sequential numbering, and cross-references validation rule."""

import re

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

TABLE_CAPTION_REGEX = re.compile(r"^Таблица\s+(\d+(?:\.\d+)*)\s*[—–-]\s*(.+)$", re.IGNORECASE)
TABLE_CONTINUATION_REGEX = re.compile(
    r"^(?:Продолжение|Окончание)\s+таблицы\s+(\d+(?:\.\d+)*)\s*$",
    re.IGNORECASE,
)


@register_rule("TABLES_FORMAT")
class TablesRule(BaseRule):
    """Validates table captions formatting (alignment, indent, dot), sequential numbering, and cross-references."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Validate table captions, sequential numbering, and cross-references throughout document.

        Args:
            doc: Extracted document DTO.
            params: Rule parameters (optional).

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        violations: list[ViolationDTO] = []
        tables: list[tuple[int, str, ParagraphDTO]] = []
        caption_indices: set[int] = set()
        previous_table_number = None

        # 1. Identify all table captions and continuations
        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text:
                continue

            match = TABLE_CAPTION_REGEX.match(text)
            if match:
                tbl_num = match.group(1)
                previous_table_number = tbl_num
                tables.append((i, tbl_num, p))
                caption_indices.add(i)
                continue

            # A continuation label is not a reference to the table.
            continuation = TABLE_CONTINUATION_REGEX.fullmatch(text)
            if continuation:
                caption_indices.add(i)
                if not params.get("check_continuation_labels", True):
                    continue
                number = continuation.group(1)
                if number != previous_table_number or p.alignment not in ("LEFT", None) or abs(p.indent_mm) >= 1:
                    violations.append(ViolationDTO(
                        self.rule_id,
                        "Подпись продолжения или окончания должна совпадать с номером таблицы и стоять слева без отступа.",
                        LocationDTO(paragraph_index=i, snippet=text[:60]),
                        severity="ERROR", actual_value=text,
                        expected_value=f"Номер текущей таблицы: {previous_table_number or 'не найден'}",
                    ))

        # 2. Check alignment, indent, and dot for MAIN captions only
        for p_idx, tbl_num, p in tables:
            text = p.text.strip()
            is_left_aligned = p.alignment in ("LEFT", None)
            is_no_indent = p.indent_mm < 1.0

            if not (is_left_aligned and is_no_indent):
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Подпись таблицы '{tbl_num}' должна быть выровнена по левому краю "
                            f"без абзацного отступа. Обнаружено выравнивание: {p.alignment or 'по умолчанию'}, "
                            f"отступ: {p.indent_mm:.1f} мм."
                        ),
                        location=LocationDTO(paragraph_index=p_idx, snippet=text[:60]),
                        actual_value=f"alignment={p.alignment}, indent={p.indent_mm:.1f} мм",
                        expected_value="alignment=LEFT, indent < 1.0 мм",
                    )
                )

            if text.endswith("."):
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="WARNING",
                        message=f"В конце названия таблицы '{tbl_num}' точка не ставится.",
                        location=LocationDTO(paragraph_index=p_idx, snippet=text[:60]),
                        actual_value=text[-10:],
                        expected_value="Без точки",
                    )
                )

        # 4. Check sequential numbering of tables (п. 20 регламента)
        seen_tbl_nums: set[str] = set()
        chapter_sub_nums: dict[int, int] = {}

        for p_idx, tbl_num, p in tables:
            # Check duplicate numbers
            if tbl_num in seen_tbl_nums:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Дублирование номера таблицы '{tbl_num}' (п. 20 регламента).",
                        location=LocationDTO(paragraph_index=p_idx, snippet=p.text.strip()[:60]),
                        actual_value=f"Таблица {tbl_num} (повторно)",
                        expected_value="Уникальный номер таблицы",
                    )
                )
            seen_tbl_nums.add(tbl_num)

        # Check sequence across multiple tables
        if len(tables) > 1:
            first_parts = tables[0][1].split(".")
            expected_simple_num = int(first_parts[0]) if (len(first_parts) == 1 and first_parts[0].isdigit()) else 1

            for p_idx, tbl_num, p in tables:
                parts = tbl_num.split(".")
                if len(parts) == 1 and parts[0].isdigit():
                    actual_num = int(parts[0])
                    if actual_num != expected_simple_num:
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="ERROR",
                                message=(
                                    f"Нарушена сквозная нумерация таблиц (п. 20 регламента). "
                                    f"Ожидался номер '{expected_simple_num}', обнаружен '{tbl_num}'."
                                ),
                                location=LocationDTO(paragraph_index=p_idx, snippet=p.text.strip()[:60]),
                                actual_value=f"Таблица {tbl_num}",
                                expected_value=f"Таблица {expected_simple_num}",
                            )
                        )
                    expected_simple_num = max(expected_simple_num, actual_num) + 1
                elif len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                    ch_idx, sub_idx = int(parts[0]), int(parts[1])
                    expected_sub = chapter_sub_nums.get(ch_idx, 1)
                    if sub_idx != expected_sub:
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity="ERROR",
                                message=(
                                    f"Нарушена нумерация таблиц в главе {ch_idx} (п. 20 регламента). "
                                    f"Ожидался номер '{ch_idx}.{expected_sub}', обнаружен '{tbl_num}'."
                                ),
                                location=LocationDTO(paragraph_index=p_idx, snippet=p.text.strip()[:60]),
                                actual_value=f"Таблица {tbl_num}",
                                expected_value=f"Таблица {ch_idx}.{expected_sub}",
                            )
                        )
                    chapter_sub_nums[ch_idx] = max(expected_sub, sub_idx) + 1

        # 5. Check cross-references in non-caption text and table cells
        body_parts = [
            p.text for idx, p in enumerate(doc.paragraphs) if idx not in caption_indices
        ]
        for tbl in doc.tables:
            for row in tbl.text_content:
                for cell in row:
                    if cell.strip():
                        body_parts.append(cell.strip())

        full_search_text = "\n".join(body_parts)

        for p_idx, tbl_num, p in tables:
            caption_text = p.text.strip()
            ref_pattern = rf"(?:\b|\()(?:\u0442\u0430\u0431\u043b\u0438\u0446[а-я]*|\u0442\u0430\u0431\u043b\.?)\s+{re.escape(tbl_num)}(?!(?:\.\d|\d))"
            if not re.search(ref_pattern, full_search_text, re.IGNORECASE):
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=f"Отсутствует ссылка на таблицу {tbl_num} в тексте",
                        location=LocationDTO(paragraph_index=p_idx, snippet=caption_text[:60]),
                        actual_value="Ссылка отсутствует",
                        expected_value=f"Ссылка на таблицу {tbl_num}",
                    )
                )

        return violations
