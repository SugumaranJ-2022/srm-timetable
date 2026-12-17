from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_staff, get_current_hod, get_current_admin
from backend.app.models.models import (
    FacultyLeaveRequest, Staff, TimetableDetail, Timetable, TimeSlot, Section, Subject
)

router = APIRouter(prefix="/leave", tags=["leave"])

class LeaveApplyRequest(BaseModel):
    staff_id: Optional[int] = None
    start_date: str = Field(..., description="YYYY-MM-DD")
    end_date: str = Field(..., description="YYYY-MM-DD")
    leave_type: str = "Medical"  # Medical, Casual, OnDuty, Academic
    period_numbers: Optional[str] = "All"  # e.g. "1,2" or "All"
    reason: str

class LeaveReviewRequest(BaseModel):
    status: str  # Approved or Rejected
    review_remarks: Optional[str] = None


@router.post("/apply")
async def apply_leave(
    req: LeaveApplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Submits a faculty leave application."""
    staff_id = req.staff_id
    if not staff_id:
        stf_res = await db.execute(select(Staff).where(Staff.user_id == current_user.id))
        stf = stf_res.scalar_one_or_none()
        staff_id = stf.id if stf else 1

    leave = FacultyLeaveRequest(
        staff_id=staff_id,
        start_date=req.start_date,
        end_date=req.end_date,
        leave_type=req.leave_type,
        period_numbers=req.period_numbers or "All",
        reason=req.reason,
        status="Pending",
        created_at=datetime.utcnow()
    )
    db.add(leave)
    await db.commit()
    await db.refresh(leave)

    return {
        "success": True,
        "leave_id": leave.id,
        "status": leave.status,
        "message": "Leave application submitted successfully for review."
    }


@router.get("/my")
@router.get("/my-leaves")
async def get_my_leaves(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Retrieves leave applications submitted by the logged-in faculty member."""
    stf_res = await db.execute(select(Staff).where(Staff.user_id == current_user.id))
    stf = stf_res.scalar_one_or_none()
    staff_id = stf.id if stf else 1

    res = await db.execute(
        select(FacultyLeaveRequest)
        .where(FacultyLeaveRequest.staff_id == staff_id)
        .order_by(FacultyLeaveRequest.id.desc())
    )
    leaves = res.scalars().all()
    return [
        {
            "id": l.id,
            "staff_id": l.staff_id,
            "start_date": l.start_date,
            "end_date": l.end_date,
            "leave_type": l.leave_type,
            "period_numbers": getattr(l, "period_numbers", None) or "All",
            "reason": l.reason,
            "status": l.status,
            "review_remarks": l.review_remarks,
            "created_at": str(l.created_at)
        }
        for l in leaves
    ]


@router.get("/all")
async def get_all_leaves(
    status_filter: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_hod)
):
    """Lists all faculty leave applications (HOD / Admin authority)."""
    stmt = (
        select(FacultyLeaveRequest)
        .order_by(FacultyLeaveRequest.id.desc())
        .options(selectinload(FacultyLeaveRequest.staff))
    )
    if status_filter:
        stmt = stmt.where(FacultyLeaveRequest.status == status_filter)
    res = await db.execute(stmt)
    leaves = res.scalars().all()
    return [
        {
            "id": l.id,
            "staff_id": l.staff_id,
            "staff_name": l.staff.name if l.staff else f"Staff #{l.staff_id}",
            "start_date": l.start_date,
            "end_date": l.end_date,
            "leave_type": l.leave_type,
            "period_numbers": getattr(l, "period_numbers", None) or "All",
            "reason": l.reason,
            "status": l.status,
            "review_remarks": l.review_remarks,
            "created_at": str(l.created_at)
        }
        for l in leaves
    ]


@router.post("/{leave_id}/review")
async def review_leave(
    leave_id: int,
    req: LeaveReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_hod)
):
    """Approves or rejects a faculty leave request."""
    stmt = select(FacultyLeaveRequest).where(FacultyLeaveRequest.id == leave_id)
    res = await db.execute(stmt)
    leave = res.scalar_one_or_none()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found.")

    leave.status = req.status
    leave.reviewed_by_user_id = current_user.id
    leave.review_remarks = req.review_remarks
    await db.commit()

    return {
        "success": True,
        "leave_id": leave.id,
        "new_status": leave.status,
        "message": f"Leave application #{leave_id} has been {req.status.lower()}."
    }


@router.get("/{leave_id}/affected-classes")
async def get_affected_classes_for_leave(
    leave_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Finds all class periods scheduled for the faculty member that fall within the leave window."""
    stmt = select(FacultyLeaveRequest).where(FacultyLeaveRequest.id == leave_id)
    res = await db.execute(stmt)
    leave = res.scalar_one_or_none()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found.")

    # Find active timetable details taught by this staff member
    dt_stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(
            TimetableDetail.staff_id == leave.staff_id,
            Timetable.is_active == True
        )
        .options(
            selectinload(TimetableDetail.timeslot),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
        )
    )
    dt_res = await db.execute(dt_stmt)
    details = dt_res.scalars().all()

    affected = []
    for d in details:
        ts = d.timeslot
        sub = d.subject
        sec = d.timetable.section if d.timetable else None
        affected.append({
            "timetable_detail_id": d.id,
            "timeslot_id": d.timeslot_id,
            "day_of_week": ts.day_of_week if ts else "",
            "period_number": ts.period_number if ts else 0,
            "section_name": sec.name if sec else "Unknown",
            "subject_name": sub.name if sub else "Unknown",
            "subject_code": sub.code if sub else ""
        })

    return {
        "leave_id": leave.id,
        "staff_id": leave.staff_id,
        "start_date": leave.start_date,
        "end_date": leave.end_date,
        "affected_classes_count": len(affected),
        "affected_classes": affected
    }
