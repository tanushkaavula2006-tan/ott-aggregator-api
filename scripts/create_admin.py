"""Create (or promote) an admin user.

Usage: python -m scripts.create_admin admin@example.com 'StrongPass123'
"""

import asyncio
import sys

from src.core.database import SessionFactory, engine
from src.schemas.user import UserCreate
from src.services.user_service import UserService


async def main(email: str, password: str) -> None:
    async with SessionFactory() as session:
        users = UserService(session)
        existing = await users.get_by_email(email)
        if existing:
            existing.is_admin = True
            await session.commit()
            print(f"Promoted existing user {email} to admin")
        else:
            await users.register(UserCreate(email=email, password=password), is_admin=True)
            print(f"Created admin {email}")
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m scripts.create_admin <email> <password>")
    asyncio.run(main(sys.argv[1], sys.argv[2]))
