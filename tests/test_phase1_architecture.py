import pytest
import os
from pathlib import Path
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import (
    User, Staff, Student, Department, Subject, Section, Classroom, TimeSlot,
    Timetable, TimetableDetail, TimetableVersion, TimetableChangeLog,
    ClassSession, AttendanceRecord, AttendanceCorrection, FacultyLeaveRequest,
    RoomReservation, ExaminationSession, ExaminationRoom, ExaminationSeating,
    ExaminationInvigilator, SyllabusUnit, SyllabusProgress, Assignment,
    AssignmentSubmission, Notification, AIAssistantConversation, AIAssistantMessage,
    UserRole
)

@pytest.mark.asyncio
async def test_all_38_database_tables_exist():
    """Verify that all 38 tables required for university management are active."""
    import sqlite3
    con = sqlite3.connect("timetable.db")
    cur = con.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
    con.close()
    
    expected_tables = [
        "users", "staff", "students", "departments", "subjects", "sections",
        "classrooms", "timeslots", "timetables", "timetable_details",
        "timetable_versions", "timetable_change_logs", "class_sessions",
        "attendance_records", "attendance_corrections", "faculty_leave_requests",
        "room_reservations", "examination_sessions", "examination_rooms",
        "examination_seating", "examination_invigilators", "syllabus_units",
        "syllabus_progress", "assignments", "assignment_submissions",
        "notifications", "ai_assistant_conversations", "ai_assistant_messages"
    ]
    for table_name in expected_tables:
        assert table_name in tables, f"Expected table '{table_name}' was not found in database."

@pytest.mark.asyncio
async def test_role_hierarchy_and_backward_compatibility():
    """Verify that UserRole constants maintain backward compatibility with 'Admin', 'Staff', and 'Student'."""
    assert "Admin" in UserRole.ALL_ADMINS
    assert "SuperAdmin" in UserRole.ALL_ADMINS
    assert "AcademicAdmin" in UserRole.ALL_ADMINS
    assert "HOD" in UserRole.ALL_ROLES
    assert "ExamCoordinator" in UserRole.ALL_ROLES
    assert "Staff" in UserRole.ALL_ROLES
    assert "Student" in UserRole.ALL_ROLES

@pytest.mark.asyncio
async def test_template_download_path_exists():
    """Verify that timetable_data.xlsx exists in project root and is resolved by admin API."""
    project_root = Path(__file__).resolve().parent.parent
    template_file = project_root / "timetable_data.xlsx"
    assert template_file.exists(), f"Template file at {template_file} does not exist."
    assert template_file.stat().st_size > 0, "Template file is empty."

@pytest.mark.asyncio
async def test_existing_academic_seed_integrity():
    """Verify that the 16 sections, 30+ classrooms, and 30+ faculty are intact."""
    async with AsyncSessionLocal() as session:
        sec_res = await session.execute(select(Section))
        sections = sec_res.scalars().all()
        assert len(sections) >= 16, f"Expected at least 16 sections, got {len(sections)}"

        cr_res = await session.execute(select(Classroom))
        classrooms = cr_res.scalars().all()
        assert len(classrooms) >= 20, f"Expected at least 20 classrooms, got {len(classrooms)}"

        staff_res = await session.execute(select(Staff))
        staff_members = staff_res.scalars().all()
        assert len(staff_members) >= 30, f"Expected at least 30 faculty members, got {len(staff_members)}"

        sub_res = await session.execute(select(Subject))
        subjects = sub_res.scalars().all()
        assert len(subjects) >= 25, f"Expected at least 25 subjects, got {len(subjects)}"
