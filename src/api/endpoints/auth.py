from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from src.api.deps import CurrentUser, UserServiceDep
from src.core.security import create_access_token
from src.core.settings import settings
from src.schemas.auth import Token
from src.schemas.user import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, users: UserServiceDep) -> UserRead:
    user = await users.register(payload)
    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], users: UserServiceDep
) -> Token:
    """OAuth2 password flow: send `username` (the email) and `password` as form data."""
    user = await users.authenticate(form.username, form.password)
    return Token(
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get("/me", response_model=UserRead)
async def read_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
