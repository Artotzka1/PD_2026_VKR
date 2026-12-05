"""Criteria 1–5 using confirmed, configurable template anchors and reviewer input."""

import re

from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.inspection_utils import clean, key, evidence, issue, unavailable

NAME_WORD = r"(?:[А-ЯЁA-Z][а-яёa-z]+|[А-ЯЁA-Z]{2,})(?:[-’'][А-ЯЁA-Z]?[а-яёa-z]+)*"
PERSON = re.compile(rf"{NAME_WORD}(?:[ \t]+(?:{NAME_WORD}|[А-ЯЁA-Z]\.)){{1,3}}")

REGALIA = {
    "degree": [
        "кандидат технических наук",
        "доктор технических наук",
        "к.т.н.",
        "к. т. н.",
        "д.т.н.",
        "д. т. н.",
        "канд. техн. наук",
        "д-р техн. наук",
    ],
    "rank": ["доцент", "профессор"],
}

FIELD_LABELS = {
    "thesis_title": "Тема ВКР",
    "student_name": "ФИО студента",
    "supervisor_name": "ФИО руководителя",
    "supervisor_degree": "Учёная степень руководителя",
    "supervisor_rank": "Учёное звание руководителя",
}


def selected_blocks(proof, template):
    blocks = proof.blocks[: template.get("max_blocks", 100)]
    start = template.get("start_anchor")
    if start:
        starts = [i for i, block in enumerate(blocks) if key(start) in key(block.text)]
        if not starts:
            return []
        blocks = blocks[max(0, starts[0] - template.get("preceding_blocks", 0)) :]
    for index, block in enumerate(blocks):
        if (index or not start) and any(
            key(block.text).rstrip(":") == key(end)
            or (key(end).startswith("задание на") and key(end) in key(block.text))
            for end in template.get("end_anchors", [])
        ):
            return blocks[:index]
    return blocks


def extract_field(proof, template, name, params):
    locator = template.get("fields", {}).get(name)
    if not locator:
        return None, None, "В макете не настроено расположение поля."
    blocks = selected_blocks(proof, template)
    anchors = [i for i, block in enumerate(blocks) if key(locator["anchor"]) in key(block.text)]
    if len(anchors) != 1:
        return None, None, "Поле не найдено однозначно по подписи макета."
    index = anchors[0]
    anchor = blocks[index]
    count = locator.get("max_blocks", 3)
    direction = locator.get("direction", "same")
    if direction == "before":
        candidates = blocks[max(0, index - count) : index]
    else:
        first = index + (direction == "after")
        candidates = blocks[first : first + count]
        # Never continue into a different signature block.
        other_anchors = [
            key(value["anchor"])
            for value in template.get("fields", {}).values()
            if key(value["anchor"]) != key(locator["anchor"])
        ]
        other_anchors.extend(
            key(element["text"])
            for element in template.get("elements", [])
            if key(element["text"]) != key(locator["anchor"])
        )
        for offset, block in enumerate(candidates):
            if offset and any(label in key(block.text) for label in other_anchors):
                candidates = candidates[:offset]
                break
    text = clean(" ".join(block.text for block in candidates))
    if direction == "same":
        position = key(text).find(key(locator["anchor"]))
        text = text[position + len(clean(locator["anchor"])) :].strip(" :_ /\t")
    value_type = locator.get("value_type", "text")
    if value_type == "person":
        names = list(dict.fromkeys(PERSON.findall(text)))
        # Labels in an empty Word form are placeholders, not people.
        names = [name for name in names if "ФИО" not in name and not key(name).startswith("уч ")]
        if len(names) != 1:
            return (
                None,
                anchor.location,
                "Поле ФИО пустое." if not names else "Найдено несколько кандидатов ФИО.",
            )
        text = names[0]
    elif value_type in REGALIA:
        if value_type == "degree":
            full_degree = re.search(r"(?:кандидат|доктор)\s+[а-яё]+\s+наук", text, re.IGNORECASE)
            if full_degree:
                return full_degree.group(), anchor.location, None
            abbreviated = re.search(r"\b[кд]\.\s*[а-яё]+\.\s*н\.|\bPh\.?D\.?", text, re.IGNORECASE)
            if abbreviated:
                return abbreviated.group(), anchor.location, None
        aliases = params.get("aliases", {})
        matching_aliases = {
            alias: value
            for alias, value in aliases.items()
            if ("наук" in key(value)) == (value_type == "degree")
        }
        variants = [*REGALIA[value_type], *matching_aliases.keys(), *matching_aliases.values()]
        variants = sorted(set(variants), key=len, reverse=True)
        found = [
            variant
            for variant in variants
            if re.search(r"(?<!\w)" + re.escape(variant) + r"(?!\w)", text, re.IGNORECASE)
        ]
        if not found:
            return "", anchor.location, None
        text = found[0]
    text = text.strip(" _/\t")
    if not text or not re.search(r"[А-Яа-яЁёA-Za-z]", text):
        return None, anchor.location, "Поле пустое."
    return text, (candidates[0].location if candidates else anchor.location), None


