"""Unit tests for typography and headings validation rules."""

from pathlib import Path

import pytest
import yaml
from docx import Document
from docx.shared import Mm

from app.adapters.extractors.docx.document_parser import DocxExtractor
from app.domain.dto.document import DocumentDTO, ParagraphDTO, RunDTO
from app.domain.dto.violation import ViolationDTO
from app.rule_engine.engine import RuleEngine
from app.rule_engine.registry import RULE_REGISTRY
from app.rule_engine.rules.typography.fonts import MainTextFontRule
from app.rule_engine.rules.typography.headings import HeadingsFormatRule
from app.rule_engine.rules.typography.indents import ParagraphIndentRule
from app.rule_engine.rules.typography.margins import MarginsRule
from app.rule_engine.rules.typography.page_numbering import PageNumberingRule
from app.rule_engine.rules.typography.sections_new_page import SectionsNewPageRule
from app.rule_engine.rules.typography.subsections_spacing import SubsectionsSpacingRule


# ==========================================
# 1. Tests for MarginsRule (PAGE_MARGINS)
# ==========================================


def test_margins_rule_registered():
    """Verify that MarginsRule is registered in RULE_REGISTRY with PAGE_MARGINS."""
    assert "PAGE_MARGINS" in RULE_REGISTRY
    assert RULE_REGISTRY["PAGE_MARGINS"] is MarginsRule
    assert MarginsRule.rule_id == "PAGE_MARGINS"


def test_margins_rule_valid():
    """Test that correct margins (30/15/20/20 mm) produce zero violations."""
    doc = DocumentDTO(
        margin_left_mm=30.0,
        margin_right_mm=15.0,
        margin_top_mm=20.0,
        margin_bottom_mm=20.0,
    )
    rule = MarginsRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_margins_rule_within_tolerance():
    """Test that margins within default tolerance (±1.0 mm) produce zero violations."""
    doc = DocumentDTO(
        margin_left_mm=30.8,
        margin_right_mm=14.2,
        margin_top_mm=20.5,
        margin_bottom_mm=19.5,
    )
    rule = MarginsRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_margins_rule_invalid_margins():
    """Test that erroneous margins (20/20/20/20 mm) trigger ERROR violations for left and right."""
    doc = DocumentDTO(
        margin_left_mm=20.0,  # Expected 30.0 (diff 10.0 > 1.0)
        margin_right_mm=20.0,  # Expected 15.0 (diff 5.0 > 1.0)
        margin_top_mm=20.0,  # Expected 20.0 (diff 0.0 <= 1.0)
        margin_bottom_mm=20.0,  # Expected 20.0 (diff 0.0 <= 1.0)
    )
    rule = MarginsRule()
    violations = rule.check(doc, {})

    assert len(violations) == 2

    # Check left margin violation
    v_left = next(v for v in violations if "левое" in v.message)
    assert v_left.rule_id == "PAGE_MARGINS"
    assert v_left.severity == "ERROR"
    assert v_left.actual_value == "20.0 мм"
    assert v_left.expected_value == "30.0 мм"
    assert "30.0" in v_left.message

    # Check right margin violation
    v_right = next(v for v in violations if "правое" in v.message)
    assert v_right.rule_id == "PAGE_MARGINS"
    assert v_right.severity == "ERROR"
    assert v_right.actual_value == "20.0 мм"
    assert v_right.expected_value == "15.0 мм"
    assert "15.0" in v_right.message


def test_margins_rule_missing_margins():
    """Test that undefined (None) margins produce ERROR violations."""
    doc = DocumentDTO(
        margin_left_mm=None,
        margin_right_mm=15.0,
        margin_top_mm=20.0,
        margin_bottom_mm=20.0,
    )
    rule = MarginsRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "PAGE_MARGINS"
    assert v.severity == "ERROR"
    assert v.actual_value == "Не определено"
    assert "Не задан размер поля" in v.message


# ==========================================
# 2. Tests for MainTextFontRule (MAIN_TEXT_FONT)
# ==========================================


def test_main_text_font_rule_registered():
    """Verify that MainTextFontRule is registered in RULE_REGISTRY with MAIN_TEXT_FONT."""
    assert "MAIN_TEXT_FONT" in RULE_REGISTRY
    assert RULE_REGISTRY["MAIN_TEXT_FONT"] is MainTextFontRule
    assert MainTextFontRule.rule_id == "MAIN_TEXT_FONT"


