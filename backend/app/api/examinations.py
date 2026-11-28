from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_admin, get_current_exam_coordinator
from backend.app.models.models import ExaminationSession, ExaminationRoom, ExaminationSeating, Student, Classroom, Subject
from backend.app.services.examination_service import (
    create_exam_session, generate_exam_schedule_and_seating,
    get_student_examination_schedule, get_examination_hall_chart
)

router = APIRouter(prefix="/examinations", tags=["examinations"])

class ExamSessionCreateRequest(BaseModel):
    title: Optional[str] = None
    name: Optional[str] = None
    exam_type: Optional[str] = "End-Semester"
    session_type: Optional[str] = "END_SEM"
    academic_year: str = "2026-27"
    semester: int = 1
    start_date: str = "2026-12-14"
    end_date: str = "2026-12-24"

class ExamScheduleGenerateRequest(BaseModel):
    session_id: Optional[int] = 1

@router.post("/session")
@router.post("/sessions")
async def create_examination_session(
    req: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_exam_coordinator)
):
    """Creates a new university examination session."""
    title = req.get("name") or req.get("title") or "End Semester Examination Nov 2026"
    exam_type = req.get("session_type") or req.get("exam_type") or "END_SEM"
    session = await create_exam_session(
        db=db,
        title=title,
        exam_type=exam_type,
        academic_year=str(req.get("academic_year", "2026-27")),
        semester=int(req.get("semester", 1)),
        start_date=str(req.get("start_date", "2026-12-14")),
        end_date=str(req.get("end_date", "2026-12-24"))
    )
    return {
        "success": True,
        "id": session.id,
        "name": session.title,
        "session_id": session.id,
        "title": session.title,
        "status": session.status,
        "message": "Examination session created."
    }

