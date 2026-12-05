"""Manage JSONB rule profiles and confirm templates uploaded as ordinary Word samples."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.api.schemas.profile import ProfileWrite
from app.domain.models.profile import RuleProfile
from app.services.docx_upload import read_docx_upload
from app.services.profile_service import ProfileService, ProfileConfigError, PRESET_PATHS
from app.services.template_service import propose_template, resolve_template

router = APIRouter()


def serialize(profile):
    return {"id": profile.id, "name": profile.name, "rules_config": profile.rules_config}


@router.get("/presets")
async def presets():
    return {name: ProfileService.load_yaml_preset(path) for name, path in PRESET_PATHS.items()}


@router.get("/templates/{template_id}")
async def template(template_id: str):
    try:
        return resolve_template({"template_id": template_id})
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/templates/analyze")
async def analyze_template(file: UploadFile = File(...)):
    data = await read_docx_upload(file)
    try:
        return propose_template(data, file.filename)
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, "Не удалось разобрать DOCX-макет.") from exc


@router.get("/")
async def list_profiles(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RuleProfile).order_by(RuleProfile.id))
    return [serialize(profile) for profile in result.scalars()]


@router.post("/", status_code=201)
async def create_profile(payload: ProfileWrite, db: AsyncSession = Depends(get_db)):
    try:
        rules = ProfileService.validate_rules(payload.rules_config)
    except ProfileConfigError as exc:
        raise HTTPException(422, str(exc)) from exc
    profile = RuleProfile(name=payload.name, rules_config=rules)
    db.add(profile)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Профиль с таким названием уже существует.") from exc
    await db.refresh(profile)
    return serialize(profile)


@router.get("/{profile_id}")
async def get_profile(profile_id: int, db: AsyncSession = Depends(get_db)):
    profile = await db.get(RuleProfile, profile_id)
    if profile is None:
        raise HTTPException(404, "Профиль не найден.")
    return serialize(profile)


@router.put("/{profile_id}")
async def update_profile(profile_id: int, payload: ProfileWrite, db: AsyncSession = Depends(get_db)):
    try:
        rules = ProfileService.validate_rules(payload.rules_config)
    except ProfileConfigError as exc:
        raise HTTPException(422, str(exc)) from exc
    profile = await db.get(RuleProfile, profile_id)
    if profile is None:
        raise HTTPException(404, "Профиль не найден.")
    profile.name, profile.rules_config = payload.name, rules
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Профиль с таким названием уже существует.") from exc
    await db.refresh(profile)
    return serialize(profile)
