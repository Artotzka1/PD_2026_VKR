"""Exercise departmental rules through DOCX extraction and the validation pipeline."""

from unittest.mock import AsyncMock, MagicMock, patch
from zipfile import ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Mm, Pt
from fastapi.testclient import TestClient
from lxml import etree
import pytest

from app.api.dependencies import get_db
from app.main import app
from app.services.profile_service import ProfileService
from app.services.validation_pipeline import ValidationPipeline


@pytest.fixture
def check_document(tmp_path):
    def check(doc, *rule_ids, total_pages=None, originality_percent=None):
        path = tmp_path / "thesis.docx"
        doc.save(path)
        if total_pages is not None:
            with ZipFile(path) as archive:
                entries = {name: archive.read(name) for name in archive.namelist()}
            properties = etree.fromstring(entries["docProps/app.xml"])
            properties.find("{*}Pages").text = str(total_pages)
            entries["docProps/app.xml"] = etree.tostring(properties)
            with ZipFile(path, "w") as archive:
                for name, data in entries.items():
                    archive.writestr(name, data)
        preset = ProfileService.load_yaml_preset()
        rules = {rule_id: preset[rule_id] for rule_id in rule_ids}
        *_, violations, _ = ValidationPipeline().process_file(str(path), rules, originality_percent)
        return violations

    return check


