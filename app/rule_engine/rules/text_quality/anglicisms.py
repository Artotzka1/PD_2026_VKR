"""Forbidden anglicisms validation rule."""

import json
from pathlib import Path
import re

from app.domain.dto.document import DocumentDTO
from app.domain.dto.violation import LocationDTO, ViolationDTO
from app.rule_engine.base import BaseRule
from app.rule_engine.registry import register_rule
from app.rule_engine.rules.structure.inspection_utils import unavailable

DEFAULT_DICT_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "domain" / "dictionaries" / "anglicisms.json"
)


@register_rule("FORBIDDEN_ANGLICISMS")
class AnglicismsRule(BaseRule):
    """Validates that document does not contain unacceptable borrowed terms / anglicisms."""

    def __init__(self, dict_path: Path | str | None = None) -> None:
        """Load forbidden anglicisms dictionary from JSON."""
        target_path = Path(dict_path) if dict_path else DEFAULT_DICT_PATH
        if target_path.exists():
            with open(target_path, "r", encoding="utf-8") as f:
                self.anglicisms: dict[str, str] = json.load(f)
        else:
            self.anglicisms = {
                "бэкенд": "серверная часть",
                "фронтенд": "клиентская часть",
                "датасет": "набор данных",
            }

    def check(self, doc: DocumentDTO, params: dict) -> list[ViolationDTO]:
        """Scan all paragraphs for forbidden anglicisms and suggest replacements.

        Args:
            doc: Extracted document DTO.
            params: Parameters including optional 'anglicisms' dictionary override.

        Returns:
            List of detected ViolationDTO instances (empty if compliant).
        """
        dictionary = params.get("anglicisms", self.anglicisms)
        terms = {word.casefold(): suggestion for word, suggestion in dictionary.items()}
        for word, forms in params.get("word_forms", {}).items():
            suggestion = terms.get(word.casefold())
            if suggestion is not None:
                terms.update((form.casefold(), suggestion) for form in forms)
        for word in params.get("allowed_terms", []):
            terms.pop(word.casefold(), None)
        if not terms:
            return []
        alternatives = "|".join(re.escape(word) for word in sorted(terms, key=len, reverse=True))
        pattern = re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)
        violations: list[ViolationDTO] = []

        def scan(text: str, *, paragraph_index: int | None = None, item_title: str | None = None) -> None:
            for match in pattern.finditer(text):
                found_word = match.group()
                suggestion = terms[found_word.casefold()]
                violations.append(
                    ViolationDTO(
                        self.rule_id,
                        f"Найден недопустимый англицизм '{found_word}'. Рекомендуется заменить на: '{suggestion}'",
                        LocationDTO(
                            paragraph_index=paragraph_index,
                            item_title=item_title,
                            snippet=text[max(0, match.start() - 20) : match.end() + 30],
                        ),
                        severity="ERROR",
                        actual_value=found_word,
                        expected_value=suggestion,
                    )
                )

        proof = doc.inspection
        if proof is not None:
            for block in [*proof.blocks, *proof.supplementary]:
                if block.kind == "table" and not params.get("check_tables", True):
                    continue
                if re.search(r"code|код|листинг", block.style_name, re.IGNORECASE):
                    continue
                text = re.sub(r"https?://\S+|`[^`]*`", " ", block.text)
                scan(
                    text, paragraph_index=block.location.paragraph_index, item_title=block.location.item_title
                )
            if params.get("check_images", True) and proof.image_error:
                violations.append(unavailable(self.rule_id, proof.image_error))
            return violations
        for index, paragraph in enumerate(doc.paragraphs):
            scan(paragraph.text, paragraph_index=index)
        if params.get("check_tables", True):
            for table_index, table in enumerate(doc.tables, start=1):
                for row_index, row in enumerate(table.text_content, start=1):
                    for cell_index, cell in enumerate(row, start=1):
                        scan(
                            cell, item_title=f"Таблица {table_index}, строка {row_index}, ячейка {cell_index}"
                        )

        return violations