def test_main_text_font_rule_valid():
    """Test that body paragraphs with expected 14 pt font pass without violations."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Обычный абзац текста со шрифтом 14 пт.",
                style_name="Normal",
                is_heading=False,
                runs=[
                    RunDTO(text="Обычный абзац ", font_size_pt=14.0),
                    RunDTO(text="текста со шрифтом 14 пт.", font_size_pt=14.0),
                ],
            )
        ]
    )
    rule = MainTextFontRule()
    violations = rule.check(doc, {"expected_size_pt": 14.0, "tolerance_pt": 0.5})
    assert len(violations) == 0


def test_main_text_font_rule_invalid_size_and_deduplication():
    """Test that runs with wrong font size produce violations and deduplicate per paragraph."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Первый абзац с несколькими словами 12 пт.",
                style_name="Normal",
                is_heading=False,
                runs=[
                    RunDTO(text="Первый ", font_size_pt=12.0),
                    RunDTO(text="абзац ", font_size_pt=12.0),
                    RunDTO(text="с несколькими ", font_size_pt=12.0),
                    RunDTO(text="словами 12 пт.", font_size_pt=12.0),
                ],
            )
        ]
    )
    rule = MainTextFontRule()
    violations = rule.check(doc, {"expected_size_pt": 14.0, "tolerance_pt": 0.5})

    # Exactly 1 violation should be produced for this paragraph, not 4
    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "MAIN_TEXT_FONT"
    assert v.severity == "ERROR"
    assert v.location.paragraph_index == 0
    assert "14.0 пт" in v.message
    assert "12.0 пт" in v.message
    assert v.actual_value == "12.0 пт"
    assert v.expected_value == "14.0 пт"


def test_main_text_font_rule_skips_headings_and_empty():
    """Test that headings and empty paragraphs are ignored by MainTextFontRule."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ГЛАВА 1. ВВЕДЕНИЕ",
                style_name="Heading 1",
                is_heading=True,
                runs=[RunDTO(text="ГЛАВА 1. ВВЕДЕНИЕ", font_size_pt=16.0)],
            ),
            ParagraphDTO(
                text="   \n\t ",
                style_name="Normal",
                is_heading=False,
                runs=[RunDTO(text="   ", font_size_pt=10.0)],
            ),
        ]
    )
    rule = MainTextFontRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


# ==========================================
# 3. Tests for HeadingsFormatRule (HEADINGS_FORMAT)
# ==========================================


def test_headings_format_rule_registered():
    """Verify that HeadingsFormatRule is registered in RULE_REGISTRY with HEADINGS_FORMAT."""
    assert "HEADINGS_FORMAT" in RULE_REGISTRY
    assert RULE_REGISTRY["HEADINGS_FORMAT"] is HeadingsFormatRule
    assert HeadingsFormatRule.rule_id == "HEADINGS_FORMAT"


def test_headings_format_level1_valid():
    """Test correct Level 1 heading: '1 АРХИТЕКТУРА СИСТЕМЫ' (no indent, uppercase, no dot)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                indent_mm=0.0,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level1_structural_section_valid():
    """Test correct structural Level 1 heading 'ВВЕДЕНИЕ' (no indent, uppercase, no dot)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ВВЕДЕНИЕ",
                style_name="Normal",
                is_heading=True,
                indent_mm=0.0,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level1_invalid_lowercase_and_dot():
    """Test erroneous Level 1 heading: '1 Архитектура системы.' (lowercase and trailing dot)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 Архитектура системы.",
                style_name="Heading 1",
                is_heading=True,
                indent_mm=0.0,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) >= 2
    # Verify uppercase violation exists
    v_caps = next(v for v in violations if "ПРОПИСНЫМИ" in v.message)
    assert v_caps.severity == "ERROR"
    assert v_caps.rule_id == "HEADINGS_FORMAT"
    assert v_caps.location.paragraph_index == 0

    # Verify dot violation exists
    v_dot = next(v for v in violations if "Точка" in v.message)
    assert v_dot.severity == "ERROR"
    assert v_dot.rule_id == "HEADINGS_FORMAT"
    assert v_dot.location.paragraph_index == 0


def test_headings_format_level1_invalid_indent():
    """Test erroneous Level 1 heading with an illegal first-line indent."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                indent_mm=12.5,  # Violates indent_mm < 1.0
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "без абзацного отступа" in v.message
    assert v.actual_value == "12.5 мм"
    assert v.expected_value == "0.0 мм"


def test_headings_format_level2_valid():
    """Test correct Level 2 heading: '1.1 Обзор аналогов' (indent 12.5 mm, capitalized lowercase, no dot)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level2_invalid_all_caps():
    """Test erroneous Level 2 heading written in ALL CAPS: '1.1 ОБЗОР АНАЛОГОВ'."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 ОБЗОР АНАЛОГОВ",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "строчными" in v.message


def test_headings_format_level2_invalid_indent():
    """Test erroneous Level 2 heading missing required 12.5 mm indent."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=0.0,  # Missing 12.5 mm indent
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "12.5 мм" in v.message


