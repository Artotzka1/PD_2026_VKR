"""Extract rendered lines and visible Arabic footer numbers from an in-memory PDF."""

from io import BytesIO
import re
from app.domain.dto.inspection import PdfLine, PdfPage


def parse_pdf(data, max_pages=500):
    import pdfplumber

    pages = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        if len(pdf.pages) > max_pages:
            raise ValueError("Превышено допустимое число страниц PDF.")
        for number, page in enumerate(pdf.pages, 1):
            words = page.extract_words(x_tolerance=2, y_tolerance=3)
            rows = []
            for word in sorted(words, key=lambda value: (round(value["top"] / 3), value["x0"])):
                if not rows or abs(rows[-1][0]["top"] - word["top"]) > 3:
                    rows.append([])
                rows[-1].append(word)
            lines = []
            printed = []
            for row in rows:
                row.sort(key=lambda word: word["x0"])
                text = " ".join(word["text"] for word in row)
                top = min(word["top"] for word in row)
                bottom = max(word["bottom"] for word in row)
                centered = abs((row[0]["x0"] + row[-1]["x1"]) / 2 - page.width / 2) < page.width * 0.15
                if top > page.height * 0.88 and centered and re.fullmatch(r"\d{1,4}", text.strip()):
                    printed.append(int(text.strip()))
                else:
                    lines.append(PdfLine(text, number, top, bottom))
            pages.append(PdfPage(number, page.height, lines, printed[0] if len(printed) == 1 else None))
    return pages
