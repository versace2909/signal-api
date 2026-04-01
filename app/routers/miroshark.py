from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.services.configuration_service import ConfigurationService
from app.services.miroshark_service import MirosharkService

router = APIRouter(prefix="/miroshark", tags=["miroshark"])

SIMULATION_ID_KEY = "simulation_id"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    category: str
    selected_date: str
    company: str
    location: str
    chat_history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    response: str
    sources: list[Any] = []
    tool_calls: list[Any] = []


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, db: AsyncSession = Depends(get_db)) -> ChatResponse:
    """
    Forward a chat message to the MiroShark report-agent.

    The `simulation_id` is resolved automatically from the `configurations` table
    (key = `simulation_id`). Update it via `PUT /api/v1/configurations/simulation_id`.

    - **category**: vehicle category (e.g. Toyota Corolla)
    - **company**: rental company (e.g. Bargain Car Rentals)
    - **selected_date**: date of interest (e.g. Christmas)
    - **location**: pickup/drop-off location
    - **chat_history**: optional prior conversation turns
    """
    simulation_id = await ConfigurationService(db).get_value(SIMULATION_ID_KEY)
    if not simulation_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Configuration '{SIMULATION_ID_KEY}' not set. "
                   f"Add it via PUT /api/v1/configurations/{SIMULATION_ID_KEY}",
        )

    message = (
        f"Predict the price trend for the {body.category} "
        f"from {body.company} on {body.selected_date} in {body.location}"
    )

    service = MirosharkService()
    try:
        data = await service.chat(
            simulation_id=simulation_id,
            message=message,
            chat_history=[m.model_dump() for m in body.chat_history],
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        )

    return ChatResponse(
        response=data.get("response", ""),
        sources=data.get("sources", []),
        tool_calls=data.get("tool_calls", []),
    )
