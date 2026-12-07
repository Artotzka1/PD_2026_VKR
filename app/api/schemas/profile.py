"""Editable profile and template descriptions stored in the existing JSONB config."""

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FieldLocator(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor: str = Field(min_length=1, max_length=300)
    direction: Literal["same", "after", "before"] = "same"
    max_blocks: int = Field(3, ge=1, le=12)
    value_type: Literal["text", "person", "degree", "rank"] = "text"


class TemplateElement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1000)
    match: Literal["exact", "contains"] = "exact"
    alignment: str | None = None
    font_name: str | None = None
    font_size_pt: float | None = Field(None, gt=0, le=100)
    required_value: bool = False
    kind: Literal["paragraph", "table"] | None = None


class TemplateTable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor: str = Field(min_length=1, max_length=300)
    min_rows: int = Field(1, ge=1, le=500)
    min_columns: int = Field(1, ge=1, le=100)


class TemplateSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=100)
    confirmed: bool = False
    start_anchor: str | None = None
    preceding_blocks: int = Field(0, ge=0, le=20)
    end_anchors: list[str] = Field(default_factory=list, max_length=20)
    max_blocks: int = Field(100, ge=1, le=500)
    elements: list[TemplateElement] = Field(default_factory=list, max_length=200)
    fields: dict[str, FieldLocator] = Field(default_factory=dict)
    tables: list[TemplateTable] = Field(default_factory=list, max_length=20)
    require_order: bool = True

    @model_validator(mode="after")
    def confirmed_template_has_structure(self):
        if self.confirmed and not self.elements:
            raise ValueError("Подтверждённый макет должен содержать обязательные элементы.")
        return self


class ProfileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=255)
    rules_config: dict[str, dict[str, Any]]


class MetadataSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    ignore_case: bool = False
    equate_yo: bool = False
    aliases: dict[str, str] = Field(default_factory=dict)
    allow_internal_quotes: bool | None = None


class TemplateSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    template_id: str | None = None
    template: TemplateSpec | None = None


class AnnotationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    headings: list[str] = Field(default_factory=lambda: ["АННОТАЦИЯ"], min_length=1)
    following_headings: list[str] = Field(default_factory=lambda: ["СОДЕРЖАНИЕ", "ОГЛАВЛЕНИЕ", "ВВЕДЕНИЕ"])
    required_pages: int = Field(1, ge=1, le=20)
    separate_page: bool = True


class TocSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    headings: list[str] = Field(default_factory=lambda: ["СОДЕРЖАНИЕ"], min_length=1)
    forbidden_titles: list[str] = Field(
        default_factory=lambda: ["Титульный лист", "Задание", "Аннотация", "Содержание"]
    )


class LanguageSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    categories: list[str] = Field(
        default_factory=lambda: ["TYPOS", "PUNCTUATION", "GRAMMAR", "CASING"], min_length=1
    )
    allowed_terms: list[str] = Field(default_factory=list)
    disabled_rules: list[str] = Field(default_factory=list)
    forbidden_expressions: dict[str, str] = Field(default_factory=dict)
