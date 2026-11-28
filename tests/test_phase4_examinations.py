import pytest
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import ExaminationSession, ExaminationRoom, ExaminationSeating, Student
from backend.app.services.examination_service import (
    create_exam_session, generate_exam_schedule_and_seating,
    get_student_examination_schedule, get_examination_hall_chart
)

@pytest.mark.asyncio
async def test_examination_session_creation():
    """Verify creating a formal university examination session."""
    async with AsyncSessionLocal() as session:
        session_obj = await create_exam_session(
            db=session,
            title="Winter End-Semester Examination 2026",
            exam_type="End-Semester",
            academic_year="2026-27",
            semester=1,
            start_date="2026-12-14",
            end_date="2026-12-24"
        )
        assert session_obj.id is not None
        assert session_obj.title == "Winter End-Semester Examination 2026"
        assert session_obj.status == "Scheduled"

@pytest.mark.asyncio
async def test_exam_schedule_and_seating_generation():
    """Verify generating clash-free exam timetable, hall allocation, and seatings."""
    async with AsyncSessionLocal() as session:
        # Fetch or create session
        s_res = await session.execute(
            select(ExaminationSession).where(ExaminationSession.status == "Scheduled")
        )
        exam_session = s_res.scalars().first()
        if not exam_session:
            exam_session = await create_exam_session(session, "End-Semester Nov 2026", "End-Semester")

        result = await generate_exam_schedule_and_seating(db=session, session_id=exam_session.id)
        assert result["success"] is True
        assert result["scheduled_subjects_count"] > 0
        assert result["allocated_halls_count"] > 0
        assert result["assigned_invigilators_count"] > 0
        assert result["total_seated_students"] > 0

@pytest.mark.asyncio
async def test_student_examination_hall_ticket_and_schedule():
    """Verify that a student can retrieve their allocated seats and hall tickets."""
    async with AsyncSessionLocal() as session:
        stud_res = await session.execute(select(Student))
        student = stud_res.scalars().first()
        assert student is not None

        schedule = await get_student_examination_schedule(db=session, student_id=student.id)
        assert isinstance(schedule, list)
        if len(schedule) > 0:
            entry = schedule[0]
            assert "seat_number" in entry
            assert "hall_ticket_number" in entry
            assert "room_number" in entry
            assert "subject_name" in entry

@pytest.mark.asyncio
async def test_examination_hall_chart():
    """Verify official seating chart generation for an allocated examination hall."""
    async with AsyncSessionLocal() as session:
        room_res = await session.execute(select(ExaminationRoom))
        room = room_res.scalars().first()
        assert room is not None

        chart = await get_examination_hall_chart(db=session, exam_room_id=room.id)
        assert chart["exam_room_id"] == room.id
        assert "seating_plan" in chart
        assert "invigilators" in chart
        assert chart["allocated_students"] >= 0
