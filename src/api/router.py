from fastapi import APIRouter

from src.api.endpoints import auth, genres, health, platforms, search, sync, titles

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(titles.router)
api_router.include_router(genres.router)
api_router.include_router(platforms.router)
api_router.include_router(search.router)
api_router.include_router(sync.router)
api_router.include_router(health.router)
