"""Criterion-based regression cases through real DOCX extraction and API entry points."""

from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from fastapi.testclient import TestClient
import pytest

from app.api.dependencies import get_db
from app.domain.dto.document import DocumentDTO, ParagraphDTO
from app.domain.dto.inspection import InspectionEvidence, PdfLine, PdfPage
from app.main import app
from app.services.profile_service import ProfileService, ProfileConfigError
from app.services.validation_pipeline import ValidationPipeline
from app.rule_engine.rules.structure.rendered_checks import AnnotationPageRule, TocPagesRule
from app.rule_engine.registry import RULE_REGISTRY
from app.api.routes.v1 import jobs


REFERENCE = {
    "thesis_title": "Разработка сервиса проверки документов",
    "student_name": "Иванов Иван Иванович",
    "supervisor_name": "Петров Пётр Сергеевич",
    "supervisor_degree": "кандидат технических наук",
    "supervisor_rank": "доцент",
}


def title_document():
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(14)
    for text in (
        "Министерство науки и высшего образования Российской Федерации",
        "Федеральное государственное автономное образовательное учреждение высшего образования",
        "МОСКОВСКИЙ ПОЛИТЕХНИЧЕСКИЙ УНИВЕРСИТЕТ",
        "(МОСКОВСКИЙ ПОЛИТЕХ)",
        "ДОПУЩЕНА К ЗАЩИТЕ",
        "Заведующий кафедрой",
        "Руководитель образовательной программы",
        REFERENCE["thesis_title"],
        "Выпускная квалификационная работа",
        "по направлению 09.03.03 Прикладная информатика",
        "Образовательная программа (профиль)",
        "Студент: Иванов Иван Иванович, группа 231-321",
        "Руководитель ВКР: Петров Пётр Сергеевич, к.т.н., доцент",
        "Москва, 2025",
        "МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ",
        "РОССИЙСКОЙ ФЕДЕРАЦИИ",
        "Федеральное государственное автономное образовательное учреждение высшего образования",
        "«МОСКОВСКИЙ ПОЛИТЕХНИЧЕСКИЙ УНИВЕРСИТЕТ»",
        "ЗАДАНИЕ НА ВЫПУСКНУЮ КВАЛИФИКАЦИОННУЮ РАБОТУ",
        "по направлению 09.03.03",
        "Образовательная программа (профиль)",
    ):
        paragraph = doc.add_paragraph(text)
        paragraph.alignment = (
            WD_ALIGN_PARAGRAPH.LEFT
            if text in {"ДОПУЩЕНА К ЗАЩИТЕ", "Заведующий кафедрой"}
            else WD_ALIGN_PARAGRAPH.CENTER
        )
    table = doc.add_table(rows=5, cols=2)
    for row, text in zip(
        table.rows,
        (
            "ТЕМА ВКР",
            "ПРАКТИЧЕСКИЙ РЕЗУЛЬТАТ",
            "Назначение",
            "Основные функции",
            "Используемые технологии и платформы",
        ),
    ):
        row.cells[0].text = text
        row.cells[1].text = "Заполненное значение"
    doc.add_paragraph("ПЛАН РАБОТЫ НАД ВКР")
    plan = doc.add_table(rows=3, cols=19)
    plan.cell(0, 0).text = "ЗАДАЧИ"
    plan.cell(0, 1).text = "НЕДЕЛИ"
    doc.add_paragraph("РУКОВОДИТЕЛЬ ВКР:").runs[0].font.size = Pt(12)
    doc.add_paragraph("СТУДЕНТ:").runs[0].font.size = Pt(12)
    doc.add_paragraph("АННОТАЦИЯ")
    doc.add_paragraph("Текст аннотации.")
    return doc


def process(tmp_path, doc, *names, reference=REFERENCE):
    path = tmp_path / "work.docx"
    doc.save(path)
    preset = ProfileService.load_yaml_preset()
    pipeline = ValidationPipeline()
    output = pipeline.process_file(
        str(path), {name: preset[name] for name in names}, reference_data=reference
    )
    return output, pipeline


