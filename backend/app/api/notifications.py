from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from sqlalchemy import func
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_admin
from backend.app.models.models import Notification, User

router = APIRouter(prefix="/notifications", tags=["notifications"])

class BroadcastNotificationRequest(BaseModel):
    title: str
    message: str
    category: str = "TIMETABLE"  # TIMETABLE, ATTENDANCE, LEAVE, EXAM, ASSIGNMENT, SECURITY
    target_role: Optional[str] = "All"  # All, Staff, Student, Admin
    link: Optional[str] = None

@router.get("")
async def get_my_notifications(
    unread_only: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Retrieves notifications and unread alert count for the current user."""
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read == False)
    stmt = stmt.order_by(Notification.id.desc()).limit(50)

    res = await db.execute(stmt)
    notifications = res.scalars().all()

    count_stmt = select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.is_read == False
    )
    count_res = await db.execute(count_stmt)
    unread_count = len(count_res.scalars().all())

    items = [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "is_read": n.is_read,
            "link": n.link,
            "created_at": str(n.created_at)
        }
        for n in notifications
    ]
    return items

@router.get("/unread-count")
async def get_unread_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Returns count of unread notifications for current user."""
    stmt = select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.is_read == False
    )
    res = await db.execute(stmt)
    unread = res.scalars().all()
    return {"unread_count": len(unread)}

@router.post("/mark-read/{notification_id}")
async def mark_notification_read(
    notification_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Marks a single notification as read."""
    stmt = select(Notification).where(Notification.id == notification_id, Notification.user_id == current_user.id)
    res = await db.execute(stmt)
    n = res.scalar_one_or_none()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    await db.commit()
    return {"success": True, "notification_id": notification_id, "is_read": True}

@router.post("/mark-all-read")
async def mark_all_notifications_read(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Marks all notifications as read for current user."""
    stmt = select(Notification).where(Notification.user_id == current_user.id, Notification.is_read == False)
    res = await db.execute(stmt)
    unread = res.scalars().all()
    for n in unread:
        n.is_read = True
    await db.commit()
    return {"success": True, "marked_count": len(unread)}

@router.post("/broadcast")
async def create_broadcast_notification(
    req: BroadcastNotificationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    """Dispatches a notification to all targeted university users (Admin only)."""
    query = select(User).where(User.is_active == True)
    role_filter = (req.target_role or "All").strip()
    if role_filter and role_filter.lower() != "all":
        query = query.where(func.lower(User.role) == role_filter.lower())

    users_res = await db.execute(query)
    target_users = users_res.scalars().all()

    dispatched = 0
    for u in target_users:
        notif = Notification(
            user_id=u.id,
            title=req.title,
            message=req.message,
            category=req.category,
            link=req.link,
            is_read=False,
            created_at=datetime.utcnow()
        )
        db.add(notif)
        dispatched += 1

    await db.commit()
    return {
        "success": True,
        "dispatched_count": dispatched,
        "message": f"Broadcast delivered to {dispatched} users."
    }
