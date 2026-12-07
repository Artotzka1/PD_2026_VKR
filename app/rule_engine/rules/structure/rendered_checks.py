"""Department criteria 8–10 using original TOC values and rendered pages."""

from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.inspection_utils import evidence, key, issue, unavailable, page_matches
from app.rule_engine.rules.structure.toc_entries import parse_toc
from app.domain.dto.violation import LocationDTO


def locate_text(proof, text):
    lines = [line for page in proof.pages for line in page.lines]
    target = key(text)
    for start, line in enumerate(lines):
        parts = []
        for end in range(start, min(len(lines), start + 100)):
            parts.append(lines[end].text)
            value = key(" ".join(parts))
            if value == target:
                yield line, lines[end]
                break
            if len(value) > len(target) + 5:
                break


@register_rule("ANNOTATION_PAGE")
class AnnotationPageRule(BaseRule):
    def check(self, doc, params):
        names = {key(name) for name in params.get("headings", ["АННОТАЦИЯ"])}
        found = [i for i, p in enumerate(doc.paragraphs) if key(p.text).rstrip(":.") in names]
        if not found:
            return [issue(self.rule_id, "Раздел АННОТАЦИЯ не найден.")]
        if len(found) != 1:
            return [unavailable(self.rule_id, "Обнаружено несколько заголовков аннотации.")]
        start = found[0]
        end_names = {
            key(name) for name in params.get("following_headings", ["СОДЕРЖАНИЕ", "ОГЛАВЛЕНИЕ", "ВВЕДЕНИЕ"])
        }
        end = next(
            (
                i
                for i in range(start + 1, len(doc.paragraphs))
                if key(doc.paragraphs[i].text).rstrip(":") in end_names
            ),
            len(doc.paragraphs),
        )
        paragraphs = [(i, p) for i, p in enumerate(doc.paragraphs[start:end], start) if p.text.strip()]
        proof = evidence(doc)
        section_blocks = []
        outside_blocks = []
        if proof and proof.blocks:
            start_block = next(
                (block.order for block in proof.blocks if block.location.paragraph_index == start), None
            )
            end_block = next(
                (block.order for block in proof.blocks if block.location.paragraph_index == end),
                len(proof.blocks),
            )
            if start_block is not None:
                section_blocks = proof.blocks[start_block:end_block]
                outside_blocks = proof.blocks[:start_block] + proof.blocks[end_block:]
        section_texts = [block.text for block in section_blocks] or [p.text for _, p in paragraphs]
        if len(section_texts) < 2:
            return [
                issue(
                    self.rule_id, "Под заголовком аннотации нет текста.", LocationDTO(paragraph_index=start)
                )
            ]
        if not proof or not proof.pages:
            return [
                unavailable(
                    self.rule_id,
                    "Размещение аннотации не проверено: "
                    + (proof.rendering_error if proof and proof.rendering_error else "PDF недоступен."),
                )
            ]
        spans = []
        if any(paragraph.has_image for paragraph in doc.paragraphs[start:end]) or any(
            block.has_image for block in section_blocks
        ):
            return [
                unavailable(
                    self.rule_id, "Размещение графических объектов аннотации требует ручной проверки."
                )
            ]
        for text in section_texts:
            matches = list(locate_text(proof, text))
            if len(matches) != 1:
                return [unavailable(self.rule_id, "Текст аннотации не сопоставлен с PDF однозначно.")]
            spans.append(matches[0])
        first, last = spans[0][0], spans[-1][1]
        location = LocationDTO(page_number=first.page, paragraph_index=start)
        if last.page - first.page + 1 != params.get("required_pages", 1):
            return [
                issue(
                    self.rule_id,
                    "Аннотация занимает неверное число страниц.",
                    location,
                    actual=str(last.page - first.page + 1),
                    expected=str(params.get("required_pages", 1)),
                )
            ]
        if params.get("separate_page", True):
            outside_texts = (
                [block.text for block in outside_blocks]
                if section_blocks
                else [
                    paragraph.text
                    for i, paragraph in enumerate(doc.paragraphs)
                    if not start <= i < end and paragraph.text.strip()
                ]
            )
            for text in outside_texts:
                for before, after in locate_text(proof, text):
                    if before.page <= first.page <= after.page:
                        return [
                            issue(
                                self.rule_id,
                                "Страница аннотации содержит текст другого раздела.",
                                location,
                                actual=text[:120],
                            )
                        ]
        return []