def template_for(doc, kind):
    proof = evidence(doc)
    if proof is None:
        return None, None
    return proof, proof.templates.get(kind)


def compare(actual, expected, params):
    left, right = clean(actual), clean(expected)
    if params.get("ignore_case", False):
        left, right = left.casefold(), right.casefold()
    if params.get("equate_yo", False):
        left, right = left.replace("ё", "е").replace("Ё", "Е"), right.replace("ё", "е").replace("Ё", "Е")
    aliases = {key(alias): key(value) for alias, value in params.get("aliases", {}).items()}
    if key(left) in aliases or key(right) in aliases:
        return aliases.get(key(left), key(left)) == aliases.get(key(right), key(right))
    return left == right


class MetadataRule(BaseRule):
    fields = ()

    def check(self, doc, params):
        proof, template = template_for(doc, "title")
        if not template:
            return [unavailable(self.rule_id, "Не подтверждён макет титула для поиска полей.")]
        findings = []
        for field in self.fields:
            expected = proof.reference.get(field)
            actual, location, error = extract_field(proof, template, field, params)
            if actual is None:
                findings.append(
                    issue(
                        self.rule_id,
                        f"{FIELD_LABELS[field]}: {error}",
                        location,
                        status="violation" if error and "пустое" in error else "not_checked",
                    )
                )
                continue
            if field == "thesis_title":
                quotes = {"«": "»", '"': '"', "“": "”", "„": "“", "‘": "’", "'": "'"}
                unmatched_closing = actual[-1] in quotes.values() and not any(
                    opening in actual[:-1] for opening, closing in quotes.items() if closing == actual[-1]
                )
                has_outer_quotes = actual[0] in quotes or unmatched_closing
                if has_outer_quotes:
                    findings.append(
                        issue(
                            self.rule_id,
                            "Тема на титуле заключена во внешние кавычки.",
                            location,
                            actual=actual,
                            expected="Тема без внешних кавычек",
                        )
                    )
                    if actual[0] in quotes and actual.endswith(quotes[actual[0]]):
                        actual = actual[1:-1].strip()
                if any(character in actual for character in '«»"“”„‘’'):
                    policy = params.get("allow_internal_quotes")
                    if policy is None:
                        findings.append(
                            unavailable(
                                self.rule_id,
                                "Допустимость внутренних кавычек в теме требует решения кафедры.",
                            )
                        )
                    elif policy is False:
                        findings.append(
                            issue(
                                self.rule_id,
                                "Внутренние кавычки запрещены выбранным профилем.",
                                location,
                                actual=actual,
                            )
                        )
            if expected is None:
                findings.append(
                    unavailable(
                        self.rule_id, f"{FIELD_LABELS[field]}: проверяющий не передал ожидаемое значение."
                    )
                )
            elif not compare(actual, expected, params):
                findings.append(
                    issue(
                        self.rule_id,
                        f"{FIELD_LABELS[field]} расходится с данными, введёнными проверяющим.",
                        location,
                        actual=actual,
                        expected=expected or "Отсутствует",
                    )
                )
        return findings