def test_headings_format_level2_invalid_dot():
    """Test erroneous Level 2 heading with trailing dot."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов.",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "Точка" in v.message


def test_headings_format_skips_non_headings():
    """Test that normal non-heading paragraphs are skipped by HeadingsFormatRule."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Обычный текст документа.",
                style_name="Normal",
                is_heading=False,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level1_center_alignment_valid():
    """Test correct Level 1 heading aligned to center (item 33)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                alignment="CENTER",
                indent_mm=0.0,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level1_invalid_alignment():
    """Test erroneous Level 1 heading aligned to the left instead of center (item 33)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ВВЕДЕНИЕ",
                style_name="Heading 1",
                is_heading=True,
                alignment="LEFT",
                indent_mm=0.0,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "по центру" in v.message
    assert v.location.paragraph_index == 0
    assert v.actual_value == "LEFT"
    assert v.expected_value == "CENTER"


def test_headings_format_level2_left_alignment_valid():
    """Test correct Level 2 heading aligned to the left (item 34)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                alignment="LEFT",
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_headings_format_level2_invalid_alignment():
    """Test erroneous Level 2 heading aligned to center instead of left (item 34)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                alignment="CENTER",
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "по левому краю" in v.message
    assert v.actual_value == "CENTER"
    assert v.expected_value == "LEFT"


def test_headings_format_level2_allowed_alignments_from_params():
    """Test that allowed Level 2 alignments are taken from params, not hardcoded."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                alignment="JUSTIFY",
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()

    assert len(rule.check(doc, {})) == 1
    assert len(rule.check(doc, {"l2_allowed_alignments": ["LEFT", "JUSTIFY"]})) == 0


@pytest.mark.parametrize(
    ("text", "expected_number"),
    [
        ("3.1. Маркетинговое исследование", "3.1"),
        ("1.2.3. Настройка маршрутизации", "1.2.3"),
    ],
)
def test_headings_format_level2_number_with_dot(text, expected_number):
    """Test erroneous Level 2 heading with a dot after its number (item 34)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text=text,
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "ERROR"
    assert "номера" in v.message
    assert v.actual_value == f"{expected_number}."
    assert v.expected_value == expected_number


def test_headings_format_level2_abbreviation():
    """Test Level 2 heading containing an abbreviation (item 32)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.2 Настройка протокола OSPF",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    v = violations[0]
    assert v.rule_id == "HEADINGS_FORMAT"
    assert v.severity == "WARNING"
    assert "аббревиатуры" in v.message
    assert v.actual_value == "OSPF"


def test_headings_format_abbreviation_severity_from_params():
    """Test that abbreviation violation severity is configurable via params."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="2.1 Проектирование СУБД",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {"abbreviations_severity": "ERROR"})

    assert len(violations) == 1
    assert violations[0].severity == "ERROR"


def test_headings_format_level2_all_caps_not_reported_as_abbreviations():
    """Test that an ALL CAPS Level 2 heading yields only the case violation, not per-word abbreviations."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 ОБЗОР АНАЛОГОВ",
                style_name="Heading 2",
                is_heading=True,
                indent_mm=12.5,
            )
        ]
    )
    rule = HeadingsFormatRule()
    violations = rule.check(doc, {})

    assert len(violations) == 1
    assert "строчными" in violations[0].message


def test_headings_format_params_in_department_preset():
    """Verify that HEADINGS_FORMAT thresholds live in department_vkr_2025.yaml."""
    preset_path = Path(__file__).resolve().parents[2] / "resources" / "rule_presets" / "department_vkr_2025.yaml"
    with open(preset_path, "r", encoding="utf-8") as f:
        rules = yaml.safe_load(f)["rules"]

    headings = rules["HEADINGS_FORMAT"]
    assert headings["enabled"] is True
    assert headings["l1_max_indent_mm"] == 1.0
    assert headings["l2_expected_indent_mm"] == 12.5
    assert headings["l2_indent_tolerance_mm"] == 1.5
    assert headings["l1_expected_alignment"] == "CENTER"
    assert headings["l2_allowed_alignments"] == ["LEFT"]
    assert headings["abbreviations_severity"] == "WARNING"


# ==========================================
# 4. Tests for ParagraphIndentRule (PARAGRAPH_INDENT) — Rule 25
# ==========================================


def test_paragraph_indent_rule_registered():
    """Verify that ParagraphIndentRule is registered in RULE_REGISTRY."""
    assert "PARAGRAPH_INDENT" in RULE_REGISTRY
    assert RULE_REGISTRY["PARAGRAPH_INDENT"] is ParagraphIndentRule


def test_paragraph_indent_rule_valid():
    """Test paragraph with correct 12.5 mm indent."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Обычный абзац текста с правильным отступом.",
                style_name="Normal",
                indent_mm=12.5,
            )
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {"expected_mm": 12.5, "tolerance_mm": 1.0})
    assert len(violations) == 0