def test_criteria_1_to_5_accept_completed_department_forms(tmp_path):
    output, pipeline = process(
        tmp_path,
        title_document(),
        "TITLE_PAGE_THEME",
        "STUDENT_NAME",
        "SUPERVISOR_DETAILS",
        "TITLE_TEMPLATE",
        "ASSIGNMENT_TEMPLATE",
    )
    assert output[:3] == (True, 0, 0), output[3]
    assert [item["status"] for item in pipeline.check_results[:5]] == ["passed"] * 5


def test_quotes_are_independent_from_topic_mismatch(tmp_path):
    doc = title_document()
    next(
        p for p in doc.paragraphs if p.text == REFERENCE["thesis_title"]
    ).text = "«Разработка другой системы»"
    output, _ = process(tmp_path, doc, "TITLE_PAGE_THEME")
    assert output[1] == 2
    assert any("кавычки" in item["message"] for item in output[3])
    assert any(item["expected_value"] == REFERENCE["thesis_title"] for item in output[3])


def test_reviewer_reference_is_per_upload_and_missing_is_not_success(tmp_path):
    doc = title_document()
    output, pipeline = process(tmp_path, doc, "STUDENT_NAME", reference={})
    assert not output[0] and not pipeline.is_complete
    assert pipeline.check_results[1]["status"] == "not_checked"
    output, _ = process(tmp_path, doc, "STUDENT_NAME", reference={"student_name": "Другой Студент Иванович"})
    assert output[1] == 1
    output, _ = process(tmp_path, doc, "STUDENT_NAME")
    assert output[0]


def test_supervisor_degree_and_rank_are_separate_values(tmp_path):
    reference = {**REFERENCE, "supervisor_degree": "доктор технических наук", "supervisor_rank": ""}
    output, _ = process(tmp_path, title_document(), "SUPERVISOR_DETAILS", reference=reference)
    assert output[1] == 2, output[3]
    assert {item["actual_value"] for item in output[3]} == {"к.т.н.", "доцент"}


def test_body_name_does_not_replace_empty_student_field(tmp_path):
    doc = title_document()
    next(
        p for p in doc.paragraphs if p.text.startswith("Студент:")
    ).text = "Студент: ______________ / __________________ /"
    doc.add_paragraph(REFERENCE["student_name"])
    output, _ = process(tmp_path, doc, "STUDENT_NAME")
    assert output[1] == 1


def test_assignment_missing_required_table_label(tmp_path):
    doc = title_document()
    doc.tables[0].cell(3, 0).text = "Другое поле"
    output, _ = process(tmp_path, doc, "ASSIGNMENT_TEMPLATE")
    assert any(item["expected_value"] == "Основные функции" for item in output[3])


def rendered_doc(texts, pages):
    return DocumentDTO(
        paragraphs=[ParagraphDTO(text, "Normal") for text in texts],
        inspection=InspectionEvidence(pages=pages),
    )


def test_annotation_detects_two_pages_and_shared_page():
    doc = rendered_doc(
        ["АННОТАЦИЯ", "Описание работы", "СОДЕРЖАНИЕ"],
        [
            PdfPage(1, 800, [PdfLine("АННОТАЦИЯ", 1, 50, 65)]),
            PdfPage(2, 800, [PdfLine("Описание работы", 2, 50, 65), PdfLine("СОДЕРЖАНИЕ", 2, 100, 115)]),
        ],
    )
    assert "число страниц" in AnnotationPageRule().check(doc, {})[0].message
    doc.inspection.pages = [
        PdfPage(
            1,
            800,
            [
                PdfLine(text, 1, index * 30 + 50, index * 30 + 65)
                for index, text in enumerate(("АННОТАЦИЯ", "Описание работы", "СОДЕРЖАНИЕ"))
            ],
        )
    ]
    assert "другого раздела" in AnnotationPageRule().check(doc, {})[0].message
    doc.inspection.pages = [
        PdfPage(1, 800, [PdfLine("АННОТАЦИЯ", 1, 50, 65), PdfLine("Описание работы", 1, 90, 105)]),
        PdfPage(2, 800, [PdfLine("СОДЕРЖАНИЕ", 2, 50, 65)]),
    ]
    assert AnnotationPageRule().check(doc, {}) == []


