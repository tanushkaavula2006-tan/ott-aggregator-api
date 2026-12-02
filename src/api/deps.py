"""Shared FastAPI dependencies: DB session, services, and auth guards."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.security import decode_access_token
from src.core.settings import settings
from src.models.user import User
from src.services.catalog_service import CatalogService
from src.services.search_service import SearchService
from src.services.sync_service import SyncService
from src.services.user_service import UserService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")

DbSession = Annotated[AsyncSession, Depends(get_db)]


def get_user_service(session: DbSession) -> UserService:
    return UserService(session)


def get_catalog_service(session: DbSession) -> CatalogService:
    return CatalogService(session)


def get_search_service(session: DbSession) -> SearchService:
    return SearchService(session)


def get_sync_service(session: DbSession) -> SyncService:
    return SyncService(session)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]
CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]
SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]
SyncServiceDep = Annotated[SyncService, Depends(get_sync_service)]

_credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], users: UserServiceDep
) -> User:
    subject = decode_access_token(token)
    if subject is None or not subject.isdigit():
        raise _credentials_exception
    user = await users.get_by_id(int(subject))
    if user is None or not user.is_active:
        raise _credentials_exception
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required"
        )
    return user


AdminUser = Annotated[User, Depends(get_current_admin)]
