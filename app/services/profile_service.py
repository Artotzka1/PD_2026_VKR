import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.profile import RuleProfile
from app.rule_engine.registry import RULE_REGISTRY
from app.api.schemas.profile import (
    MetadataSettings,
    TemplateSettings,
    AnnotationSettings,
    TocSettings,
    LanguageSettings,
)
from pydantic import ValidationError

SETTING_MODELS = {
    "TITLE_PAGE_THEME": MetadataSettings,
    "STUDENT_NAME": MetadataSettings,
    "SUPERVISOR_DETAILS": MetadataSettings,
    "TITLE_TEMPLATE": TemplateSettings,
    "ASSIGNMENT_TEMPLATE": TemplateSettings,
    "ANNOTATION_PAGE": AnnotationSettings,
    "TOC_CONTENT": TocSettings,
    "TOC_PAGES": TocSettings,
    "RUSSIAN_LANGUAGE": LanguageSettings,
}

logger = logging.getLogger(__name__)

DEFAULT_PRESET_PATH = (
    Path(__file__).resolve().parents[2] / "resources" / "rule_presets" / "department_vkr_2025.yaml"
)
PRESET_PATHS = {
    "department_vkr_2025": DEFAULT_PRESET_PATH,
    "gost_7_32_2017": DEFAULT_PRESET_PATH.with_name("gost_7_32_2017.yaml"),
}


class ProfileConfigError(ValueError):
    """A selected profile cannot be used to run a meaningful check."""


class ProfileService:
    """Service for resolving and retrieving rule profiles and presets."""

    @staticmethod
    def validate_rules(rules: Any) -> dict[str, Any]:
        if not isinstance(rules, Mapping) or not rules:
            raise ProfileConfigError("В профиле не заданы правила проверки.")
        enabled = False
        for rule_id, settings in rules.items():
            if rule_id not in RULE_REGISTRY:
                raise ProfileConfigError(f"Неизвестное правило профиля: {rule_id}.")
            if not isinstance(settings, dict) or not isinstance(settings.get("enabled", True), bool):
                raise ProfileConfigError(f"Некорректная конфигурация правила {rule_id}.")
            enabled |= settings.get("enabled", True)
            if rule_id in SETTING_MODELS:
                try:
                    SETTING_MODELS[rule_id].model_validate(settings)
                except ValidationError as exc:
                    raise ProfileConfigError(f"Настройки {rule_id}: {exc}") from exc
            if rule_id in {"TITLE_TEMPLATE", "ASSIGNMENT_TEMPLATE"}:
                from app.services.template_service import resolve_template

                try:
                    resolve_template(settings)
                except (ValueError, OSError) as exc:
                    raise ProfileConfigError(str(exc)) from exc
        if not enabled:
            raise ProfileConfigError("В профиле выключены все правила.")
        return dict(rules)

    @staticmethod
    def load_yaml_preset(preset_path: Optional[Path | str] = None) -> dict[str, Any]:
        """
        Loads and parses a YAML preset file, returning the 'rules' dictionary section.

        Args:
            preset_path: Optional path to the YAML preset file.

        Returns:
            dict containing rule settings.
        """
        path = Path(preset_path) if preset_path else DEFAULT_PRESET_PATH
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            logger.error("Failed to read rule preset %s: %s", path, exc)
            raise ProfileConfigError("Не удалось загрузить профиль правил.") from exc
        return ProfileService.validate_rules(data.get("rules") if isinstance(data, dict) else None)

    @classmethod
    async def get_active_profile_config(
        cls,
        session: Optional[AsyncSession] = None,
        profile_id: Optional[int] = None,
        preset: str | None = None,
    ) -> dict[str, Any]:
        """
        Get active profile configuration rules.

        Resolve an explicit database profile or preset without substituting another
        profile on lookup failure. The department preset is used when neither is supplied.

        Args:
            session: Optional async SQLAlchemy session.
            profile_id: Optional ID of the rule profile.

        Returns:
            dict[str, Any]: Rules configuration mapping rule_id to rule parameters.
        """
        if profile_id is not None:
            if preset is not None or session is None:
                raise ProfileConfigError("Укажите один способ выбора профиля.")
            result = await session.execute(select(RuleProfile).where(RuleProfile.id == profile_id))
            profile = result.scalar_one_or_none()
            if profile is None:
                raise ProfileConfigError(f"Профиль правил {profile_id} не найден.")
            return cls.validate_rules(profile.rules_config)

        if preset is None:
            return cls.load_yaml_preset()
        if preset not in PRESET_PATHS:
            raise ProfileConfigError(f"Неизвестный профиль правил: {preset}.")
        return cls.load_yaml_preset(PRESET_PATHS[preset])
