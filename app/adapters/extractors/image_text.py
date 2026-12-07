"""Optional local OCR of embedded images, with explicit confidence limitations."""

import csv
from io import StringIO
import shutil
import subprocess
from time import monotonic
from docx import Document
from app.domain.dto.inspection import TextBlock
from app.domain.dto.violation import LocationDTO


def extract_image_text(path, max_images=100, timeout=60, confidence=65):
    parts = [
        part for part in Document(path).part.package.parts if str(part.partname).startswith("/word/media/")
    ]
    if not parts:
        return [], None
    if shutil.which("tesseract") is None:
        return [], "OCR недоступен. Текст в изображениях не проверен."
    deadline = monotonic() + timeout
    result, uncertain = [], len(parts) > max_images
    for part in parts[:max_images]:
        if monotonic() >= deadline:
            return result, "Истекло время проверки изображений."
        process = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "rus+eng", "--psm", "11", "tsv"],
            input=part.blob,
            capture_output=True,
            timeout=max(0.1, min(15, deadline - monotonic())),
        )
        if process.returncode:
            uncertain = True
            continue
        words = []
        for row in csv.DictReader(StringIO(process.stdout.decode("utf-8")), delimiter="\t"):
            if row.get("text", "").strip():
                words.append(row["text"])
                uncertain |= float(row["conf"]) < confidence
        if words:
            result.append(
                TextBlock(" ".join(words), LocationDTO(item_title=str(part.partname)), 0, kind="image")
            )
    return (
        result,
        "OCR содержит неуверенно распознанные или неподдерживаемые изображения." if uncertain else None,
    )
