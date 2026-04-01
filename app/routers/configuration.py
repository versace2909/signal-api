from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.services.configuration_service import ConfigurationService

router = APIRouter(prefix="/configurations", tags=["configurations"])


class ConfigurationResponse(BaseModel):
    key: str
    value: str
    description: str | None = None


class UpsertRequest(BaseModel):
    value: str
    description: str | None = None


@router.get("", response_model=list[ConfigurationResponse])
async def list_configurations(db: AsyncSession = Depends(get_db)):
    """List all configuration entries."""
    service = ConfigurationService(db)
    configs = await service.list_all()
    return [ConfigurationResponse(key=c.key, value=c.value, description=c.description) for c in configs]


@router.get("/{key}", response_model=ConfigurationResponse)
async def get_configuration(key: str, db: AsyncSession = Depends(get_db)):
    """Get a single configuration by key."""
    service = ConfigurationService(db)
    config = await service.get(key)
    if not config:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Configuration '{key}' not found")
    return ConfigurationResponse(key=config.key, value=config.value, description=config.description)


@router.put("/{key}", response_model=ConfigurationResponse)
async def upsert_configuration(key: str, body: UpsertRequest, db: AsyncSession = Depends(get_db)):
    """Create or update a configuration entry."""
    service = ConfigurationService(db)
    config = await service.upsert(key=key, value=body.value, description=body.description)
    return ConfigurationResponse(key=config.key, value=config.value, description=config.description)


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_configuration(key: str, db: AsyncSession = Depends(get_db)):
    """Delete a configuration entry."""
    service = ConfigurationService(db)
    deleted = await service.delete(key)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Configuration '{key}' not found")
