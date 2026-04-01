import httpx
from typing import Any

from app.config import settings


class MirosharkService:
    """Client for the MiroShark report-agent chat endpoint."""

    def __init__(self) -> None:
        self.base_url = settings.MIROSHARK_API_URL.rstrip("/")
        self.chat_url = f"{self.base_url}/api/report/chat"

    async def chat(
        self,
        simulation_id: str,
        message: str,
        chat_history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """
        Send a message to the MiroShark report-agent and return its response.

        Args:
            simulation_id: The simulation to query against.
            message: The user's prompt (dynamic).
            chat_history: Prior turns in the conversation, each with 'role' and 'content'.

        Returns:
            The parsed JSON 'data' payload from MiroShark.
        """
        payload = {
            "simulation_id": simulation_id,
            "message": message,
            "chat_history": chat_history or [],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(self.chat_url, json=payload)
            response.raise_for_status()
            body = response.json()

        if not body.get("success"):
            raise RuntimeError(
                f"MiroShark API error: {body.get('error', 'unknown error')}"
            )

        return body["data"]
