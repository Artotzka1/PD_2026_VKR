"""Typography rules package."""

from app.rule_engine.rules.typography.fonts import MainTextFontRule
from app.rule_engine.rules.typography.headings import HeadingsFormatRule
from app.rule_engine.rules.typography.indents import ParagraphIndentRule
from app.rule_engine.rules.typography.margins import MarginsRule
from app.rule_engine.rules.typography.page_numbering import PageNumberingRule
from app.rule_engine.rules.typography.sections_new_page import SectionsNewPageRule
from app.rule_engine.rules.typography.subsections_spacing import SubsectionsSpacingRule

__all__ = [
    "HeadingsFormatRule",
    "MainTextFontRule",
    "MarginsRule",
    "PageNumberingRule",
    "ParagraphIndentRule",
    "SectionsNewPageRule",
    "SubsectionsSpacingRule",
]