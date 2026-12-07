"""Expected values entered by the person performing the check."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReferenceData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    thesis_title: str | None = Field(None, max_length=2000)
    student_name: str | None = Field(None, max_length=300)
    supervisor_name: str | None = Field(None, max_length=300)
    supervisor_degree: str | None = Field(None, max_length=300)
    supervisor_rank: str | None = Field(None, max_length=300)

    @field_validator("thesis_title", "student_name", "supervisor_name", mode="after")
    @classmethod
    def nonempty_identity(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Ожидаемое значение не должно быть пустым.")
        return value