def test_paragraph_indent_rule_invalid():
    """Test paragraph with incorrect indent."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Абзац с неправильным отступом.",
                style_name="Normal",
                indent_mm=0.0,
            )
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {"expected_mm": 12.5, "tolerance_mm": 1.0})
    assert len(violations) == 1
    assert violations[0].severity == "ERROR"
    assert "12.5 мм" in violations[0].message


def test_paragraph_indent_rule_skips_headings():
    """Test that headings are skipped."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ЗАГОЛОВОК РАЗДЕЛА",
                style_name="Heading 1",
                is_heading=True,
                indent_mm=0.0,
            )
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_paragraph_indent_rule_skips_captions():
    """Test that figure and table captions are skipped."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Рисунок 1 — Схема",
                style_name="Normal",
                indent_mm=0.0,
            ),
            ParagraphDTO(
                text="Таблица 1 — Данные",
                style_name="Normal",
                indent_mm=0.0,
            ),
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_paragraph_indent_rule_skips_listing_captions():
    """Test that listing captions are skipped."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Листинг 1 — Пример кода",
                style_name="Normal",
                indent_mm=0.0,
            ),
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_paragraph_indent_rule_skips_lists():
    """Test that list items are skipped."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="пункт списка",
                style_name="List Bullet",
                indent_mm=0.0,
                list_level=0,
            ),
        ]
    )
    rule = ParagraphIndentRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


# ==========================================
# 5. Tests for PageNumberingRule (PAGE_NUMBERING) — Rule 27
# ==========================================


def test_page_numbering_rule_registered():
    """Verify that PageNumberingRule is registered."""
    assert "PAGE_NUMBERING" in RULE_REGISTRY
    assert RULE_REGISTRY["PAGE_NUMBERING"] is PageNumberingRule


def test_page_numbering_rule_valid():
    """Test document with valid page count."""
    doc = DocumentDTO(total_pages=50)
    rule = PageNumberingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_page_numbering_rule_no_pages():
    """Test document without page count triggers WARNING."""
    doc = DocumentDTO(total_pages=None)
    rule = PageNumberingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1
    assert violations[0].severity == "WARNING"
    assert "Не удалось определить количество страниц" in violations[0].message


def test_page_numbering_rule_short_document():
    """Test short document triggers INFO."""
    doc = DocumentDTO(total_pages=5)
    rule = PageNumberingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1
    assert violations[0].severity == "INFO"
    assert "всего 5 страниц" in violations[0].message


# ==========================================
# 6. Tests for SectionsNewPageRule (SECTIONS_NEW_PAGE) — Rule 29
# ==========================================


def test_sections_new_page_rule_registered():
    """Verify that SectionsNewPageRule is registered."""
    assert "SECTIONS_NEW_PAGE" in RULE_REGISTRY
    assert RULE_REGISTRY["SECTIONS_NEW_PAGE"] is SectionsNewPageRule


def test_sections_new_page_valid():
    """Level 1 heading with page break before — no violations."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                page_break_before=True,
            )
        ]
    )
    rule = SectionsNewPageRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_sections_new_page_missing_break():
    """Level 1 heading without page break — ERROR."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                page_break_before=False,
            )
        ]
    )
    rule = SectionsNewPageRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1
    assert violations[0].severity == "ERROR"
    assert "новой страницы" in violations[0].message


def test_sections_new_page_structural_section():
    """Structural section 'ВВЕДЕНИЕ' without page break — ERROR."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ВВЕДЕНИЕ",
                style_name="Normal",
                is_heading=True,
                page_break_before=False,
            )
        ]
    )
    rule = SectionsNewPageRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1


def test_sections_new_page_skips_level2():
    """Level 2 heading without page break — no violation."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1.1 Обзор аналогов",
                style_name="Heading 2",
                is_heading=True,
                page_break_before=False,
            )
        ]
    )
    rule = SectionsNewPageRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_sections_new_page_chapter_keyword():
    """Test 'ГЛАВА 1' recognized as Level 1."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="ГЛАВА 1 ТЕОРЕТИЧЕСКАЯ ЧАСТЬ",
                style_name="Heading 1",
                is_heading=True,
                page_break_before=False,
            )
        ]
    )
    rule = SectionsNewPageRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1


