from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_staff, get_current_hod, get_current_admin
from backend.app.models.models import User, AttendanceCorrection, Section, Student
from backend.app.services.attendance_service import (
    create_or_get_class_session, mark_bulk_attendance,
    get_student_attendance_summary, get_section_attendance_report,
    submit_attendance_correction_request, review_attendance_correction
)

router = APIRouter(prefix="/attendance", tags=["attendance"])

class ClassSessionCreateRequest(BaseModel):
    section_id: int
    subject_id: int
    staff_id: int
    date: str
    timeslot_id: int
    topic_taught: Optional[str] = None
    timetable_detail_id: Optional[int] = None

class StudentAttendanceItem(BaseModel):
    student_id: int
    status: str = "Present"  # Present, Absent, Late, OnDuty
    remarks: Optional[str] = None

class BulkAttendanceMarkRequest(BaseModel):
    session_id: int
    records: List[StudentAttendanceItem]

class AttendanceCorrectionRequest(BaseModel):
    record_id: int
    requested_status: str
    reason: str

class CorrectionReviewRequest(BaseModel):
    status: str  # Approved or Rejected
    review_comment: Optional[str] = None


@router.post("/session")
@router.post("/sessions")
async def create_class_session(
    req: ClassSessionCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Initializes or retrieves a class session for taking attendance."""
    session = await create_or_get_class_session(
        db=db,
        section_id=req.section_id,
        subject_id=req.subject_id,
        staff_id=req.staff_id,
        date=req.date,
        timeslot_id=req.timeslot_id,
        topic_taught=req.topic_taught,
        timetable_detail_id=req.timetable_detail_id
    )
    return {
        "session_id": session.id,
        "date": session.date,
        "section_id": session.section_id,
        "subject_id": session.subject_id,
        "topic_taught": session.topic_taught
    }


@router.post("/mark")
@router.post("/mark-bulk")
async def mark_attendance(
    req: BulkAttendanceMarkRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Marks bulk student attendance for a class session."""
    try:
        return await mark_bulk_attendance(
            db=db,
            session_id=req.session_id,
            records=[r.model_dump() for r in req.records],
            marked_by_user_id=current_user.id
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/shortages")
async def get_all_attendance_shortages(
    threshold: float = 75.0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Scans all sections and returns students falling below the specified attendance threshold."""
    stmt = select(Section).options(selectinload(Section.students).selectinload(Student.user))
    res = await db.execute(stmt)
    sections = res.scalars().all()

    shortages = []
    for sec in sections:
        for stud in sec.students:
            try:
                summary = await get_student_attendance_summary(db, stud.id)
                if summary["overall_percentage"] < threshold:
                    shortages.append({
                        "student_name": stud.user.email.split("@")[0] if stud.user else f"Student #{stud.id}",
                        "roll_number": stud.register_number,
                        "section_name": sec.name,
                        "subject_name": "Aggregate",
                        "subject_code": "ALL",
                        "attended_classes": summary["attended_sessions"],
                        "total_classes": summary["total_sessions"],
                        "attendance_percentage": summary["overall_percentage"]
                    })
            except Exception:
                pass
    return {"threshold": threshold, "count": len(shortages), "shortages": shortages}


@router.get("/student/{student_id}")
@router.get("/student/{student_id}/summary")
async def get_student_attendance(
    student_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Returns student attendance summary, subject breakdown, and shortage warnings (< 75%)."""
    try:
        return await get_student_attendance_summary(db, student_id=student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/section/{section_id}")
@router.get("/section/{section_id}/report")
async def get_section_attendance(
    section_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Returns section-wide attendance report and students with shortage (< 75%)."""
    try:
        return await get_section_attendance_report(db, section_id=section_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/correction")
@router.post("/corrections")
async def submit_correction(
    req: AttendanceCorrectionRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Allows a student to request a correction on their attendance record."""
    student_id = getattr(current_user, "student_profile", None)
    stud_id = student_id.id if student_id else 1
    try:
        correction = await submit_attendance_correction_request(
            db=db,
            student_id=stud_id,
            record_id=req.record_id,
            requested_status=req.requested_status,
            reason=req.reason
        )
        return {
            "success": True,
            "correction_id": correction.id,
            "status": correction.status,
            "message": "Correction request submitted successfully."
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/corrections")
async def list_pending_corrections(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Lists attendance corrections for faculty / HOD review."""
    res = await db.execute(select(AttendanceCorrection).order_by(AttendanceCorrection.id.desc()))
    corrections = res.scalars().all()
    return [
        {
            "id": c.id,
            "record_id": c.record_id,
            "student_id": c.requested_by_student_id,
            "previous_status": c.previous_status,
            "requested_status": c.requested_status,
            "reason": c.reason,
            "status": c.status,
            "created_at": str(c.created_at)
        }
        for c in corrections
    ]


@router.post("/correction/{correction_id}/review")
@router.post("/corrections/{correction_id}/review")
async def review_correction(
    correction_id: int,
    req: CorrectionReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Reviews and updates an attendance correction request."""
    try:
        correction = await review_attendance_correction(
            db=db,
            correction_id=correction_id,
            reviewer_user_id=current_user.id,
            status_decision=req.status,
            review_comment=req.review_comment
        )
        return {
            "success": True,
            "correction_id": correction.id,
            "new_status": correction.status,
            "message": f"Correction request marked as {req.status}."
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
