"""Tables format and cross-references validation rule."""
import re
from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

TABLE_CAPTION_REGEX = re.compile(r"^Таблица\s+(\d+(?:\.\d+)*)\s*[—–-]\s*(.+)$", re.IGNORECASE)
TABLE_CONTINUATION_REGEX = re.compile(r"^Продолжение\s+таблицы?\s+\d+(?:\.\d+)*\s*$", re.IGNORECASE)


@register_rule("TABLES_FORMAT")
class TablesRule(BaseRule):
    """Validates table captions formatting (alignment, indent, dot) and cross-references in text."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        violations: list[ViolationDTO] = []
        tables: list[tuple[int, str, ParagraphDTO]] = []
        caption_indices: set[int] = set()

        # 1. Identify all table captions and continuations
        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text:
                continue

            match = TABLE_CAPTION_REGEX.match(text)
            if match:
                tbl_num = match.group(1)
                tables.append((i, tbl_num, p))
                caption_indices.add(i)
                continue
            
            # Если это "Продолжение таблицы X", просто помечаем как часть таблицы, 
            # но не проверяем для него отступы/выравнивание/точки.
            if TABLE_CONTINUATION_REGEX.match(text):
                caption_indices.add(i)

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

        # 3. Check cross-references in non-caption text
        body_text = "\n".join(
            p.text for idx, p in enumerate(doc.paragraphs) if idx not in caption_indices
        )

        for p_idx, tbl_num, p in tables:
            caption_text = p.text.strip()
            ref_pattern = rf"(?:\b|\()(?:\u0442\u0430\u0431\u043b\u0438\u0446[а-я]*|\u0442\u0430\u0431\u043b\.?)\s+{re.escape(tbl_num)}(?!(?:\.\d|\d))"
            
            if not re.search(ref_pattern, body_text, re.IGNORECASE):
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