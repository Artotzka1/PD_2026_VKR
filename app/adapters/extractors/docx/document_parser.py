import re

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from app.adapters.extractors.docx.app_props import extract_page_count
from app.adapters.extractors.docx.styles_xml import StyleHierarchyResolver, safe_xpath
from app.domain.dto.document import DocumentDTO, ParagraphDTO, RunDTO, SectionMarginsDTO, TableDTO


def iter_body_blocks(document):
    """Expose paragraphs from Word's generated TOC alongside ordinary body blocks."""
    for block in document.element.body:
        if block.tag == qn("w:sdt"):
            gallery = safe_xpath(block, "./w:sdtPr//w:docPartGallery/@w:val")
            styles = safe_xpath(block, "./w:sdtContent/w:p/w:pPr/w:pStyle/@w:val")
            fields = safe_xpath(block, "./w:sdtContent//w:instrText/text()")
            if (
                any(name.casefold() in {"table of contents", "оглавление", "содержание"} for name in gallery)
                or any(re.fullmatch(r"(?:toc|оглавление|содержание)\s*\d+", name, re.IGNORECASE) for name in styles)
                or any(re.match(r"\s*TOC\b", field) for field in fields)
            ):
                yield from safe_xpath(block, "./w:sdtContent/w:p")
                continue
        yield block


class DocxExtractor:
    """Extractor for Microsoft Word (.docx) documents into Domain DTOs."""

    def extract(self, file_path: str) -> DocumentDTO:
        # 1. Extract metadata (pages, words) from docProps/app.xml
        pages, words = extract_page_count(file_path)

        # 2. Open document via python-docx
        doc = Document(file_path)

        # 3. Initialize style hierarchy resolver
        resolver = StyleHierarchyResolver(doc)

        # 4. Initialize empty DTO collections
        paragraphs_dto: list[ParagraphDTO] = []
        tables_dto: list[TableDTO] = []

        # 5. Iterate over paragraphs
        for block in iter_body_blocks(doc):
            if block.tag != qn("w:p"):
                continue
            p = Paragraph(block, doc._body)
            text = p.text
            style_name = p.style.name if (p.style and hasattr(p.style, "name") and p.style.name) else "Normal"

            alignment = resolver.get_paragraph_alignment(p)
            indent_mm = resolver.get_paragraph_indent_mm(p)

            style_lower = style_name.lower()
            is_heading = "heading" in style_lower or "заголовок" in style_lower

            runs_dto: list[RunDTO] = []
            for run in p.runs:
                is_bold = bool(run.bold)
                is_italic = bool(run.italic)
                font_size_pt = resolver.get_run_font_size(run, p)

                runs_dto.append(
                    RunDTO(
                        text=run.text,
                        is_bold=is_bold,
                        is_italic=is_italic,
                        font_size_pt=font_size_pt,
                        font_name=resolver.get_run_font_name(run, p),
                    )
                )

            list_level = resolver.get_list_level(p)

            has_image = False
            if hasattr(p, "_p") and p._p is not None:
                has_image = bool(p._p.xpath(".//w:drawing | .//w:pict"))

            # Извлечение новых свойств для правил 29 и 30
            page_break_before = resolver.get_page_break_before(p)
            spacing_after_mm = resolver.get_spacing_after_mm(p)

            paragraphs_dto.append(
                ParagraphDTO(
                    text=text,
                    style_name=style_name,
                    alignment=alignment,
                    indent_mm=indent_mm,
                    is_heading=is_heading,
                    runs=runs_dto,
                    list_level=list_level,
                    has_image=has_image,
                    page_break_before=page_break_before,
                    spacing_after_mm=spacing_after_mm,
                )
            )

        # 6. Iterate over tables
        for table in doc.tables:
            rows_count = len(table.rows)
            cols_count = len(table.columns)
            text_content: list[list[str]] = []

            for row in table.rows:
                row_texts = [cell.text for cell in row.cells]
                text_content.append(row_texts)

            tables_dto.append(
                TableDTO(
                    rows_count=rows_count,
                    cols_count=cols_count,
                    text_content=text_content,
                )
            )

        section_margins = []
        for section in doc.sections:
            section_margins.append(SectionMarginsDTO(*(
                float(margin.mm) if margin is not None else None
                for margin in (section.left_margin, section.right_margin, section.top_margin, section.bottom_margin)
            )))
        first_section = section_margins[0] if section_margins else SectionMarginsDTO(None, None, None, None)

        # 8. Return populated DocumentDTO
        return DocumentDTO(
            paragraphs=paragraphs_dto,
            tables=tables_dto,
            total_pages=pages,
            words_count=words,
            margin_left_mm=first_section.left_mm,
            margin_right_mm=first_section.right_mm,
            margin_top_mm=first_section.top_mm,
            margin_bottom_mm=first_section.bottom_mm,
            section_margins=section_margins,
        )
