"""Headings format validation rule for Level 1 and Level 2 headings."""

import re

from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.document_layout import DocumentWithLayout, ParagraphLayout, paragraph_layout
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.body_boundaries import is_toc_entry

# Subsection number followed by a dot: "3.1.", "1.2.3." (but not "3.1" or "3.1.2")
L2_NUMBER_WITH_DOT_REGEX = re.compile(r"^\s*(?:подраздел\s+)?(\d+(?:\.\d+)+)\.(?!\d)", re.IGNORECASE)
L2_NUMBER = re.compile(r"^(?:подраздел\s+)?\d+(?:\.\d+)+(?=[.\s]|$)", re.IGNORECASE)

# Abbreviation: a standalone word of two or more capital letters ("OSPF", "СУБД", "IP")
ABBREVIATION_REGEX = re.compile(r"\b[A-ZА-ЯЁ]{2,}\b")
HEADING_STYLE_LEVEL = re.compile(r"\b(?:heading|заголовок)\s*(\d+)\b", re.IGNORECASE)
HYPHENATION = re.compile(r"\u00ad|[^\W\d_][-‐][ \t]*\n[ \t]*[^\W\d_]")
FIRST_LEVEL_ABBREVIATIONS = re.compile(
    r"\b(?:ИИ|ИТ|ВКР|ГОСТ|СУБД|ЭВМ|НИР|ТЗ|API|HTTP|IP|OSPF|SQL|UML)\b"
    r"|\b(?:[A-ZА-ЯЁ]\.\s*){2,}"
)


def _is_heading_paragraph(p: ParagraphDTO, layout: ParagraphLayout | None = None) -> bool:
    """Determine whether paragraph is a heading by flag or style name."""
    if is_toc_entry(p):
        return False
    if p.is_heading or (layout and layout.outline_level is not None):
        return True
    style_lower = (p.style_name or "").lower()
    return "heading" in style_lower or "заголовок" in style_lower


def _determine_heading_level(p: ParagraphDTO) -> int | None:
    """Classify heading into Level 1 or Level 2 according to university guidelines.

    Level 1:
        - Style 'Heading 1', 'Заголовок 1'
        - Text starts with a single number ('1 НАЗВАНИЕ', '1. НАЗВАНИЕ', 'ГЛАВА 1')
        - Structural sections ('ВВЕДЕНИЕ', 'ЗАКЛЮЧЕНИЕ', 'СОДЕРЖАНИЕ', etc.)

    Level 2:
        - Style 'Heading 2', 'Заголовок 2'
        - Subsection numbers like '1.1', '2.3', '1.1.2'
    """
    text = p.text.strip()
    if not text:
        return None

    style_lower = (p.style_name or "").lower()

    style_level = HEADING_STYLE_LEVEL.search(style_lower)
    if style_level and int(style_level.group(1)) > 2:
        return int(style_level.group(1))

    # Subsection numbering like 1.1, 2.3, 1.1.2 takes precedence for Level 2
    has_sub_number = bool(re.match(r"^\s*(?:подраздел\s+)?\d+(?:\.\d+)+", text, flags=re.IGNORECASE))
    if has_sub_number or "heading 2" in style_lower or "заголовок 2" in style_lower:
        return 2

    # Section numbering like "1 ", "1.", "1 -", "ГЛАВА 1"
    has_single_number = bool(re.match(r"^\s*(?:глава|раздел)?\s*\d+([\.\s]|$)", text, flags=re.IGNORECASE))

    # Structural sections (always Level 1)
    structural_sections = (
        "введение",
        "заключение",
        "аннотация",
        "содержание",
        "список использованных источников",
        "список источников",
        "список литературы",
        "библиографический список",
        "приложение",
    )
    clean_lower = text.lower()
    is_structural = any(clean_lower.startswith(sec) for sec in structural_sections)

    if (
        "heading 1" in style_lower
        or "заголовок 1" in style_lower
        or has_single_number
        or is_structural
    ):
        return 1

    return None


