"""Collect ordered text, table and drawing evidence without changing legacy paragraph indices."""

from lxml import etree
import re
from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.adapters.extractors.docx.document_parser import iter_body_blocks
from app.adapters.extractors.docx.styles_xml import StyleHierarchyResolver
from app.domain.dto.inspection import InspectionEvidence, TextBlock
from app.domain.dto.violation import LocationDTO


def collect_evidence(path, reference=None):
    source = Document(path)
    resolver = StyleHierarchyResolver(source)
    result = InspectionEvidence(reference=reference or {})
    paragraph_index = 0

    def add(paragraph, location, kind, table_key=None):
        text = paragraph.text.strip()
        has_image = bool(paragraph._p.xpath(".//w:drawing | .//w:pict"))
        if not text and not has_image:
            return
        run = next((r for r in paragraph.runs if r.text.strip()), None)
        result.blocks.append(
            TextBlock(
                text,
                location,
                len(result.blocks),
                resolver.get_paragraph_alignment(paragraph),
                resolver.get_run_font_name(run, paragraph) if run is not None else None,
                resolver.get_run_font_size(run, paragraph) if run is not None else None,
                kind,
                paragraph.style.name,
                table_key,
                has_image,
            )
        )
        for node in paragraph._p.xpath(".//w:txbxContent"):
            drawing_text = " ".join(child.text or "" for child in node.iter(qn("w:t")))
            if drawing_text:
                result.supplementary.append(TextBlock(drawing_text, location, 0, kind="drawing"))

    def visit_table(table, title):
        result.tables[title] = (len(table.rows), len(table.columns))
        seen = set()
        for row_index, row in enumerate(table.rows, 1):
            for cell_index, cell in enumerate(row.cells, 1):
                if cell._tc in seen:
                    continue
                seen.add(cell._tc)
                label = f"{title}, строка {row_index}, ячейка {cell_index}"
                for block in cell._tc:
                    if block.tag == qn("w:p"):
                        add(Paragraph(block, cell), LocationDTO(item_title=label), "table", title)
                    elif block.tag == qn("w:tbl"):
                        visit_table(Table(block, cell), label + ", вложенная таблица")

    table_index = 0
    for block in iter_body_blocks(source):
        if block.tag == qn("w:p"):
            add(Paragraph(block, source._body), LocationDTO(paragraph_index=paragraph_index), "paragraph")
            paragraph_index += 1
        elif block.tag == qn("w:tbl"):
            table_index += 1
            visit_table(Table(block, source._body), f"Таблица {table_index}")

    package = source.part.package
    for part in package.parts:
        name = str(part.partname)
        if name in {"/word/footnotes.xml", "/word/endnotes.xml"}:
            root = etree.fromstring(
                part.blob, parser=etree.XMLParser(resolve_entities=False, no_network=True)
            )
            for note in root:
                if note.get(qn("w:type")) in {"separator", "continuationSeparator"}:
                    continue
                text = " ".join(
                    note.xpath(
                        ".//w:t/text()",
                        namespaces={"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"},
                    )
                )
                if text:
                    result.supplementary.append(
                        TextBlock(
                            text, LocationDTO(item_title=f"Сноска {note.get(qn('w:id'))}"), 0, kind="footnote"
                        )
                    )
        if name.startswith(("/word/charts/", "/word/diagrams/")) and name.endswith(".xml"):
            root = etree.fromstring(
                part.blob, parser=etree.XMLParser(resolve_entities=False, no_network=True)
            )
            strings = root.xpath(
                "//*[local-name()='t' or (local-name()='v' and not(number(.)=number(.)))]/text()"
            )
            text = " ".join(dict.fromkeys(strings))
            if text:
                result.supplementary.append(TextBlock(text, LocationDTO(item_title=name), 0, kind="chart"))
    for section in source.sections:
        for footer in (section.footer, section.first_page_footer, section.even_page_footer):
            fields = footer._element.xpath(".//w:instrText/text() | .//w:fldSimple/@w:instr")
            result.has_page_fields |= any(
                re.search(r"\bPAGE\b", value, re.IGNORECASE) is not None for value in fields
            )
    result.page_restarts = any(section._sectPr.xpath("./w:pgNumType/@w:start") for section in source.sections)
    # Count distinct embedded image parts; OCR reports its own failure explicitly.
    result.image_error = (
        "Изображения ещё не проверены распознаванием текста."
        if any(str(part.partname).startswith("/word/media/") for part in package.parts)
        else None
    )
    return result
