"""Everything under /api. Each part checks who is asking; what they may see of a case is up to view_case.py."""

from fastapi import APIRouter

from app.portal import admin_routes, auth, bank_routes, case_routes, library_routes

router = APIRouter()
for part in (auth, case_routes, library_routes, bank_routes, admin_routes):
    router.include_router(part.router)
