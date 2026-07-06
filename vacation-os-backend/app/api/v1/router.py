from fastapi import APIRouter

from app.api.v1 import auth, bookings, chat, units

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(units.router)
api_router.include_router(bookings.router)
api_router.include_router(chat.router)