def test_toc_page_compares_printed_page_not_pdf_leaf():
    doc = rendered_doc(
        ["СОДЕРЖАНИЕ", "Введение … 5", "1 РАЗДЕЛ … 6", "ВВЕДЕНИЕ", "1 РАЗДЕЛ"],
        [
            PdfPage(2, 800, [PdfLine("ВВЕДЕНИЕ", 2, 50, 65)], 5),
            PdfPage(3, 800, [PdfLine("1 РАЗДЕЛ", 3, 50, 65)], 7),
        ],
    )
    issues = TocPagesRule().check(doc, {})
    assert len(issues) == 1
    assert (issues[0].actual_value, issues[0].expected_value, issues[0].location.page_number) == ("6", "7", 3)


def test_partial_pdf_failure_and_disabled_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.services.department_checks.GotenbergClient.convert", MagicMock(side_effect=TimeoutError)
    )
    doc = Document()
    for text in ("СОДЕРЖАНИЕ", "Введение … 3", "ВВЕДЕНИЕ"):
        doc.add_paragraph(text)
    output, pipeline = process(tmp_path, doc, "TOC_PAGES")
    assert not output[0] and not pipeline.is_complete
    assert pipeline.check_results[9]["status"] == "not_checked"
    assert pipeline.check_results[0]["status"] == "disabled"


def test_toc_content_matches_whole_titles():
    doc = rendered_doc(
        ["СОДЕРЖАНИЕ", "Введение … 3", "Аннотация … 4", "1 Содержание базы данных … 5", "ВВЕДЕНИЕ"], []
    )
    issues = RULE_REGISTRY["TOC_CONTENT"]().check(doc, {})
    assert len(issues) == 1 and issues[0].actual_value == "Аннотация"


def test_custom_template_upload_confirmation_and_reference_forwarding(tmp_path, monkeypatch):
    doc = Document()
    doc.add_paragraph("Автор работы:")
    doc.add_paragraph("Сидоров Иван Петрович")
    stream = BytesIO()
    doc.save(stream)
    client = TestClient(app)
    response = client.post(
        "/api/v1/profiles/templates/analyze", files={"file": ("sample.docx", stream.getvalue())}
    )
    assert response.status_code == 200
    spec = response.json()["template"]
    assert not spec["confirmed"]
    assert spec["fields"]["student_name"]["anchor"] == "Автор работы:"
    assert all("Сидоров" not in item["text"] for item in spec["elements"])
    spec["elements"] = [{"text": "Автор работы:", "match": "exact"}]
    spec["fields"] = {
        "student_name": {
            "anchor": "Автор работы:",
            "direction": "after",
            "max_blocks": 1,
            "value_type": "person",
        }
    }
    with pytest.raises(ProfileConfigError):
        ProfileService.validate_rules({"TITLE_TEMPLATE": {"template": spec}})
    spec["confirmed"] = True
    rules = {"STUDENT_NAME": {"enabled": True}, "TITLE_TEMPLATE": {"template": spec}}
    ProfileService.validate_rules(rules)
    path = tmp_path / "sample.docx"
    doc.save(path)
    assert ValidationPipeline().process_file(
        str(path), rules, reference_data={"student_name": "Сидоров Иван Петрович"}
    )[0]

    db = AsyncMock()
    db.add = MagicMock()

    async def override():
        yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, override)
    monkeypatch.setattr(jobs.settings, "TEMP_STORAGE_PATH", str(tmp_path))
    with patch.object(jobs.validate_vkr, "delay") as enqueue:
        response = client.post(
            "/api/v1/jobs/",
            files={"file": ("work.docx", stream.getvalue())},
            data={"student_name": "Сидоров Иван Петрович", "supervisor_degree_absent": "true"},
        )
        assert response.status_code == 201
        assert enqueue.call_args.args[6]["student_name"] == "Сидоров Иван Петрович"
        assert enqueue.call_args.args[6]["supervisor_degree"] == ""
        enqueue.reset_mock()
        response = client.post("/api/v1/jobs/", files={"file": ("bad.docx", b"corrupted")})
        assert response.status_code == 422
        enqueue.assert_not_called()


