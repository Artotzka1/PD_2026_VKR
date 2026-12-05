"""Self-hosted LanguageTool client with bounded batches and source locations."""

import json
import re
from time import monotonic
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler


class LanguageCheckUnavailable(RuntimeError):
    def __init__(self, matches):
        super().__init__("Языковая проверка выполнена не полностью.")
        self.matches = matches


def utf16_index(text, offset):
    return len(text.encode("utf-16-le")[: offset * 2].decode("utf-16-le", errors="ignore"))


def language_batches(blocks, limit=3000):
    chunks = []
    spans = []
    size = 0
    for block in blocks:
        text = block.text
        if block.kind not in {"paragraph", "table", "footnote"} or re.search(
            r"code|код|листинг", block.style_name, re.IGNORECASE
        ):
            continue
        masked = re.sub(r"https?://\S+|`[^`]*`", lambda match: " " * len(match.group()), text)
        if masked.lstrip().startswith(("=", "$", "#include", "def ", "import ", "SELECT ")):
            continue
        offset = 0
        while offset < len(masked):
            end = min(offset + limit, len(masked))
            if end < len(masked):
                separator = masked.rfind(" ", offset + limit // 2, end)
                if separator > offset:
                    end = separator + 1
            chunk = masked[offset:end]
            if size + len(chunk) + 2 > limit and chunks:
                yield "\n\n".join(chunks), spans
                chunks, spans, size = [], [], 0
            if chunk.strip():
                start = size + (2 if chunks else 0)
                spans.append((start, start + len(chunk), block, offset))
                chunks.append(chunk)
                size = start + len(chunk)
            offset = end
    if chunks:
        yield "\n\n".join(chunks), spans


def check_language(blocks, url, params, timeout=20):
    findings = []
    deadline = monotonic() + 90
    allowed = {word.casefold() for word in params.get("allowed_terms", [])}
    disabled = params.get("disabled_rules", [])
    enabled_categories = set(params.get("categories", ["TYPOS", "PUNCTUATION", "GRAMMAR", "CASING"]))
    try:
        for chunk, spans in language_batches(blocks):
            if monotonic() >= deadline:
                raise TimeoutError("Превышено время языковой проверки.")
            payload = {"text": chunk, "language": "ru", "disabledRules": ",".join(disabled)}
            request = Request(url.rstrip("/") + "/v2/check", data=urlencode(payload).encode())
            with build_opener(ProxyHandler({})).open(
                request, timeout=min(timeout, deadline - monotonic())
            ) as response:
                result = json.loads(response.read(5 * 1024 * 1024))
            if not isinstance(result.get("matches"), list):
                raise ValueError("Некорректный ответ языкового анализатора.")
            for match in result["matches"]:
                rule = match.get("rule", {})
                if rule.get("category", {}).get("id") not in enabled_categories:
                    continue
                offset = utf16_index(chunk, match["offset"])
                end = utf16_index(chunk, match["offset"] + match["length"])
                source = next((span for span in spans if span[0] <= offset and end <= span[1]), None)
                if source is None:
                    continue
                start, _, block, original_offset = source
                actual = block.text[original_offset + offset - start : original_offset + end - start]
                if actual.casefold() in allowed:
                    continue
                findings.append(
                    {
                        "message": match["message"],
                        "actual": actual,
                        "suggestions": [item["value"] for item in match.get("replacements", [])[:5]],
                        "rule_id": rule.get("id"),
                        "location": block.location,
                        "snippet": block.text[
                            max(0, original_offset + offset - start - 30) : original_offset + end - start + 50
                        ],
                        "offset": original_offset + offset - start,
                    }
                )
    except Exception as exc:
        raise LanguageCheckUnavailable(findings) from exc
    return findings
