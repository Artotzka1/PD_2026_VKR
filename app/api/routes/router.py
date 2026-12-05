from fastapi import APIRouter

from app.api.routes.v1 import jobs, reports, profiles

api_router = APIRouter()
api_router.include_router(jobs.router, prefix="/jobs", tags=["Jobs"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
api_router.include_router(profiles.router, prefix="/profiles", tags=["Profiles"])
