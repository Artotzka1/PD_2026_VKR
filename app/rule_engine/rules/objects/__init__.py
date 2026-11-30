"""Objects rules package (figures, tables, listings, appendices, illustrations)."""

from app.rule_engine.rules.objects.appendices import AppendicesRule
from app.rule_engine.rules.objects.figures import FiguresRule
from app.rule_engine.rules.objects.illustrations import IllustrationsQualityRule
from app.rule_engine.rules.objects.listings import ListingsRule
from app.rule_engine.rules.objects.tables import TablesRule

__all__ = [
    "AppendicesRule",
    "FiguresRule",
    "IllustrationsQualityRule",
    "ListingsRule",
    "TablesRule",
]