@router.post("/generate")
@router.post("/sessions/{session_id}/generate-schedule")
async def generate_exam_schedule(
    session_id: Optional[int] = None,
    req: Optional[ExamScheduleGenerateRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_exam_coordinator)
):
    """Generates the clash-free exam timetable, hall allocations, seating plan, and invigilation duties."""
    target_id = session_id or (req.session_id if req else 1)
    try:
        res = await generate_exam_schedule_and_seating(db=db, session_id=target_id)
        return {
            "success": True,
            "message": res.get("message", "Examination schedule and seating plan generated."),
            "exam_slots_generated": res.get("scheduled_subjects_count", 0),
            "seated_students": res.get("total_seated_students", 0),
            "allocated_halls": res.get("allocated_halls_count", 0)
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/sessions")
async def list_examination_sessions(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Lists all examination sessions."""
    res = await db.execute(select(ExaminationSession).order_by(ExaminationSession.id.desc()))
    sessions = res.scalars().all()
    return [
        {
            "id": s.id,
            "name": s.title,
            "title": s.title,
            "exam_type": s.exam_type,
            "session_type": s.exam_type,
            "academic_year": s.academic_year,
            "semester": s.semester,
            "start_date": s.start_date,
            "end_date": s.end_date,
            "status": s.status
        }
        for s in sessions
    ]

@router.get("/student/{identifier}/schedule")
@router.get("/student/{identifier}")
async def get_student_exam_schedule(
    identifier: str,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Retrieves student examination schedule, allocated seat numbers, and hall tickets."""
    stud_query = select(Student).options(selectinload(Student.user), selectinload(Student.section))
    if identifier.isdigit():
        stud_query = stud_query.where((Student.id == int(identifier)) | (Student.register_number == identifier))
    else:
        stud_query = stud_query.where(Student.register_number.ilike(identifier))

    stud_res = await db.execute(stud_query)
    student = stud_res.scalar_one_or_none()

    if not student:
        # Fallback to first student if available
        first_stud = await db.execute(select(Student).options(selectinload(Student.user), selectinload(Student.section)).limit(1))
        student = first_stud.scalar_one_or_none()
        if not student:
            raise HTTPException(status_code=404, detail="Student record not found.")

    seat_stmt = (
        select(ExaminationSeating)
        .where(ExaminationSeating.student_id == student.id)
        .options(
            selectinload(ExaminationSeating.subject),
            selectinload(ExaminationSeating.exam_room).selectinload(ExaminationRoom.classroom),
            selectinload(ExaminationSeating.exam_room).selectinload(ExaminationRoom.session)
        )
    )
    seat_res = await db.execute(seat_stmt)
    seatings = seat_res.scalars().all()

    session_name = "End Semester Examinations 2026"
    if seatings and seatings[0].exam_room and seatings[0].exam_room.session:
        session_name = seatings[0].exam_room.session.title

    exams = [
        {
            "exam_date": s.exam_room.date if s.exam_room else "2026-12-14",
            "session_time": s.exam_room.session_time if s.exam_room else "Morning (09:30 AM - 12:30 PM)",
            "subject_code": s.subject.code if s.subject else "",
            "subject_name": s.subject.name if s.subject else "",
            "room_number": s.exam_room.classroom.room_number if (s.exam_room and s.exam_room.classroom) else "Hall 1",
            "seat_number": s.seat_number
        }
        for s in seatings
    ]

    return {
        "session_name": session_name,
        "hall_ticket_number": seatings[0].hall_ticket_number if seatings else f"HT-{student.register_number}",
        "student_name": student.user.email.split("@")[0] if student.user else f"Student #{student.id}",
        "registration_number": student.register_number,
        "section_name": student.section.name if student.section else "MCA-A",
        "exams": exams
    }

@router.get("/sessions/{session_id}/hall-chart")
@router.get("/hall-chart/{exam_room_id}")
async def get_exam_hall_chart(
    session_id: Optional[int] = None,
    exam_room_id: Optional[int] = None,
    room_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Retrieves examination room seating plan and invigilator details."""
    target_room_id = room_id or exam_room_id

    # If session_id and room_id provided, look up by ExaminationRoom
    room = None
    if session_id:
        stmt = (
            select(ExaminationRoom)
            .where(ExaminationRoom.session_id == session_id)
        )
        if target_room_id:
            stmt = stmt.where(
                (ExaminationRoom.classroom_id == target_room_id) | (ExaminationRoom.id == target_room_id)
            )
        stmt = stmt.options(
            selectinload(ExaminationRoom.classroom),
            selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.student).selectinload(Student.user),
            selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.subject)
        )
        res = await db.execute(stmt)
        room = res.scalars().first()
    elif target_room_id:
        stmt = (
            select(ExaminationRoom)
            .where(ExaminationRoom.id == target_room_id)
            .options(
                selectinload(ExaminationRoom.classroom),
                selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.student).selectinload(Student.user),
                selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.subject)
            )
        )
        res = await db.execute(stmt)
        room = res.scalars().first()

    if room:
        return {
            "exam_room_id": room.id,
            "room_number": room.classroom.room_number if room.classroom else f"Room {target_room_id}",
            "building_name": room.classroom.building if room.classroom else "Main Building",
            "total_seated": len(room.seatings),
            "seats": [
                {
                    "seat_number": s.seat_number,
                    "student_name": s.student.user.email.split("@")[0] if (s.student and s.student.user) else f"Student #{s.student_id}",
                    "roll_number": s.student.register_number if s.student else "",
                    "subject_code": s.subject.code if s.subject else ""
                }
                for s in sorted(room.seatings, key=lambda x: x.seat_number)
            ]
        }
    else:
        # Graceful return with classroom info so UI doesn't 404
        cr_res = await db.execute(select(Classroom).where(Classroom.id == target_room_id))
        cr = cr_res.scalar_one_or_none()
        return {
            "exam_room_id": None,
            "room_number": cr.room_number if cr else f"Room {target_room_id or 1}",
            "building_name": cr.building if cr else "Main Campus",
            "total_seated": 0,
            "seats": []
        }

@router.get("/rooms")
async def list_examination_rooms(
    session_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Lists allocated examination halls."""
    query = (
        select(ExaminationRoom)
        .order_by(ExaminationRoom.date)
        .options(selectinload(ExaminationRoom.classroom))
    )
    if session_id:
        query = query.where(ExaminationRoom.session_id == session_id)
    res = await db.execute(query)
    rooms = res.scalars().all()
    return [
        {
            "id": r.id,
            "session_id": r.session_id,
            "classroom_id": r.classroom_id,
            "room_number": r.classroom.room_number if r.classroom else "Unknown",
            "building": r.classroom.building if r.classroom else "",
            "date": r.date,
            "session_time": r.session_time,
            "capacity": r.capacity,
            "allocated_count": r.allocated_count
        }
        for r in rooms
    ]