@register_rule("HEADINGS_FORMAT")
class HeadingsFormatRule(BaseRule):
    """Validates formatting requirements for Level 1 and Level 2 headings."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Validate all heading paragraphs for typography and formatting compliance.

        Args:
            doc: Extracted document DTO.
            params: Parameters including 'l1_max_indent_mm' (default 1.0),
                    'l2_expected_indent_mm' (default 12.5),
                    'l2_indent_tolerance_mm' (default 1.5),
                    'l1_expected_alignment' (default 'CENTER'),
                    'l2_allowed_alignments' (default ['LEFT']),
                    'abbreviations_severity' (default 'WARNING').

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        l1_max_indent_mm = float(params.get("l1_max_indent_mm", 1.0))
        l2_expected_indent_mm = float(params.get("l2_expected_indent_mm", 12.5))
        l2_indent_tolerance_mm = float(params.get("l2_indent_tolerance_mm", 1.5))
        l1_expected_alignment = str(params.get("l1_expected_alignment", "CENTER")).upper()
        l2_allowed_alignments = [str(a).upper() for a in params.get("l2_allowed_alignments", ["LEFT"])]
        abbreviations_severity = str(params.get("abbreviations_severity", "WARNING"))

        violations: list[ViolationDTO] = []

        for i, p in enumerate(doc.paragraphs):
            text = p.text.strip()
            if not text:
                continue

            layout = paragraph_layout(doc, i)
            if not _is_heading_paragraph(p, layout):
                continue

            level = _determine_heading_level(p)
            if layout and layout.outline_level is not None:
                level = layout.outline_level
            snippet = text[:60]
            location = LocationDTO(paragraph_index=i, snippet=snippet)
            alignment = p.alignment if p.alignment is not None or layout is None else "LEFT"
            text_runs = [run for run in p.runs if run.text.strip()]
            bold = layout.bold if layout else (all(run.is_bold for run in text_runs) if text_runs else None)
            if level in (1, 2) and bold is False:
                violations.append(ViolationDTO(
                    self.rule_id, f"Заголовок {level} уровня должен быть полужирным.", location,
                    severity="ERROR", expected_value="Полужирное начертание всего заголовка",
                ))
            if layout and layout.underlined:
                violations.append(ViolationDTO(
                    self.rule_id, "Подчёркивание в заголовке не допускается.", location,
                    severity="ERROR", expected_value="Без подчёркивания",
                ))
            if HYPHENATION.search(text) or (layout and layout.soft_hyphen):
                violations.append(ViolationDTO(
                    self.rule_id, "Перенос слов в заголовке не допускается.", location,
                    severity="ERROR", expected_value="Без переноса слов",
                ))
            elif layout and layout.automatic_hyphenation:
                violations.append(ViolationDTO(
                    self.rule_id, "Для заголовка включён автоматический перенос слов.", location,
                    expected_value="Отключить перенос слов в заголовке",
                ))
            if text.endswith("."):
                violations.append(ViolationDTO(
                    self.rule_id, "Точка в конце заголовка не допускается.", location,
                    severity="ERROR", actual_value=text[-10:], expected_value="Без точки в конце",
                ))

            if level == 1:
                if any(c.isalpha() for c in text) and not text.isupper():
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message="Заголовок 1 уровня должен быть написан ПРОПИСНЫМИ буквами.",
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=text,
                            expected_value=text.upper(),
                        )
                    )

                # 2. Level 1 must be without paragraph indent (< 1.0 mm)
                if abs(p.indent_mm) >= l1_max_indent_mm:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                f"Заголовок 1 уровня должен быть без абзацного отступа. "
                                f"Обнаружен отступ {p.indent_mm:.1f} мм."
                            ),
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=f"{p.indent_mm:.1f} мм",
                            expected_value="0.0 мм",
                        )
                    )

                # 3. Level 1 must be centered (unknown alignment is not judged)
                if alignment is not None and alignment.upper() != l1_expected_alignment:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                f"Заголовок 1 уровня должен быть выровнен по центру. "
                                f"Обнаружено выравнивание: {alignment}."
                            ),
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=alignment,
                            expected_value=l1_expected_alignment,
                        )
                    )

                abbreviations = FIRST_LEVEL_ABBREVIATIONS.findall(text)
                if abbreviations:
                    found = ", ".join(dict.fromkeys(value.strip() for value in abbreviations))
                    violations.append(ViolationDTO(
                        self.rule_id, f"В заголовках не допускаются аббревиатуры и сокращения: {found}.",
                        location, severity=abbreviations_severity,
                        actual_value=found, expected_value="Без аббревиатур",
                    ))

            elif level == 2:
                # 1. Level 2 must NOT be ALL CAPS; must be capitalized lowercase
                title_part = re.sub(
                    r"^\s*(?:подраздел\s+)?\d+(?:\.\d+)+[\.\s]*", "", text, flags=re.IGNORECASE
                ).strip()

                letters = [c for c in title_part if c.isalpha()]
                is_all_caps = len(letters) > 1 and title_part.isupper()
                if is_all_caps:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                "Заголовок 2 уровня должен быть написан с прописной буквы строчными "
                                "(не допускается весь заголовок прописными буквами)."
                            ),
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=text,
                            expected_value="С прописной буквы строчными",
                        )
                    )
                elif letters and letters[0].islower():
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message="Заголовок 2 уровня должен начинаться с прописной буквы.",
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=text,
                            expected_value="С первой прописной буквы",
                        )
                    )

                # 2. Level 2 must have paragraph indent 12.5 mm (±1.5 mm)
                if abs(p.indent_mm - l2_expected_indent_mm) > l2_indent_tolerance_mm:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                f"Заголовок 2 уровня должен иметь абзацный отступ {l2_expected_indent_mm:.1f} мм "
                                f"(допуск ±{l2_indent_tolerance_mm:.1f} мм). "
                                f"Обнаружен отступ {p.indent_mm:.1f} мм."
                            ),
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=f"{p.indent_mm:.1f} мм",
                            expected_value=f"{l2_expected_indent_mm:.1f} мм",
                        )
                    )

                # 3. Level 2 must be left-aligned (unknown alignment is not judged)
                if alignment is not None and alignment.upper() not in l2_allowed_alignments:
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message=(
                                f"Заголовок 2 уровня должен быть выровнен по левому краю. "
                                f"Обнаружено выравнивание: {alignment}."
                            ),
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=alignment,
                            expected_value=" / ".join(l2_allowed_alignments),
                        )
                    )

                # 4. No dot after the subsection number ("3.1 Название", not "3.1. Название")
                number_match = L2_NUMBER_WITH_DOT_REGEX.match(text)
                if number_match:
                    number = number_match.group(1)
                    violations.append(
                        ViolationDTO(
                            rule_id=self.rule_id,
                            severity="ERROR",
                            message="После порядкового номера заголовка 2 уровня точка не ставится.",
                            location=LocationDTO(paragraph_index=i, snippet=snippet),
                            actual_value=f"{number}.",
                            expected_value=number,
                        )
                    )
                elif not L2_NUMBER.match(text) and not (layout and layout.automatically_numbered):
                    violations.append(ViolationDTO(
                        self.rule_id, "У заголовка второго уровня отсутствует номер подраздела.",
                        location, severity="ERROR", expected_value="Номер подраздела, например 1.1",
                    ))

                # 5. No abbreviations (skipped for ALL CAPS titles: every word would match)
                if not is_all_caps:
                    abbreviations = ABBREVIATION_REGEX.findall(title_part)
                    if abbreviations:
                        found = ", ".join(dict.fromkeys(abbreviations))
                        violations.append(
                            ViolationDTO(
                                rule_id=self.rule_id,
                                severity=abbreviations_severity,
                                message=f"В заголовках не допускаются аббревиатуры и сокращения: {found}.",
                                location=LocationDTO(paragraph_index=i, snippet=snippet),
                                actual_value=found,
                                expected_value="Без аббревиатур",
                            )
                        )

        return violations


@register_rule("HEADINGS_SPACING")
class HeadingsSpacingRule(BaseRule):
    """Check the spacing where a heading meets another paragraph."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        if not isinstance(doc, DocumentWithLayout):
            return []
        limit_mm = float(params.get("max_gap_mm", 15))
        violations = []
        content = _content_indices(doc)
        for left_index, right_index in zip(content, content[1:]):
            left, right = doc.paragraphs[left_index], doc.paragraphs[right_index]
            before = doc.layout.get(left_index)
            after = doc.layout.get(right_index)
            if before is None or after is None or _starts_new_page(doc, before, after):
                continue
            if not _are_adjacent_blocks(before, after, right_index - left_index):
                continue
            left_heading = _is_heading_paragraph(left, before) and left.text.strip()
            right_heading = _is_heading_paragraph(right, after) and right.text.strip()
            if not left_heading and not right_heading:
                continue
            gap_pt = 0.0
            blank_lines_pt = 0.0
            for index in range(left_index + 1, right_index + 1):
                previous = doc.layout.get(index - 1)
                current = doc.layout.get(index)
                if previous is None or current is None:
                    continue
                same_style = doc.paragraphs[index - 1].style_name == doc.paragraphs[index].style_name
                # Word uses the larger setting at a shared paragraph boundary.
                space_after = 0.0 if same_style and previous.contextual_spacing else previous.space_after_pt
                space_before = 0.0 if same_style and current.contextual_spacing else current.space_before_pt
                gap_pt += max(space_after, space_before)
                if index < right_index:
                    blank_lines_pt += current.blank_line_pt
            gap_mm = (gap_pt + blank_lines_pt) * 25.4 / 72
            if gap_mm > limit_mm:
                heading_index = right_index if right_heading else left_index
                location = _location(heading_index, doc.paragraphs[heading_index])
                severity = "ERROR" if gap_pt * 25.4 / 72 > limit_mm else "WARNING"
                actual = f"{gap_mm:.2f} мм" if severity == "ERROR" else f"Около {gap_mm:.2f} мм"
                violations.append(ViolationDTO(
                    self.rule_id, "Интервал между заголовком и соседним абзацем превышает норму.",
                    location, severity=severity, actual_value=actual,
                    expected_value=f"Не более {limit_mm:g} мм (рекомендуется 14 пт)",
                ))
        return violations


