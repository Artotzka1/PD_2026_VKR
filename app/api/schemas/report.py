from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class LocationDTO(BaseModel):
    """Coordinates and text snippet pinpointing a violation location."""

    page_number: Optional[int] = Field(None, description="Физическая страница")
    paragraph_index: Optional[int] = Field(None, description="Порядковый номер абзаца")
    item_title: Optional[str] = Field(None, description="Например: Таблица 2")
    snippet: Optional[str] = Field(None, description="Фрагмент текста с ошибкой")

    model_config = ConfigDict(from_attributes=True)


class ViolationSchema(BaseModel):
    """Schema representing a single detected violation."""

    rule_id: str = Field(..., description="Идентификатор правила")
    severity: str = Field(default="WARNING", description="ERROR | WARNING | INFO")
    message: str = Field(..., description="Описание несоответствия")
    location: LocationDTO = Field(default_factory=LocationDTO)
    actual_value: Optional[str] = None
    expected_value: Optional[str] = None
    check_status: str = "violation"

    model_config = ConfigDict(from_attributes=True)


class DocumentStatsSchema(BaseModel):
    """High-level structural counts for the analyzed document."""

    total_paragraphs: int = Field(0, description="Общее число абзацев")
    total_tables: int = Field(0, description="Общее число таблиц")
    total_sections: int = Field(1, description="Общее число секций")

    model_config = ConfigDict(from_attributes=True)


class AppliedProfileSchema(BaseModel):
    profile_id: int | None = None
    preset: str | None = None
    rules: dict[str, dict[str, Any]]
    templates: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ReportResponse(BaseModel):
    """Complete validation report returned to client."""

    job_id: str = Field(..., description="UUID задачи")
    filename: Optional[str] = Field("document.docx", description="Имя проверенного файла")
    is_valid: bool = Field(..., description="Все включённые проверки завершены, ошибки ERROR отсутствуют")
    summary: str = Field("", description="Краткое текстовое резюме отчета")
    total_errors: int = Field(0, description="Количество критических ошибок")
    total_warnings: int = Field(0, description="Количество предупреждений")
    stats: Optional[DocumentStatsSchema] = Field(None, description="Статистика документа")
    violations: List[ViolationSchema] = Field(default_factory=list, description="Список нарушений")
    profile: AppliedProfileSchema | None = None
    checks: list[dict[str, Any]] = Field(default_factory=list)
    is_complete: bool | None = None

    model_config = ConfigDict(from_attributes=True)
