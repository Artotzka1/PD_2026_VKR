"""Flag explicit AI attributions and likely direct quotations with missing references."""

import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.bibliography.utils import BIBLIOGRAPHY_HEADING_REGEX
from app.rule_engine.rules.structure.body_boundaries import appendix_headers, cover_header_end, is_toc_entry, main_text_start

REFERENCE = (
    r"\[\s*[1-9]\d*(?:\s*[-–—,;]\s*[1-9]\d*)*"
    r"(?:\s*[,;]\s*(?:с|c|стр|p|pp)\.?\s*\d+(?:\s*[-–—]\s*\d+)?)?\s*\]"
)
QUOTE = re.compile(r'«([^»]+)»|“([^”]+)”|"([^"\n]+)"')
AI_ATTRIBUTION = re.compile(
    r"\b(?:сгенерирован\w*|создан\w*|написан\w*|подготовлен\w*)\s+"
    r"(?:(?:с помощью|с использованием|при помощи)\s+)?"
    r"(?:нейросеть\w*|нейросети\w*|искусственн\w*\s+интеллект\w*|ИИ|ChatGPT|GigaChat|YandexGPT|Claude|DeepSeek)\b",
    re.IGNORECASE,
)
REFERENCE_AFTER = re.compile(r"^[\s,.;:()—–-]*" + REFERENCE, re.IGNORECASE)
REFERENCE_BEFORE = re.compile(REFERENCE + r"[\s,.:()—–-]*$", re.IGNORECASE)
AI_SOURCE = re.compile(REFERENCE + r"|https?://[^\s<>]+", re.IGNORECASE)
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[А-ЯЁA-Z])")
QUOTE_STYLES = {"quote", "intense quote", "цитата", "выделенная цитата"}


@register_rule("AI_GENERATION_CHECK")
class AIGenerationCheckRule(BaseRule):
    """Check references in identifiable cases without inferring who wrote the text."""

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        end = next((index for index, _ in appendix_headers(doc)), len(doc.paragraphs))
        start = main_text_start(doc)
        if start is None:
            start = cover_header_end(doc)
        violations = []
        for index in range(start, end):
            paragraph = doc.paragraphs[index]
            if is_toc_entry(paragraph):
                continue
            text = paragraph.text.strip()
            if BIBLIOGRAPHY_HEADING_REGEX.fullmatch(text.rstrip(".:").rstrip()):
                break
            if paragraph.is_heading:
                continue
            for sentence in SENTENCE_BOUNDARY.split(text):
                for match in AI_ATTRIBUTION.finditer(sentence):
                    if AI_SOURCE.search(sentence):
                        continue
                    violations.append(ViolationDTO(
                        self.rule_id, "После явного указания на использование ИИ проверьте ссылку на источник.",
                        LocationDTO(paragraph_index=index, snippet=match.group()[:80]),
                        expected_value="Ссылка на источник с указанием использованного инструмента",
                    ))
                    break
            quote_matches = list(QUOTE.finditer(text))
            quote_style = paragraph.style_name.lower() in QUOTE_STYLES
            if quote_style and not quote_matches and len(text.split()) >= 3 and not AI_SOURCE.search(text):
                violations.append(ViolationDTO(
                    self.rule_id, "Абзац, оформленный как цитата, не содержит ссылки на источник.",
                    LocationDTO(paragraph_index=index, snippet=text[:80]),
                    expected_value="Библиографическая ссылка рядом с цитатой",
                ))
            for match in quote_matches:
                quote = next(value for value in match.groups() if value is not None)
                prefix = text[:match.start()].rstrip()
                likely_quote = prefix.endswith(":") or not prefix or quote_style
                if not likely_quote or len(quote.split()) < 3:
                    continue
                if REFERENCE_AFTER.match(text[match.end():]) or REFERENCE_BEFORE.search(prefix):
                    continue
                violations.append(ViolationDTO(
                    self.rule_id, "Возможная прямая цитата без ссылки на источник.",
                    LocationDTO(paragraph_index=index, snippet=match.group()[:80]),
                    expected_value="Библиографическая ссылка рядом с цитатой",
                ))
        return violations