# ==========================================
# 7. Tests for SubsectionsSpacingRule (SUBSECTIONS_SPACING) — Rule 30
# ==========================================


def test_subsections_spacing_rule_registered():
    """Verify that SubsectionsSpacingRule is registered."""
    assert "SUBSECTIONS_SPACING" in RULE_REGISTRY
    assert RULE_REGISTRY["SUBSECTIONS_SPACING"] is SubsectionsSpacingRule


def test_subsections_spacing_valid():
    """Heading with spacing after 10 mm — no violations (≤ 15 mm)."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                spacing_after_mm=10.0,
            )
        ]
    )
    rule = SubsectionsSpacingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_subsections_spacing_boundary():
    """Heading with spacing after exactly 15 mm — no violations."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                spacing_after_mm=15.0,
            )
        ]
    )
    rule = SubsectionsSpacingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


def test_subsections_spacing_exceeded():
    """Heading with spacing after 20 mm — ERROR."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА СИСТЕМЫ",
                style_name="Heading 1",
                is_heading=True,
                spacing_after_mm=20.0,
            )
        ]
    )
    rule = SubsectionsSpacingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 1
    assert violations[0].severity == "ERROR"
    assert "превышает" in violations[0].message
    assert "20.0 мм" in violations[0].actual_value


def test_subsections_spacing_custom_threshold():
    """Custom max_spacing_mm parameter."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="1 АРХИТЕКТУРА",
                style_name="Heading 1",
                is_heading=True,
                spacing_after_mm=12.0,
            )
        ]
    )
    rule = SubsectionsSpacingRule()
    violations = rule.check(doc, {"max_spacing_mm": 10.0})
    assert len(violations) == 1


def test_subsections_spacing_skips_normal_paragraphs():
    """Normal paragraph with large spacing — no violation."""
    doc = DocumentDTO(
        paragraphs=[
            ParagraphDTO(
                text="Обычный абзац.",
                style_name="Normal",
                is_heading=False,
                spacing_after_mm=25.0,
            )
        ]
    )
    rule = SubsectionsSpacingRule()
    violations = rule.check(doc, {})
    assert len(violations) == 0


# ==========================================
# 8. Extractor and RuleEngine Integration Tests
# ==========================================


def test_docx_extractor_section_margins_integration(tmp_path):
    """Test that DocxExtractor correctly extracts margins from doc.sections[0]."""
    docx_file = tmp_path / "custom_margins.docx"
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = Mm(30.0)
    sec.right_margin = Mm(15.0)
    sec.top_margin = Mm(20.0)
    sec.bottom_margin = Mm(20.0)
    doc.save(str(docx_file))

    extractor = DocxExtractor()
    result = extractor.extract(str(docx_file))

    assert result.margin_left_mm == pytest.approx(30.0, rel=1e-2)
    assert result.margin_right_mm == pytest.approx(15.0, rel=1e-2)
    assert result.margin_top_mm == pytest.approx(20.0, rel=1e-2)
    assert result.margin_bottom_mm == pytest.approx(20.0, rel=1e-2)


def test_rule_engine_runs_all_typography_rules():
    """Verify that RuleEngine can run PAGE_MARGINS, MAIN_TEXT_FONT, and HEADINGS_FORMAT together."""
    config = {
        "PAGE_MARGINS": {"enabled": True},
        "MAIN_TEXT_FONT": {"enabled": True},
        "HEADINGS_FORMAT": {"enabled": True},
    }
    engine = RuleEngine(config)

    doc = DocumentDTO(
        margin_left_mm=20.0,  # Invalid margin
        margin_right_mm=15.0,
        margin_top_mm=20.0,
        margin_bottom_mm=20.0,
        paragraphs=[
            ParagraphDTO(
                text="1 Архитектура системы.",  # Invalid heading
                style_name="Heading 1",
                is_heading=True,
                indent_mm=0.0,
            ),
            ParagraphDTO(
                text="Текст абзаца со шрифтом 10 пт.",  # Invalid font
                style_name="Normal",
                is_heading=False,
                runs=[RunDTO(text="Текст абзаца со шрифтом 10 пт.", font_size_pt=10.0)],
            ),
        ],
    )
    violations = engine.run(doc)

    rule_ids = {v.rule_id for v in violations}
    assert "PAGE_MARGINS" in rule_ids
    assert "HEADINGS_FORMAT" in rule_ids
    assert "MAIN_TEXT_FONT" in rule_ids