from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.configuration import Configuration


class ConfigurationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, key: str) -> Configuration | None:
        result = await self.db.execute(select(Configuration).where(Configuration.key == key))
        return result.scalar_one_or_none()

    async def get_value(self, key: str) -> str | None:
        config = await self.get(key)
        return config.value if config else None

    async def list_all(self) -> list[Configuration]:
        result = await self.db.execute(select(Configuration).order_by(Configuration.key))
        return list(result.scalars().all())

    async def upsert(self, key: str, value: str, description: str | None = None) -> Configuration:
        config = await self.get(key)
        if config:
            config.value = value
            if description is not None:
                config.description = description
        else:
            config = Configuration(key=key, value=value, description=description)
            self.db.add(config)
        await self.db.flush()
        await self.db.refresh(config)
        return config

    async def delete(self, key: str) -> bool:
        config = await self.get(key)
        if not config:
            return False
        await self.db.delete(config)
        await self.db.flush()
        return True
