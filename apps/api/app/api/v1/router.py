
from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    automations,
    comments,
    knowledge,
    workspaces,
    youtube,
)


api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(automations.router)
api_router.include_router(knowledge.router)
api_router.include_router(workspaces.router)
api_router.include_router(youtube.router)
api_router.include_router(comments.router)
