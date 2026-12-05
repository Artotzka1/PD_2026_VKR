"""Criterion 6: spelling, punctuation and grammar, with configurable literary expressions."""

import re
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.inspection_utils import evidence, issue, unavailable
from app.domain.dto.violation import LocationDTO


@register_rule("RUSSIAN_LANGUAGE")
class RussianLanguageRule(BaseRule):
    def check(self, doc, params):
        proof = evidence(doc)
        if proof is None:
            return [unavailable(self.rule_id, "Отсутствуют данные языкового анализа.")]
        findings = []
        for match in proof.linguistic_matches:
            location = LocationDTO(**vars(match["location"]))
            location.snippet = match.get("snippet", match["actual"])
            findings.append(
                issue(
                    self.rule_id,
                    match["message"],
                    location,
                    actual=match["actual"],
                    expected=", ".join(match["suggestions"]) or None,
                )
            )
        for block in proof.blocks:
            for phrase, replacement in params.get("forbidden_expressions", {}).items():
                if re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", block.text, re.IGNORECASE):
                    findings.append(
                        issue(
                            self.rule_id,
                            "Выражение отмечено кафедрой как недопустимое.",
                            block.location,
                            actual=phrase,
                            expected=replacement,
                        )
                    )
        if proof.linguistic_error:
            findings.append(unavailable(self.rule_id, proof.linguistic_error))
        return findings
