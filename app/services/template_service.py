"""Load confirmed templates and produce editable proposals from ordinary DOCX files."""

from pathlib import Path
import json
from io import BytesIO
from hashlib import sha256

from docx import Document
from app.api.schemas.profile import TemplateSpec
from app.rule_engine.rules.structure.inspection_utils import clean

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "resources" / "templates"
BUILTIN_TEMPLATES = {"itub_title_2025", "itub_assignment_2025"}


def resolve_template(params):
    raw = params.get("template")
    if raw is None:
        name = params.get("template_id")
        if name not in BUILTIN_TEMPLATES:
            raise ValueError("Не выбран известный макет.")
        raw = json.loads((TEMPLATE_DIR / f"{name}.json").read_text(encoding="utf-8"))
    template = TemplateSpec.model_validate(raw)
    if not template.confirmed:
        raise ValueError("Поля и обязательные элементы макета ещё не подтверждены.")
    return template.model_dump()


def propose_template(data, name):
    from app.services.inspection_service import collect_evidence
    from app.rule_engine.rules.structure.inspection_utils import key
    from app.rule_engine.rules.structure.front_matter import PERSON

    proof = collect_evidence(BytesIO(data))
    fields = {}
    ambiguous = []
    role_labels = {
        "student_name": ["Студент:", "Обучающийся:", "Выполнил:", "Автор работы:"],
        "supervisor_name": ["Руководитель ВКР:", "Руководитель:", "Научный руководитель:"],
    }
    variable_orders = set()
    role_value_orders = set()
    constant_labels = {}
    for field, labels in role_labels.items():
        candidates = [
            (block, label)
            for block in proof.blocks
            for label in labels
            if key(block.text).startswith(key(label))
        ]
        if len(candidates) != 1:
            ambiguous.append(field)
            continue
        block, label = candidates[0]
        suffix = clean(block.text)[len(label) :].strip()
        fields[field] = {
            "anchor": label,
            "direction": "same" if suffix else "after",
            "max_blocks": 3,
            "value_type": "person",
        }
        constant_labels[block.order] = label
        role_value_orders.update(range(block.order + 1, block.order + 4))
        if field == "supervisor_name":
            for name, value_type in (("supervisor_degree", "degree"), ("supervisor_rank", "rank")):
                fields[name] = {**fields[field], "value_type": value_type}
    works = [block for block in proof.blocks if key(block.text) == "выпускная квалификационная работа"]
    if len(works) == 1 and works[0].order:
        block = works[0]
        fields["thesis_title"] = {
            "anchor": clean(block.text),
            "direction": "before",
            "max_blocks": 1,
            "value_type": "text",
        }
        variable_orders.add(block.order - 1)
    else:
        ambiguous.append("thesis_title")
    elements = []
    for block in proof.blocks:
        if not block.text.strip():
            continue
        if block.order in variable_orders:
            continue
        text = constant_labels.get(block.order, clean(block.text))
        if block.order in role_value_orders and block.order not in constant_labels and PERSON.fullmatch(text):
            continue
        elements.append(
            {
                "text": text,
                "match": "contains" if block.order in constant_labels else "exact",
                "kind": "table" if block.kind == "table" else "paragraph",
                "alignment": block.alignment,
                "font_name": block.font_name,
                "font_size_pt": block.font_size_pt,
            }
        )
        if len(elements) >= 200:
            break
    proposal = {
        "name": name,
        "version": sha256(data).hexdigest()[:12],
        "confirmed": False,
        "elements": elements,
        "fields": fields,
    }
    source = Document(BytesIO(data))
    tables = [[[cell.text for cell in row.cells] for row in table.rows] for table in source.tables]
    return {
        "template": proposal,
        "tables": tables,
        "unresolved_fields": ambiguous,
        "instructions": "Подтвердите постоянные подписи, переменные поля и обязательное оформление. Удалите случайные значения из образца перед сохранением профиля.",
    }
