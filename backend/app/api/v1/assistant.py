"""HelioWise API - AI Copilot & Solar Assistant"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.services.assistant_service import AICopilotService
from backend.app.schemas.intelligence_upgrade import AssistantChatRequest

router = APIRouter(prefix="/assistant", tags=["AI Copilot"])


@router.post("/chat")
async def chat_with_copilot(payload: AssistantChatRequest, db: Session = Depends(get_db)):
    """Processes user queries about generation, weather, anomalies, financials, and battery dispatch."""
    inst = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{payload.installation_id}' not found")

    response = await AICopilotService.process_user_query(
        db=db,
        installation_id=payload.installation_id,
        user_message=payload.message,
    )
    return response


@router.get("/history/{installation_id}")
def get_chat_history(installation_id: str, limit: int = 20, db: Session = Depends(get_db)):
    """Retrieves conversation history for the given installation."""
    return AICopilotService.get_chat_history(db, installation_id, limit=limit)
