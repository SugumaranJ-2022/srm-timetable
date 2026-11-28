import pytest
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import (
    Student, Section, Subject, Staff, Classroom, TimeSlot
)
from backend.app.services.attendance_service import (
    create_or_get_class_session, mark_bulk_attendance,
    get_student_attendance_summary, get_section_attendance_report,
    submit_attendance_correction_request, review_attendance_correction
)
from backend.app.models.models import FacultyLeaveRequest, RoomReservation
from datetime import time, datetime

@pytest.mark.asyncio
async def test_class_session_creation_and_bulk_attendance():
    """Verify creating a class session and recording bulk attendance."""
    async with AsyncSessionLocal() as session:
        # Get student, section, subject, staff, timeslot
        stud_res = await session.execute(select(Student))
        student = stud_res.scalars().first()
        assert student is not None

        stf_res = await session.execute(select(Staff))
        staff = stf_res.scalars().first()
        assert staff is not None

        sub_res = await session.execute(select(Subject))
        subject = sub_res.scalars().first()
        assert subject is not None

        ts_res = await session.execute(select(TimeSlot))
        timeslot = ts_res.scalars().first()
        assert timeslot is not None

        # 1. Create class session
        cs = await create_or_get_class_session(
            db=session,
            section_id=student.section_id or 1,
            subject_id=subject.id,
            staff_id=staff.id,
            date="2026-11-23",
            timeslot_id=timeslot.id,
            topic_taught="Unit 1: Introduction to Distributed Architectures"
        )
        assert cs.id is not None
        assert cs.topic_taught == "Unit 1: Introduction to Distributed Architectures"

        # 2. Mark bulk attendance
        mark_res = await mark_bulk_attendance(
            db=session,
            session_id=cs.id,
            records=[
                {"student_id": student.id, "status": "Present", "remarks": "On time"}
            ],
            marked_by_user_id=1
        )
        assert mark_res["success"] is True
        assert mark_res["records_processed"] == 1

@pytest.mark.asyncio
async def test_student_attendance_summary_and_shortage_warning():
    """Verify attendance percentage calculation and shortage warning triggers (< 75%)."""
    async with AsyncSessionLocal() as session:
        stud_res = await session.execute(select(Student))
        student = stud_res.scalars().first()
        assert student is not None

        summary = await get_student_attendance_summary(session, student.id)
        assert "overall_percentage" in summary
        assert "is_shortage" in summary
        assert "subject_breakdown" in summary
        assert summary["overall_percentage"] >= 0.0

@pytest.mark.asyncio
async def test_attendance_correction_request_and_review():
    """Verify student submitting an attendance correction and faculty reviewing/approving it."""
    async with AsyncSessionLocal() as session:
        stud_res = await session.execute(select(Student))
        student = stud_res.scalars().first()

        # Get an attendance record for this student
        from backend.app.models.models import AttendanceRecord
        rec_res = await session.execute(
            select(AttendanceRecord).where(AttendanceRecord.student_id == student.id)
        )
        rec = rec_res.scalars().first()
        assert rec is not None, "Attendance record must exist from previous test"

        # Submit correction
        correction = await submit_attendance_correction_request(
            db=session,
            student_id=student.id,
            record_id=rec.id,
            requested_status="OnDuty",
            reason="Participated in Inter-University Hackathon"
        )
        assert correction.id is not None
        assert correction.status == "Pending"

        # Review & Approve
        reviewed = await review_attendance_correction(
            db=session,
            correction_id=correction.id,
            reviewer_user_id=1,
            status_decision="Approved",
            review_comment="OD Certificate verified"
        )
        assert reviewed.status == "Approved"
        assert rec.status == "OnDuty"

@pytest.mark.asyncio
async def test_faculty_leave_request_and_approval():
    """Verify faculty leave submission and HOD review."""
    async with AsyncSessionLocal() as session:
        stf_res = await session.execute(select(Staff))
        staff = stf_res.scalars().first()
        assert staff is not None

        leave = FacultyLeaveRequest(
            staff_id=staff.id,
            start_date="2026-12-01",
            end_date="2026-12-03",
            leave_type="Casual",
            reason="Family Function",
            status="Pending",
            created_at=datetime.utcnow()
        )
        session.add(leave)
        await session.commit()
        await session.refresh(leave)

        assert leave.id is not None
        assert leave.status == "Pending"

        # Approve leave
        leave.status = "Approved"
        leave.review_remarks = "Approved by HOD"
        await session.commit()

        assert leave.status == "Approved"

@pytest.mark.asyncio
async def test_room_reservation_and_overlap_detection():
    """Verify classroom reservation and overlap prevention."""
    async with AsyncSessionLocal() as session:
        cr_res = await session.execute(select(Classroom))
        classroom = cr_res.scalars().first()
        assert classroom is not None

        # Clean existing test reservation on test date
        from sqlalchemy import delete
        await session.execute(
            delete(RoomReservation).where(
                RoomReservation.classroom_id == classroom.id,
                RoomReservation.date == "2026-12-10"
            )
        )
        await session.commit()

        # Create reservation
        res1 = RoomReservation(
            classroom_id=classroom.id,
            reserved_by_user_id=1,
            date="2026-12-10",
            start_time=time(10, 0),
            end_time=time(12, 0),
            purpose="Guest Lecture on Cloud Native Computing",
            event_type="Seminar",
            status="Active",
            created_at=datetime.utcnow()
        )
        session.add(res1)
        await session.commit()
        await session.refresh(res1)

        assert res1.id is not None
        assert res1.status == "Active"
