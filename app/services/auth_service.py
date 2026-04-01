import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    def hash_password(self, password: str) -> str:
        return pwd_context.hash(password)

    def verify_password(self, plain: str, hashed: str) -> bool:
        return pwd_context.verify(plain, hashed)

    def create_access_token(self, user_id: uuid.UUID) -> str:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        payload: dict[str, Any] = {
            "sub": str(user_id),
            "type": "access",
            "exp": expire,
        }
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    def create_refresh_token(self, user_id: uuid.UUID) -> str:
        expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        payload: dict[str, Any] = {
            "sub": str(user_id),
            "type": "refresh",
            "exp": expire,
        }
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    def _decode_token(self, token: str) -> dict[str, Any] | None:
        try:
            return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except JWTError:
            return None

    async def get_user_from_token(self, token: str, token_type: str = "access") -> User | None:
        payload = self._decode_token(token)
        if payload is None:
            return None
        if payload.get("type") != token_type:
            return None
        user_id_str = payload.get("sub")
        if not user_id_str:
            return None
        try:
            user_id = uuid.UUID(user_id_str)
        except ValueError:
            return None
        result = await self._db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def register(self, email: str, password: str, full_name: str) -> tuple[str, str]:
        existing = await self._db.execute(select(User).where(User.email == email))
        if existing.scalar_one_or_none():
            raise ValueError("Email already registered")

        user = User(
            email=email,
            password_hash=self.hash_password(password),
            full_name=full_name,
        )
        self._db.add(user)
        await self._db.flush()
        await self._db.refresh(user)

        access_token = self.create_access_token(user.id)
        refresh_token = self.create_refresh_token(user.id)
        return access_token, refresh_token

    async def login(self, email: str, password: str) -> tuple[str, str, bool, str]:
        result = await self._db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user is None or not self.verify_password(password, user.password_hash):
            raise ValueError("Invalid email or password")

        access_token = self.create_access_token(user.id)
        refresh_token = self.create_refresh_token(user.id)
        return access_token, refresh_token, user.is_admin, user.full_name

    async def refresh(self, refresh_token: str) -> str:
        user = await self.get_user_from_token(refresh_token, token_type="refresh")
        if user is None:
            raise ValueError("Invalid or expired refresh token")
        return self.create_access_token(user.id)