def test_heading_spacing_and_styles(check_document):
    doc = Document()
    doc.styles["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.styles["Heading 1"].paragraph_format.space_after = Pt(30)
    doc.styles["Heading 2"].paragraph_format.first_line_indent = Mm(12.5)
    first = doc.add_heading("1 АРХИТЕКТУРА. ОБЩАЯ СХЕМА", level=1)
    second = doc.add_heading("1.1 Модель клиент-сервер", level=2)
    second.paragraph_format.space_before = Pt(40)
    doc.add_paragraph("Описание реализации.")
    assert check_document(doc, "HEADINGS_FORMAT", "HEADINGS_SPACING") == []

    first.runs[0].underline = True
    second.runs[0].bold = False
    second.add_run(" с пере-\nносом.")
    second.paragraph_format.space_before = Pt(43)
    violations = check_document(doc, "HEADINGS_FORMAT", "HEADINGS_SPACING")
    for part in ("Подчёркивание", "полужирным", "Перенос слов", "Точка", "Интервал"):
        assert any(part in violation["message"] for violation in violations)


@pytest.mark.parametrize("rule_id", ["AI_GENERATION_CHECK", "PARAGRAPH_INDENT"])
@pytest.mark.parametrize(
    ("work_title", "style"),
    [
        ("ОТЧЕТ ПО ЛАБОРАТОРНОЙ РАБОТЕ №4", "Normal"),
        ("ВЫПУСКНАЯ КВАЛИФИКАЦИОННАЯ РАБОТА", "Heading 1"),
    ],
)
def test_cover_is_skipped_but_body_is_checked(check_document, rule_id, work_title, style):
    doc = Document()
    for text, paragraph_style in (
        ("«МОСКОВСКИЙ ПОЛИТЕХНИЧЕСКИЙ УНИВЕРСИТЕТ»", "Normal"),
        (work_title, style),
        ("«Анализ данных по показателям»", "Normal"),
    ):
        doc.add_paragraph(text, style=paragraph_style).alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()
    doc.add_paragraph("«Это прямая цитата без ссылки»")
    issues = check_document(doc, rule_id)
    assert [v["location"]["paragraph_index"] for v in issues] == [4]


def test_lab_subheadings_are_not_body_paragraphs(check_document):
    doc = Document()
    section = doc.add_paragraph()
    section.add_run("КОНТРОЛЬНЫЕ ВОПРОСЫ").bold = True
    section.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph().add_run("\tЭтап 2 (продолжение): Расчёт").bold = True
    doc.add_paragraph("Этап 2: описание в обычном абзаце.")
    issues = check_document(doc, "PARAGRAPH_INDENT")
    assert [v["location"]["paragraph_index"] for v in issues] == [2]


def test_excel_formulas_keep_word_boundaries(check_document):
    doc = Document()
    doc.add_paragraph("=СУММ(E2:E51)/49 =КОРЕНЬ(F2) =ЦЕЛОЕ(1+3,322*LOG10(50))")
    doc.add_paragraph("=СУMМ(E2:E51)")  # Latin M inside the function name.
    issues = check_document(doc, "ANTI_PLAGIARISM_HOMOGLYPHS")
    assert [v["location"]["paragraph_index"] for v in issues] == [1]


@pytest.mark.parametrize("separator", ["\u200b", "\u0301"])
def test_invisible_characters_do_not_hide_mixed_scripts(check_document, separator):
    doc = Document()
    doc.add_paragraph(f"=С{separator}YММ(E2:E51)")
    doc.add_paragraph(f"=С{separator}УММ(E2:E51)")
    issues = check_document(doc, "ANTI_PLAGIARISM_HOMOGLYPHS")
    assert [v["location"]["paragraph_index"] for v in issues] == [0]


def test_blank_paragraphs_can_make_a_heading_gap_too_large(check_document):
    doc = Document()
    doc.styles["Normal"].font.size = Pt(14)
    doc.add_heading("ОБЗОР", level=1)
    for _ in range(4):
        doc.add_paragraph()
    doc.add_paragraph("Текст раздела.")
    violations = check_document(doc, "HEADINGS_SPACING")
    assert len(violations) == 1
    assert violations[0]["actual_value"].startswith("Около")


def test_heading_soft_hyphen_and_missing_subsection_number(check_document):
    doc = Document()
    doc.styles["Heading 2"].paragraph_format.first_line_indent = Mm(12.5)
    paragraph = doc.add_heading("Под", level=2)
    paragraph.runs[0]._r.append(OxmlElement("w:softHyphen"))
    paragraph.add_run("раздел")
    violations = check_document(doc, "HEADINGS_FORMAT")
    assert len(violations) == 2
    assert any("Перенос слов" in v["message"] for v in violations)
    assert any("отсутствует номер" in v["message"] for v in violations)


def test_orphan_lines_honour_styles_and_explicit_breaks(check_document):
    doc = Document()
    doc.add_heading("ОБЗОР", level=1)
    text = doc.add_paragraph("Текст раздела.")
    assert check_document(doc, "ORPHAN_LINES") == []

    text.paragraph_format.page_break_before = True
    text.paragraph_format.widow_control = False
    violations = check_document(doc, "ORPHAN_LINES")
    assert [(v["severity"], v["location"]["paragraph_index"]) for v in violations] == [
        ("ERROR", 0),
        ("WARNING", 1),
    ]


def test_technical_assignment_uses_12pt_only_in_its_appendix(check_document):
    doc = Document()
    doc.styles["Normal"].font.size = Pt(14)
    doc.add_paragraph("СОДЕРЖАНИЕ")
    doc.add_paragraph("Приложение А — Техническое задание\t76")
    doc.add_paragraph("ВВЕДЕНИЕ")
    doc.add_paragraph("Текст работы. См. приложение А и приложение Б.").runs[0].font.size = Pt(12)
    doc.add_paragraph("ПРИЛОЖЕНИЕ А")
    doc.add_paragraph("ТЕХНИЧЕСКОЕ ЗАДАНИЕ")
    doc.add_paragraph("Требования к продукту").runs[0].font.size = Pt(12)
    doc.add_paragraph("ПРИЛОЖЕНИЕ Б — Листинг")
    doc.add_paragraph("Описание листинга").runs[0].font.size = Pt(12)
    violations = check_document(doc, "APPENDICES_FORMAT", "MAIN_TEXT_FONT")
    assert [(v["rule_id"], v["location"]["paragraph_index"]) for v in violations] == [
        ("MAIN_TEXT_FONT", 3),
        ("MAIN_TEXT_FONT", 8),
    ]

    doc.add_paragraph("Данные ТЗ").runs[0].font.size = Pt(14)
    doc.paragraphs[2].text = "ТЕХНИЧЕСКОЕ ЗАДАНИЕ"
    violations = check_document(doc, "APPENDICES_FORMAT")
    assert any(v["location"]["paragraph_index"] == 2 and "разместить" in v["message"] for v in violations)


@pytest.mark.parametrize(("pages", "within_range"), [(69, False), (70, True), (80, True), (81, False)])
def test_volume_excludes_front_matter_and_appendices(check_document, pages, within_range):
    doc = Document()
    doc.sections[0].page_width = Mm(210)
    doc.sections[0].page_height = Mm(297)
    texts = ["Титульный лист", "Задание", "АННОТАЦИЯ", "СОДЕРЖАНИЕ", "ВВЕДЕНИЕ"]
    texts += ["Текст основной части."] * (pages - 2)
    texts += ["ПРИЛОЖЕНИЕ А — Материалы", "Текст приложения."]
    for index, text in enumerate(texts):
        paragraph = doc.add_paragraph(text)
        if index:
            paragraph.paragraph_format.page_break_before = True
    violations = check_document(doc, "DOCUMENT_VOLUME", total_pages=len(texts))
    if within_range:
        assert violations == []
    else:
        assert violations[0]["severity"] == "ERROR"
        assert violations[0]["actual_value"] == f"{pages} стр."


def test_volume_uses_rendered_breaks_and_warns_for_inconsistent_page_count(check_document):
    doc = Document()
    doc.sections[0].page_width = Mm(210)
    doc.sections[0].page_height = Mm(297)
    doc.add_paragraph("Титульный лист")
    for text in ("ВВЕДЕНИЕ", "Основной текст", "ПРИЛОЖЕНИЕ А — Материалы"):
        para = doc.add_paragraph()
        run = para.add_run()
        run._r.append(OxmlElement("w:lastRenderedPageBreak"))
        run.add_text(text)
    violations = check_document(doc, "DOCUMENT_VOLUME", total_pages=4)
    assert [(v["severity"], v["actual_value"]) for v in violations] == [("ERROR", "2 стр.")]
    violations = check_document(doc, "DOCUMENT_VOLUME", total_pages=70)
    assert [v["severity"] for v in violations] == ["WARNING"]


def test_volume_warns_on_unknown_pagination_and_flags_non_a4(check_document):
    doc = Document()
    doc.sections[0].page_width = Mm(216)
    doc.sections[0].page_height = Mm(279)
    doc.add_paragraph("ВВЕДЕНИЕ")
    doc.add_paragraph("Текст ВКР.")
    violations = check_document(doc, "DOCUMENT_VOLUME")
    assert [v["severity"] for v in violations] == ["WARNING", "ERROR"]
    assert "формат страницы" in violations[1]["message"]


@pytest.mark.parametrize(("score", "expected"), [(79.9, ["ERROR"]), (80, []), (100, []), (None, ["WARNING"])])
def test_originality_from_certificate(check_document, score, expected):
    violations = check_document(Document(), "ORIGINALITY_PERCENT", originality_percent=score)
    assert [v["severity"] for v in violations] == expected


def test_missing_references_are_reported_without_guessing_provenance(check_document):
    doc = Document()
    doc.add_paragraph("СОДЕРЖАНИЕ")
    doc.add_paragraph("СПИСОК ИСТОЧНИКОВ\t80")
    doc.add_heading("ВВЕДЕНИЕ", level=1)
    doc.add_paragraph("Исследование возможностей ChatGPT.")
    doc.add_paragraph("Этот фрагмент сгенерирован с помощью ChatGPT.")
    doc.add_paragraph("Этот фрагмент сгенерирован с помощью ChatGPT [2].")
    doc.add_paragraph("Автор пишет: «Это прямая цитата».")
    doc.add_paragraph("Автор пишет: «Это цитата со ссылкой» [1, с. 23].")
    doc.add_paragraph("Используется термин «тестовый стенд».")
    doc.add_paragraph("СПИСОК ИСТОЧНИКОВ")
    doc.add_paragraph("1. Публикация «Пример оформления записи».")
    violations = check_document(doc, "AI_GENERATION_CHECK")
    assert [(v["severity"], v["location"]["paragraph_index"]) for v in violations] == [
        ("WARNING", 4),
        ("WARNING", 6),
    ]


@pytest.mark.parametrize(
    "mention",
    [
        "Приложение А содержит чертежи.",
        "Литература по этой теме подробно описывает метод.",
    ],
)
def test_body_mentions_do_not_end_citation_checks(check_document, mention):
    doc = Document()
    doc.add_heading("ВВЕДЕНИЕ", level=1)
    doc.add_paragraph(mention)
    doc.add_paragraph("Автор пишет: «Это прямая цитата».")
    doc.add_paragraph("ПРИЛОЖЕНИЕ А — Чертежи")
    doc.add_paragraph("Автор пишет: «Текст внутри приложения».")
    violations = check_document(doc, "AI_GENERATION_CHECK")
    assert [v["location"]["paragraph_index"] for v in violations] == [2]


def test_certificate_score_belongs_to_the_upload(tmp_path):
    path = tmp_path / "thesis.docx"
    Document().save(path)
    profile = {"ORIGINALITY_PERCENT": {"enabled": True, "reported_percent": 99}}
    pipeline = ValidationPipeline()
    assert pipeline.process_file(str(path), profile, 79)[1:3] == (1, 0)
    assert pipeline.process_file(str(path), profile)[1:3] == (0, 1)
    assert profile["ORIGINALITY_PERCENT"]["reported_percent"] == 99


def test_upload_forwards_originality_and_rejects_out_of_range(tmp_path, monkeypatch):
    from io import BytesIO

    document_stream = BytesIO()
    Document().save(document_stream)
    document_bytes = document_stream.getvalue()
    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    async def override_db():
        yield mock_db

    from app.api.routes.v1 import jobs

    monkeypatch.setitem(app.dependency_overrides, get_db, override_db)
    monkeypatch.setattr(jobs.settings, "TEMP_STORAGE_PATH", str(tmp_path))
    client = TestClient(app)
    with patch.object(jobs.validate_vkr, "delay") as enqueue:
        response = client.post(
            "/api/v1/jobs/",
            data={"originality_percent": "83.5"},
            files={"file": ("work.docx", document_bytes)},
        )
        assert response.status_code == 201
        assert enqueue.call_args.args[0] == response.json()["job_id"]
        assert enqueue.call_args.args[2:4] == (None, 83.5)
        assert enqueue.call_args.args[4]["ORIGINALITY_PERCENT"]["min_percent"] == 80
        enqueue.reset_mock()
        response = client.post(
            "/api/v1/jobs/",
            data={"originality_percent": "110"},
            files={"file": ("work.docx", document_bytes)},
        )
        assert response.status_code == 422
        enqueue.assert_not_called()

        response = client.post(
            "/api/v1/jobs/",
            data={"preset": "gost_7_32_2017"},
            files={"file": ("work.docx", document_bytes)},
        )
        assert response.status_code == 201
        assert enqueue.call_args.args[4]["MAIN_TEXT_FONT"]["minimum_size_pt"] == 12.0
        assert enqueue.call_args.args[5] == "gost_7_32_2017"

        enqueue.reset_mock()
        response = client.post(
            "/api/v1/jobs/",
            data={"profile_id": "1", "preset": "gost_7_32_2017"},
            files={"file": ("work.docx", document_bytes)},
        )
        assert response.status_code == 422
        enqueue.assert_not_called()
