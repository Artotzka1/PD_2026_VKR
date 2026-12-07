from asyncio import run
from unittest.mock import AsyncMock, MagicMock

import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from app.services.profile_service import ProfileConfigError, ProfileService
from app.services.validation_pipeline import ValidationPipeline


def test_integrated_docx_checks(tmp_path):
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(14)
    toc = OxmlElement("w:sdt")
    properties = OxmlElement("w:sdtPr")
    gallery = OxmlElement("w:docPartGallery")
    gallery.set(qn("w:val"), "Table of Contents")
    properties.append(gallery)
    toc.append(properties)
    content = OxmlElement("w:sdtContent")
    toc.append(content)
    for text in ("Содержание", "Введение … 3", "Аннотация … 4", "1 Содержание базы данных … 5"):
        content.append(doc.add_paragraph(text)._p)
    doc.element.body.insert(0, toc)
    doc.add_heading("ВВЕДЕНИЕ", level=1)
    doc.add_heading("1 Содержание базы данных", level=1)
    doc.add_paragraph("Аннотация содержит описание результатов.")
    doc.add_paragraph("Основной текст").runs[0].font.name = "Arial"
    doc.add_table(1, 1).cell(0, 0).text = "Разработка бэкендом"
    first = doc.sections[0]
    first.left_margin, first.right_margin = Mm(30), Mm(15)
    first.top_margin = first.bottom_margin = Mm(20)
    doc.add_section().left_margin = Mm(55)
    path = tmp_path / "word-toc.docx"
    doc.save(path)

    preset = ProfileService.load_yaml_preset()
    config = {key: preset[key] for key in (
        "TOC_MATCHING", "HEADINGS_FORMAT", "REQUIRED_SECTIONS", "PAGE_MARGINS",
        "MAIN_TEXT_FONT", "FORBIDDEN_ANGLICISMS",
    )}
    valid, _, _, items, stats = ValidationPipeline().process_file(str(path), config)
    assert not valid
    assert stats["total_sections"] == 2
    by_rule = {key: [item for item in items if item["rule_id"] == key] for key in config}
    assert [item["actual_value"] for item in by_rule["TOC_MATCHING"]] == ["Аннотация"]
    assert any(item["location"]["item_title"] == "АННОТАЦИЯ" for item in by_rule["REQUIRED_SECTIONS"])
    assert by_rule["PAGE_MARGINS"][0]["location"]["item_title"].startswith("Секция 2")
    assert [item["actual_value"] for item in by_rule["MAIN_TEXT_FONT"]] == ["Arial"]
    assert [item["actual_value"] for item in by_rule["FORBIDDEN_ANGLICISMS"]] == ["бэкендом"]
    assert by_rule["FORBIDDEN_ANGLICISMS"][0]["location"]["item_title"] == "Таблица 1, строка 1, ячейка 1"

    config["FORBIDDEN_ANGLICISMS"] = {**config["FORBIDDEN_ANGLICISMS"], "allowed_terms": ["БЭКЕНДОМ"]}
    _, _, _, items, _ = ValidationPipeline().process_file(str(path), config)
    assert all(item["rule_id"] != "FORBIDDEN_ANGLICISMS" for item in items)


def test_missing_or_failed_rule_does_not_pass(tmp_path):
    path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_paragraph("Основной текст")
    doc.save(path)
    pipeline = ValidationPipeline()
    with pytest.raises(ProfileConfigError):
        pipeline.process_file(str(path), {})
    with pytest.raises(ProfileConfigError):
        pipeline.process_file(str(path), {"MAIN_TEXT_FONT": {"enabled": False}})
    valid, errors, _, items, _ = pipeline.process_file(
        str(path), {"MAIN_TEXT_FONT": {"expected_size_pt": "invalid"}},
    )
    assert (valid, errors) == (False, 1)
    assert items[0]["rule_id"] == "RULE_EXECUTION"
    assert items[0]["location"]["item_title"] == "MAIN_TEXT_FONT"


def test_unknown_database_profile_does_not_fall_back_to_department():
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session = AsyncMock()
    session.execute.return_value = result
    with pytest.raises(ProfileConfigError, match="999"):
        run(ProfileService.get_active_profile_config(session, 999))
