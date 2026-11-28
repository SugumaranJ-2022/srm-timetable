from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user
from backend.app.models.models import AIAssistantConversation, AIAssistantMessage, User
from backend.app.services.ai_assistant_service import process_ai_assistant_query

router = APIRouter(tags=["ai-assistant"])

class AIChatRequest(BaseModel):
    conversation_id: Optional[int] = None
    message: str

class AIChatResponse(BaseModel):
    conversation_id: int
    message_id: int
    sender: str
    content: str
    reply: Optional[str] = None
    tool_executed: Optional[str] = None
    tool_called: Optional[str] = None

@router.post("/ai/chat", response_model=AIChatResponse)
@router.post("/ai-assistant/chat", response_model=AIChatResponse)
async def chat_with_assistant(
    req: AIChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Processes conversational questions, executes authorized academic database tools, and returns grounded answers."""
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    return await process_ai_assistant_query(
        db=db,
        user=current_user,
        conversation_id=req.conversation_id,
        query_text=req.message
    )

@router.get("/ai/conversations")
@router.get("/ai-assistant/conversations")
async def list_conversations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Lists recent AI Assistant conversations for the authenticated user."""
    stmt = (
        select(AIAssistantConversation)
        .where(AIAssistantConversation.user_id == current_user.id)
        .order_by(AIAssistantConversation.updated_at.desc())
        .limit(20)
    )
    res = await db.execute(stmt)
    convs = res.scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "created_at": str(c.created_at),
            "updated_at": str(c.updated_at)
        }
        for c in convs
    ]

@router.get("/ai/conversations/{conversation_id}/messages")
@router.get("/ai-assistant/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Retrieves full conversation history."""
    stmt = (
        select(AIAssistantMessage)
        .join(AIAssistantConversation, AIAssistantMessage.conversation_id == AIAssistantConversation.id)
        .where(
            AIAssistantMessage.conversation_id == conversation_id,
            AIAssistantConversation.user_id == current_user.id
        )
        .order_by(AIAssistantMessage.created_at)
    )
    res = await db.execute(stmt)
    messages = res.scalars().all()
    return [
        {
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "tool_calls": m.tool_calls,
            "created_at": str(m.created_at)
        }
        for m in messages
    ]
