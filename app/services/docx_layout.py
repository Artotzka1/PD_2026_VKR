"""Read layout evidence from the same Word blocks used by the DOCX extractor."""

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from app.adapters.extractors.docx.document_parser import iter_body_blocks
from app.adapters.extractors.docx.styles_xml import safe_xpath
from app.domain.dto.document import DocumentDTO
from app.domain.dto.document_layout import DocumentWithLayout, ParagraphLayout
from app.rule_engine.rules.structure.body_boundaries import appendix_headers, main_text_start
from app.rule_engine.utils import normalize_whitespace

TEXT_TAGS = {qn("w:drawing"), qn("w:pict")}


def _style_chain(style):
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        yield style.element
        style = style.base_style


def _property(elements, path, attribute="val"):
    for element in elements:
        if element is None:
            continue
        nodes = safe_xpath(element, path)
        if nodes:
            value = nodes[0].get(qn(f"w:{attribute}"))
            if value is not None or attribute == "val":
                return value if value is not None else "1"
    return None


def _is_on(value, default=False):
    return default if value is None else value not in {"0", "false", "off", "none"}


def _spacing(elements, edge):
    if _is_on(_property(elements, "./w:pPr/w:spacing", f"{edge}Autospacing")):
        return 0.0  # Word computes the automatic spacing during layout.
    twips = _property(elements, "./w:pPr/w:spacing", edge)
    return float(twips) / 20 if twips and twips.isdecimal() else 0.0


def _blank_line_height(paragraph, properties, styles, default_run):
    if paragraph.text.strip():
        return 0.0
    line = _property(properties, "./w:pPr/w:spacing", "line")
    line_rule = _property(properties, "./w:pPr/w:spacing", "lineRule")
    if line_rule in {"exact", "atLeast"} and line and line.isdecimal():
        return float(line) / 20
    font_size = _property([*styles, *default_run], "./w:rPr/w:sz")
    if not font_size or not font_size.isdecimal():
        return 0.0
    multiplier = float(line) / 240 if line and line.isdecimal() else 1.0
    return float(font_size) / 2 * multiplier


def _run_format(paragraph, styles, default_run):
    runs = [Run(node, paragraph) for node in paragraph._p.xpath("./w:r | ./w:hyperlink/w:r")]
    bold = []
    underlined = False
    for run in runs:
        if not run.text.strip():
            continue
        character_styles = list(_style_chain(run.style))
        direct_bold = _property([run._r], "./w:rPr/w:b")
        if direct_bold is None:
            # Bold toggles within styles, while direct formatting sets it absolutely.
            inherited_bold = _is_on(_property(default_run, "./w:rPr/w:b"))
            toggles = sum(
                _is_on(_property([style], "./w:rPr/w:b"))
                for style in [*styles, *character_styles]
            )
            bold.append(bool((inherited_bold + toggles) % 2))
        else:
            bold.append(_is_on(direct_bold))
        underlined |= _is_on(_property([run._r, *character_styles, *styles, *default_run], "./w:rPr/w:u"))
    return (all(bold) if bold else None), underlined


def _page_span(block, page, break_kind):
    first = last = None
    for node in block.iter():
        if (break_kind == "rendered" and node.tag == qn("w:lastRenderedPageBreak")) or (
            break_kind == "explicit" and node.tag == qn("w:br") and node.get(qn("w:type")) == "page"
        ):
            page += 1
        elif (node.tag == qn("w:t") and (node.text or "").strip()) or node.tag in TEXT_TAGS:
            first = page if first is None else first
            last = page
    return page, (first, last) if first is not None else None


def _is_a4(section):
    if section.page_width is None or section.page_height is None:
        return None
    width, height = sorted([section.page_width.mm, section.page_height.mm])
    return abs(width - 210) <= 1 and abs(height - 297) <= 1