def _content_indices(doc: DocumentDTO) -> list[int]:
    return [index for index, p in enumerate(doc.paragraphs) if p.text.strip() or p.has_image]


def _location(index: int, paragraph: ParagraphDTO) -> LocationDTO:
    return LocationDTO(paragraph_index=index, snippet=paragraph.text.strip()[:60])


def _starts_new_page(doc: DocumentWithLayout, before: ParagraphLayout, after: ParagraphLayout) -> bool:
    return before.explicit_pages[1] != after.explicit_pages[0] or (
        doc.has_rendered_pagination and before.rendered_pages[1] != after.rendered_pages[0]
    )


def _are_adjacent_blocks(before: ParagraphLayout, after: ParagraphLayout, distance: int) -> bool:
    return (
        before.block_index is None or after.block_index is None
        or after.block_index - before.block_index == distance
    )


@register_rule("ORPHAN_LINES")
class OrphanLinesRule(BaseRule):
    """Detect detached headings and warn when settings allow widow or orphan lines."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        if not isinstance(doc, DocumentWithLayout):
            return []
        violations = []
        content = _content_indices(doc)
        for position, index in enumerate(content):
            paragraph = doc.paragraphs[index]
            layout = doc.layout.get(index)
            if layout is None or is_toc_entry(paragraph) or not paragraph.text.strip():
                continue
            location = _location(index, paragraph)
            if not layout.widow_control:
                violations.append(ViolationDTO(
                    self.rule_id, "Для абзаца отключён запрет висячих строк.", location,
                    expected_value="Включить «Запрет висячих строк»",
                ))
            if not _is_heading_paragraph(paragraph, layout) or position + 1 == len(content):
                continue
            next_index = content[position + 1]
            following = doc.layout.get(next_index)
            if following is None:
                continue
            if not _are_adjacent_blocks(layout, following, next_index - index):
                # A table or a content control may be the actual content after the heading.
                continue
            if _starts_new_page(doc, layout, following):
                violations.append(ViolationDTO(
                    self.rule_id, "Заголовок отделён от следующего абзаца разрывом страницы.",
                    location, severity="ERROR", expected_value="Заголовок и следующий абзац на одной странице",
                ))
            elif not doc.has_rendered_pagination and any(
                not doc.layout.get(i, layout).keep_with_next for i in range(index, next_index)
            ):
                violations.append(ViolationDTO(
                    self.rule_id, "Заголовок может оторваться от следующего абзаца при переносе.", location,
                    expected_value="Включить «Не отрывать от следующего» до начала текста",
                ))
        return violations