def test_template_checks_format_and_calendar_table_structure(tmp_path):
    doc = title_document()
    doc.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    output, _ = process(tmp_path, doc, "TITLE_TEMPLATE")
    assert any(item["actual_value"] == "RIGHT" for item in output[3])
    doc = title_document()
    table = doc.tables[1]
    table._tbl.remove(table.rows[-1]._tr)
    output, _ = process(tmp_path, doc, "ASSIGNMENT_TEMPLATE")
    assert any("Размер обязательной таблицы" in item["message"] for item in output[3])


def test_language_offsets_remain_correct_after_batching_and_emoji():
    import json
    from types import SimpleNamespace
    from urllib.parse import parse_qs
    from app.adapters.extractors.language import check_language
    from app.domain.dto.inspection import TextBlock
    from app.domain.dto.violation import LocationDTO

    blocks = [
        TextBlock("Первый абзац.", LocationDTO(paragraph_index=2), 0),
        TextBlock("😀 Здесь ошибкка.", LocationDTO(paragraph_index=7), 1),
    ]

    def respond(request, timeout):
        text = parse_qs(request.data.decode())["text"][0]
        start = text.index("ошибкка")
        offset = len(text[:start].encode("utf-16-le")) // 2
        payload = {
            "matches": [
                {
                    "offset": offset,
                    "length": 7,
                    "message": "Опечатка",
                    "replacements": [{"value": "ошибка"}],
                    "rule": {"id": "SPELL", "category": {"id": "TYPOS"}},
                }
            ]
        }
        return BytesIO(json.dumps(payload).encode())

    with patch("app.adapters.extractors.language.build_opener", return_value=SimpleNamespace(open=respond)):
        result = check_language(blocks, "http://local-analyzer", {})
    assert len(result) == 1
    assert result[0]["actual"] == "ошибкка"
    assert result[0]["location"].paragraph_index == 7
    assert result[0]["offset"] == 8


def test_internal_topic_quotes_need_explicit_department_policy(tmp_path):
    doc = title_document()
    title = "Разработка модуля для системы «Политех»"
    next(p for p in doc.paragraphs if p.text == REFERENCE["thesis_title"]).text = title
    output, pipeline = process(tmp_path, doc, "TITLE_PAGE_THEME", reference={"thesis_title": title})
    assert output[1] == 0
    assert not output[0] and not pipeline.is_complete
    assert output[3][0]["check_status"] == "not_checked"


def test_template_configuration_rejects_unknown_parameters():
    with pytest.raises(ProfileConfigError):
        ProfileService.validate_rules({"ANNOTATION_PAGE": {"required_pages": 0}})
    with pytest.raises(ProfileConfigError):
        ProfileService.validate_rules({"TOC_CONTENT": {"headings": "СОДЕРЖАНИЕ"}})


def test_anglicism_inside_textbox_in_nested_table_is_checked(tmp_path):
    from docx.oxml import OxmlElement

    doc = Document()
    nested = doc.add_table(rows=1, cols=1).cell(0, 0).add_table(rows=1, cols=1)
    pict = OxmlElement("w:pict")
    textbox = OxmlElement("w:txbxContent")
    paragraph, run, text = (OxmlElement(tag) for tag in ("w:p", "w:r", "w:t"))
    text.text = "Разработка бэкенда"
    run.append(text)
    paragraph.append(run)
    textbox.append(paragraph)
    pict.append(textbox)
    nested.cell(0, 0).paragraphs[0]._p.append(pict)
    output, _ = process(tmp_path, doc, "FORBIDDEN_ANGLICISMS")
    assert output[1] == 1, output[3]
    assert output[3][0]["actual_value"] == "бэкенда"
    assert "вложенная таблица" in output[3][0]["location"]["item_title"]