def add_docx_layout(doc: DocumentDTO, file_path: str) -> DocumentWithLayout:
    source = Document(file_path)
    result = DocumentWithLayout(**vars(doc))
    default_paragraph = source.styles.element.xpath("./w:docDefaults/w:pPrDefault")
    default_run = source.styles.element.xpath("./w:docDefaults/w:rPrDefault")
    auto_hyphenation = _is_on(_property([source.settings.element], "./w:autoHyphenation"))

    start = main_text_start(doc)
    end = next((index for index, _ in appendix_headers(doc)), len(doc.paragraphs))
    sections = list(source.sections)
    sizes = set()
    body_spans = {"rendered": [], "explicit": []}
    pages = {"rendered": 1, "explicit": 1}
    explicit_pages_known = True
    section_index = 0
    index = 0
    in_body = False
    for block_index, block in enumerate(iter_body_blocks(source)):
        if block.tag == qn("w:sectPr"):
            continue
        is_paragraph = block.tag == qn("w:p")
        has_section_break = False
        if is_paragraph:
            paragraph = Paragraph(block, source._body)
            styles = list(_style_chain(paragraph.style))
            properties = [block, *styles, *default_paragraph]
            if _is_on(_property(properties, "./w:pPr/w:pageBreakBefore")) and (index or pages["explicit"] > 1):
                pages["explicit"] += 1
            has_section_break = bool(block.xpath("./w:pPr/w:sectPr"))
            if index == start:
                in_body = True
            if index == end:
                in_body = False
        elif block.tag == qn("w:sdt") and (start is None or index <= start):
            # Word can store its generated table of contents in a content control.
            in_body |= any(
                normalize_whitespace("".join(p.itertext(qn("w:t")))).casefold() in {"содержание", "оглавление"}
                for p in block.iter(qn("w:p"))
            )

        spans = {}
        for kind in pages:
            pages[kind], spans[kind] = _page_span(block, pages[kind], kind)
            if in_body and spans[kind] is not None:
                body_spans[kind].append(spans[kind])
                sizes.add(_is_a4(sections[section_index]) if section_index < len(sections) else None)

        if not is_paragraph:
            continue
        bold, underlined = _run_format(paragraph, styles, default_run)
        outline = _property(properties, "./w:pPr/w:outlineLvl")
        number_id = _property(properties, "./w:pPr/w:numPr/w:numId")
        result.layout[index] = ParagraphLayout(
            space_before_pt=_spacing(properties, "before"),
            space_after_pt=_spacing(properties, "after"),
            blank_line_pt=_blank_line_height(paragraph, properties, styles, default_run),
            contextual_spacing=_is_on(_property(properties, "./w:pPr/w:contextualSpacing")),
            keep_with_next=_is_on(_property(properties, "./w:pPr/w:keepNext")),
            widow_control=_is_on(_property(properties, "./w:pPr/w:widowControl"), default=True),
            bold=bold,
            underlined=underlined,
            soft_hyphen=next(block.iter(qn("w:softHyphen")), None) is not None,
            automatic_hyphenation=auto_hyphenation and not _is_on(
                _property(properties, "./w:pPr/w:suppressAutoHyphens")
            ),
            outline_level=int(outline) + 1 if outline in {"0", "1", "2", "3", "4", "5", "6", "7", "8"} else None,
            automatically_numbered=number_id not in {None, "0"},
            block_index=block_index,
            explicit_pages=spans["explicit"] or (pages["explicit"], pages["explicit"]),
            rendered_pages=spans["rendered"] or (pages["rendered"], pages["rendered"]),
        )
        index += 1
        if has_section_break and section_index + 1 < len(sections):
            section_index += 1
            start_type = sections[section_index].start_type
            if start_type in {WD_SECTION_START.ODD_PAGE, WD_SECTION_START.EVEN_PAGE}:
                explicit_pages_known = False
            elif start_type == WD_SECTION_START.NEW_PAGE:
                pages["explicit"] += 1

    result.has_rendered_pagination = pages["rendered"] > 1 and pages["rendered"] == doc.total_pages
    for kind, usable in (
        ("rendered", result.has_rendered_pagination),
        ("explicit", explicit_pages_known and pages["explicit"] > 1 and pages["explicit"] == doc.total_pages),
    ):
        if usable and body_spans[kind]:
            result.body_pages = body_spans[kind][-1][1] - body_spans[kind][0][0] + 1
            break
    result.body_is_a4 = False if False in sizes else (True if sizes == {True} else None)
    return result
