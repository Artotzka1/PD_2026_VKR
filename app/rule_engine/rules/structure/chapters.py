"""Chapters count, numbering, and conclusions validation rule."""

import re

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule

TECHNICAL_OUTPUT_REGEX = re.compile(
    r"\bвывод\s+(?:данных|информации|строк[иа]|сигнал[а-я]*|на\s+экран|на\s+печать|в\s+консоль|результат[а-я]*)",
    re.IGNORECASE,
)
CONCLUSION_START_REGEX = re.compile(
    r"^\s*(?:вывод[ыа]?\b|в\s+качестве\s+вывод|подводя\s+итог|таким\s+образом|в\s+заключение\s+главы)",
    re.IGNORECASE,
)


@register_rule("CHAPTERS_COUNT")
class ChaptersCountRule(BaseRule):
    """Validates that the document has at least min_chapters, sequential numbering, and each has conclusions."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Verify the number of main chapters, sequential numbering, and presence of conclusions in each.

        Args:
            doc: Extracted document DTO.
            params: Parameters including 'min_chapters' (default 3) and
                    'conclusions_severity' (default 'WARNING').

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        min_chapters = int(params.get("min_chapters", 3))
        conclusions_severity = str(params.get("conclusions_severity", "WARNING"))
        violations: list[ViolationDTO] = []

        # Find all numbered Level 1 chapters
        chapters: list[tuple[int, int, ParagraphDTO]] = []  # (paragraph_index, chapter_number, paragraph)

        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text:
                continue

            style_lower = (p.style_name or "").lower()
            is_heading_candidate = (
                p.is_heading
                or "heading" in style_lower
                or "заголовок" in style_lower
                or text.isupper()
            )
            if not is_heading_candidate:
                continue

            # Must not be a subsection like 1.1 or 2.3
            if re.match(r"^\s*(?:подраздел\s+)?\d+\.\d+", text, re.IGNORECASE):
                continue

            # Must start with a chapter number: "1 ", "1.", "ГЛАВА 1", "РАЗДЕЛ 1"
            m = re.match(r"^\s*(?:глава|раздел)?\s*(\d+)[\.\s]+", text, re.IGNORECASE)
            if m:
                ch_num = int(m.group(1))
                chapters.append((i, ch_num, p))

        # 1. Check chapter count
        if len(chapters) < min_chapters:
            violations.append(
                ViolationDTO(
                    rule_id=self.rule_id,
                    severity="ERROR",
                    message=(
                        f"Недостаточное количество глав в основной части работы. "
                        f"Требуется минимум {min_chapters}, обнаружено {len(chapters)}."
                    ),
                    location=LocationDTO(item_title="Главы основной части"),
                    actual_value=str(len(chapters)),
                    expected_value=f">= {min_chapters}",
                )
            )

        # 2. Check sequential numbering of chapters
        expected_ch = 1
        for ch_idx, ch_num, ch_p in chapters:
            if ch_num != expected_ch:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity="ERROR",
                        message=(
                            f"Нарушена последовательность нумерации глав. "
                            f"Ожидалась глава {expected_ch}, обнаружена {ch_num} ('{ch_p.text.strip()}')."
                        ),
                        location=LocationDTO(
                            paragraph_index=ch_idx,
                            snippet=ch_p.text.strip()[:60],
                        ),
                        actual_value=str(ch_num),
                        expected_value=str(expected_ch),
                    )
                )
            expected_ch = max(expected_ch, ch_num) + 1

        # 3. Check conclusions for each chapter
        for k, (ch_idx, _, ch_p) in enumerate(chapters):
            start_idx = ch_idx + 1
            end_idx = chapters[k + 1][0] if k + 1 < len(chapters) else len(doc.paragraphs)

            # Collect non-empty paragraphs in this chapter
            chapter_paras: list[tuple[int, ParagraphDTO]] = []
            for p_idx in range(start_idx, end_idx):
                para = doc.paragraphs[p_idx]
                para_text = para.text.strip()
                if not para_text:
                    continue
                # Stop searching if structural conclusion section is reached
                if re.match(r"^\s*(?:заключение|список|приложение)\b", para_text, re.IGNORECASE):
                    break
                chapter_paras.append((p_idx, para))

            has_conclusions = False
            total_paras = len(chapter_paras)

            for pos, (p_idx, para) in enumerate(chapter_paras):
                p_text = para.text.strip()

                # Case A: Dedicated subheading for conclusions (e.g. "1.4 Выводы", "Выводы по главе 1")
                if para.is_heading or "heading" in (para.style_name or "").lower():
                    if re.search(r"\bвывод[ыа]?(?:ми|ов)?\b", p_text, re.IGNORECASE):
                        has_conclusions = True
                        break

                # Case B: Paragraph starts with conclusion keywords
                if CONCLUSION_START_REGEX.match(p_text):
                    has_conclusions = True
                    break

                # Case C: Located in the ending segment (last 4 paragraphs or last 30% of chapter)
                # and contains "вывод", but NOT technical output phrasing
                is_ending_segment = (total_paras <= 4) or (pos >= total_paras - 4) or (pos >= int(total_paras * 0.7))
                if is_ending_segment and re.search(r"\bвывод[ыа]?(?:ми|ов)?\b", p_text, re.IGNORECASE):
                    if not TECHNICAL_OUTPUT_REGEX.search(p_text):
                        has_conclusions = True
                        break

            if not has_conclusions:
                violations.append(
                    ViolationDTO(
                        rule_id=self.rule_id,
                        severity=conclusions_severity,
                        message=f"В главе '{ch_p.text.strip()}' отсутствуют выводы.",
                        location=LocationDTO(
                            paragraph_index=ch_idx,
                            snippet=ch_p.text.strip()[:60],
                        ),
                        actual_value="Выводы отсутствуют",
                        expected_value="Наличие выводов в конце главы",
                    )
                )

        return violations