@register_rule("TITLE_PAGE_THEME")
class TitleThemeRule(MetadataRule):
    fields = ("thesis_title",)


@register_rule("STUDENT_NAME")
class StudentNameRule(MetadataRule):
    fields = ("student_name",)


@register_rule("SUPERVISOR_DETAILS")
class SupervisorDetailsRule(MetadataRule):
    fields = ("supervisor_name", "supervisor_degree", "supervisor_rank")


class TemplateRule(BaseRule):
    kind = "title"

    def check(self, doc, params):
        proof, template = template_for(doc, self.kind)
        if template is None:
            return [unavailable(self.rule_id, "Макет не настроен или не подтверждён.")]
        blocks = selected_blocks(proof, template)
        if not blocks:
            return [issue(self.rule_id, "Обязательный лист по выбранному макету не найден.")]
        findings = []
        previous = -1
        for element in template["elements"]:
            target = key(element["text"])
            matches = [
                block
                for block in blocks
                if (
                    key(block.text) == target
                    if element.get("match", "exact") == "exact"
                    else target in key(block.text)
                )
            ]
            if not matches:
                findings.append(
                    issue(self.rule_id, "Отсутствует обязательный элемент макета.", expected=element["text"])
                )
                continue
            block = matches[0]
            if template.get("require_order", True) and block.order < previous:
                findings.append(
                    issue(
                        self.rule_id, "Нарушен порядок элементов макета.", block.location, actual=block.text
                    )
                )
            previous = block.order
            if element.get("kind") is not None and block.kind != element["kind"]:
                findings.append(
                    issue(
                        self.rule_id,
                        "Элемент должен находиться в структуре, заданной макетом.",
                        block.location,
                        actual=block.kind,
                        expected=element["kind"],
                    )
                )
            for prop in ("alignment", "font_name", "font_size_pt"):
                expected = element.get(prop)
                if expected is not None and getattr(block, prop) != expected:
                    findings.append(
                        issue(
                            self.rule_id,
                            f"Оформление {prop} отличается от макета.",
                            block.location,
                            actual=str(getattr(block, prop)),
                            expected=str(expected),
                        )
                    )
            if element.get("required_value"):
                fields = [
                    name
                    for name, locator in template.get("fields", {}).items()
                    if key(locator["anchor"]) == key(element["text"])
                ]
                if len(fields) != 1:
                    findings.append(
                        unavailable(
                            self.rule_id, "Для обязательного значения не настроено однозначное поле макета."
                        )
                    )
                    continue
                value, location, error = extract_field(proof, template, fields[0], params)
                if error or not value:
                    findings.append(
                        issue(
                            self.rule_id,
                            "Не заполнено обязательное поле макета.",
                            location,
                            expected=element["text"],
                            status="not_checked" if error and "однозначно" in error else "violation",
                        )
                    )
        for requirement in template.get("tables", []):
            matches = {
                block.table_key
                for block in blocks
                if block.table_key and key(requirement["anchor"]) in key(block.text)
            }
            if len(matches) != 1:
                findings.append(
                    issue(
                        self.rule_id,
                        "Обязательная таблица макета не найдена однозначно.",
                        expected=requirement["anchor"],
                    )
                )
                continue
            rows, columns = proof.tables[matches.pop()]
            if rows < requirement["min_rows"] or columns < requirement["min_columns"]:
                findings.append(
                    issue(
                        self.rule_id,
                        "Размер обязательной таблицы меньше заданного в макете.",
                        actual=f"{rows} × {columns}",
                        expected=f"Не менее {requirement['min_rows']} × {requirement['min_columns']}",
                    )
                )
        return findings


@register_rule("TITLE_TEMPLATE")
class TitleTemplateRule(TemplateRule):
    kind = "title"


@register_rule("ASSIGNMENT_TEMPLATE")
class AssignmentTemplateRule(TemplateRule):
    kind = "assignment"