@register_rule("TOC_CONTENT")
class TocContentRule(BaseRule):
    def check(self, doc, params):
        headings = params.get("headings", ["СОДЕРЖАНИЕ"])
        start, end, entries = parse_toc(doc, headings)
        if start is None:
            return [issue(self.rule_id, "Раздел СОДЕРЖАНИЕ с разрешённым названием не найден.")]
        if end is None:
            return [unavailable(self.rule_id, "Не удалось определить конец содержания.")]
        if not entries:
            return [issue(self.rule_id, "Раздел СОДЕРЖАНИЕ пуст.")]
        forbidden = {
            key(title)
            for title in params.get(
                "forbidden_titles", ["Титульный лист", "Задание", "Аннотация", "Содержание"]
            )
        }
        return [
            issue(
                self.rule_id,
                "Запрещённая запись в содержании.",
                LocationDTO(paragraph_index=entry.paragraph_index),
                actual=entry.title,
            )
            for entry in entries
            if key(entry.title) in forbidden
        ]


@register_rule("TOC_PAGES")
class TocPagesRule(BaseRule):
    def check(self, doc, params):
        start, end, entries = parse_toc(doc, params.get("headings", ["СОДЕРЖАНИЕ", "ОГЛАВЛЕНИЕ"]))
        if start is None or end is None or not entries:
            return [unavailable(self.rule_id, "Невозможно сопоставить страницы: содержание не разобрано.")]
        proof = evidence(doc)
        findings = []
        for entry in entries:
            location = LocationDTO(paragraph_index=entry.paragraph_index, snippet=entry.title[:100])
            if entry.page is None:
                findings.append(
                    issue(
                        self.rule_id, "У записи содержания нет номера страницы.", location, actual=entry.title
                    )
                )
                continue
            # Match full normalized heading including section number. Never fuzzy-approve pages.
            candidates = [
                (i, p) for i, p in enumerate(doc.paragraphs[end:], end) if key(p.text) == key(entry.title)
            ]
            if len(candidates) != 1:
                findings.append(
                    issue(
                        self.rule_id,
                        "Заголовок из содержания не найден однозначно в тексте.",
                        location,
                        status="not_checked",
                        actual=entry.title,
                    )
                )
                continue
            if not proof or not proof.pages:
                findings.append(
                    unavailable(
                        self.rule_id,
                        "Страницы не проверены: "
                        + (proof.rendering_error if proof and proof.rendering_error else "PDF недоступен."),
                    )
                )
                break
            matches = page_matches(doc, candidates[0][1].text)
            if len(matches) != 1:
                findings.append(
                    issue(
                        self.rule_id,
                        "Начало раздела не сопоставлено с PDF однозначно.",
                        location,
                        status="not_checked",
                        actual=entry.title,
                    )
                )
                continue
            page, _ = matches[0]
            actual = page.printed_number
            numbered_pages = [item for item in proof.pages if item.printed_number is not None]
            if (
                actual is None
                and proof.has_page_fields
                and not proof.page_restarts
                and numbered_pages
                and all(item.printed_number == item.number for item in numbered_pages)
            ):
                actual = page.number
            if actual is None:
                findings.append(
                    issue(
                        self.rule_id,
                        "Не определён отображаемый номер страницы раздела.",
                        location,
                        status="not_checked",
                        actual=entry.title,
                    )
                )
            elif actual != entry.page:
                location.page_number = page.number
                findings.append(
                    issue(
                        self.rule_id,
                        "Номер страницы в содержании расходится с началом раздела.",
                        location,
                        actual=str(entry.page),
                        expected=str(actual),
                    )
                )
        return findings
