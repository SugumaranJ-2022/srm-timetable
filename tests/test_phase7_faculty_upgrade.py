import pytest
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import (
    Faculty, Department, AcademicProgram, Section, Staff, Student, Classroom
)
from backend.app.api.hierarchy import (
    get_hierarchy_summary, get_hierarchy_tree, list_sections, list_programs, list_departments
)
from backend.app.api.admin import get_admin_stats
from backend.app.api.analytics import get_dashboard_metrics


@pytest.mark.asyncio
async def test_hierarchy_summary_counts():
    """Verify that summary dynamically returns 1 Faculty, 2 Depts, 6 Programs, 22 Sections."""
    async with AsyncSessionLocal() as session:
        summary = await get_hierarchy_summary(db=session, current_user=None)
        
        assert summary.faculties_count == 1, f"Expected 1 faculty, got {summary.faculties_count}"
        assert summary.departments_count == 2, f"Expected 2 departments, got {summary.departments_count}"
        assert summary.programs_count == 6, f"Expected 6 programs, got {summary.programs_count}"
        assert summary.sections_count == 22, f"Expected 22 sections, got {summary.sections_count}"

        # Department breakdown verification
        dept_breakdown = {d["department_name"]: d for d in summary.department_breakdown}
        assert "Department of Computer Applications" in dept_breakdown
        assert "Department of Computer Science" in dept_breakdown

        ca_dept = dept_breakdown["Department of Computer Applications"]
        assert ca_dept["programs_count"] == 4, f"Expected 4 CA programs, got {ca_dept['programs_count']}"
        assert ca_dept["sections_count"] == 16, f"Expected 16 CA sections, got {ca_dept['sections_count']}"

        cs_dept = dept_breakdown["Department of Computer Science"]
        assert cs_dept["programs_count"] == 2, f"Expected 2 CS programs, got {cs_dept['programs_count']}"
        assert cs_dept["sections_count"] == 6, f"Expected 6 CS sections, got {cs_dept['sections_count']}"


@pytest.mark.asyncio
async def test_hierarchy_tree_structure():
    """Verify the full nested tree: Faculty -> Departments -> Programs -> Sections."""
    async with AsyncSessionLocal() as session:
        tree = await get_hierarchy_tree(db=session, current_user=None)
        
        assert len(tree.faculties) == 1
        faculty = tree.faculties[0]
        assert faculty.code == "FSH"
        assert faculty.name == "Faculty of Science and Humanities"
        assert faculty.departments_count == 2
        assert faculty.programs_count == 6
        assert faculty.sections_count == 22

        depts_by_name = {d.name: d for d in faculty.departments}
        assert "Department of Computer Applications" in depts_by_name
        assert "Department of Computer Science" in depts_by_name

        ca_dept = depts_by_name["Department of Computer Applications"]
        assert len(ca_dept.programs) == 4
        assert ca_dept.sections_count == 16

        cs_dept = depts_by_name["Department of Computer Science"]
        assert len(cs_dept.programs) == 2
        assert cs_dept.sections_count == 6

        # Check section detail enrichment (classroom and advisor)
        for prog in ca_dept.programs:
            for sec in prog.sections:
                assert sec.id is not None
                assert sec.name is not None
                assert sec.classroom_number is not None
                assert sec.class_advisor_name is not None


@pytest.mark.asyncio
async def test_admin_stats_multi_department():
    """Verify admin stats endpoint produces accurate dynamic section breakdown."""
    async with AsyncSessionLocal() as session:
        stats = await get_admin_stats(db=session, current_user=None)
        
        assert stats["total_faculties"] == 1
        assert stats["total_departments"] == 2
        assert stats["total_programs"] == 6
        assert stats["total_sections"] == 22
        assert stats["total_staff"] >= 30
        assert stats["total_classrooms"] >= 30

        assert stats["sections_by_department"]["Department of Computer Applications"] == 16
        assert stats["sections_by_department"]["Department of Computer Science"] == 6

        assert stats["sections_by_program"]["MCA – Computer Application"] == 7
        assert stats["sections_by_program"]["MCA – Computer Application with Gen AI"] == 3
        assert stats["sections_by_program"]["BCA – Computer Application"] == 3
        assert stats["sections_by_program"]["BCA – Computer Application with Gen AI"] == 3
        assert stats["sections_by_program"]["M.Sc – Computer Science"] == 3
        assert stats["sections_by_program"]["M.Sc – AIDS"] == 3


@pytest.mark.asyncio
async def test_filtered_section_queries():
    """Verify filtering sections by department and program."""
    async with AsyncSessionLocal() as session:
        # Dept 1 (CA) -> 16 sections
        ca_sections = await list_sections(department_id=1, faculty_id=None, program_id=None, db=session, current_user=None)
        assert len(ca_sections) == 16

        # Dept 2 (CS) -> 6 sections
        cs_sections = await list_sections(department_id=2, faculty_id=None, program_id=None, db=session, current_user=None)
        assert len(cs_sections) == 6

        # Program 1 (MCA_CA) -> 7 sections
        p1_sections = await list_sections(program_id=1, department_id=None, faculty_id=None, db=session, current_user=None)
        assert len(p1_sections) == 7

        # Program 6 (MSC_AIDS) -> 3 sections
        p6_sections = await list_sections(program_id=6, department_id=None, faculty_id=None, db=session, current_user=None)
        assert len(p6_sections) == 3


from backend.app.core.solver import generate_timetable_csp
from backend.app.models.models import Timetable, TimetableDetail


@pytest.mark.asyncio
async def test_dashboard_metrics_dynamic_expansion():
    """Verify that analytics dashboard metrics reflect the multi-department hierarchy."""
    async with AsyncSessionLocal() as session:
        metrics = await get_dashboard_metrics(db=session, current_user=None)
        
        assert metrics["section_count"] == 22
        assert metrics["faculties_count"] == 1
        assert metrics["departments_count"] == 2
        assert metrics["programs_count"] == 6
        assert metrics["sections_by_department"]["Department of Computer Applications"] == 16
        assert metrics["sections_by_department"]["Department of Computer Science"] == 6


@pytest.mark.asyncio
async def test_solver_full_22_sections_generation():
    """Verify full timetable generation across all 22 sections in the Faculty."""
    async with AsyncSessionLocal() as session:
        result = await generate_timetable_csp(
            session,
            academic_year="2024-2025",
            semester=1,
            scope="ALL"
        )
        assert result["success"] is True, f"Full solver failed: {result.get('message')}"
        assert result["status"] in ("OPTIMAL", "FEASIBLE")

        # Verify active timetables exist for all 22 sections
        tt_res = await session.execute(
            select(Timetable).where(Timetable.is_active == True)
        )
        tts = tt_res.scalars().all()
        assert len(tts) == 22


@pytest.mark.asyncio
async def test_solver_scoped_department_generation():
    """Verify scoped solver generation for Department of Computer Science (6 sections)."""
    async with AsyncSessionLocal() as session:
        # Dept 2 has 6 sections (MSC_CS: A, B, C; MSC_AIDS: A, B, C)
        result = await generate_timetable_csp(
            session,
            academic_year="2024-2025",
            semester=1,
            scope="DEPARTMENT",
            department_id=2
        )
        assert result["success"] is True, f"Solver failed: {result.get('message')}"
        assert result["status"] in ("OPTIMAL", "FEASIBLE")

        # Verify timetables exist for Dept 2 sections
        tt_res = await session.execute(
            select(Timetable).where(Timetable.section_id.in_([9, 10, 19, 20, 21, 22]))
        )
        tts = tt_res.scalars().all()
        assert len(tts) == 6


@pytest.mark.asyncio
async def test_solver_scoped_program_generation():
    """Verify scoped solver generation for a single program (MSC_AIDS, 3 sections)."""
    async with AsyncSessionLocal() as session:
        result = await generate_timetable_csp(
            session,
            academic_year="2024-2025",
            semester=1,
            scope="PROGRAM",
            program_id=6
        )
        assert result["success"] is True, f"Program solver failed: {result.get('message')}"
        assert result["status"] in ("OPTIMAL", "FEASIBLE")

        # Verify timetables exist for sections 20, 21, 22
        tt_res = await session.execute(
            select(Timetable).where(Timetable.section_id.in_([20, 21, 22]))
        )
        tts = tt_res.scalars().all()
        assert len(tts) == 3


@pytest.mark.asyncio
async def test_cross_department_clash_prevention():
    """Verify that there are zero staff and zero room collisions across all active timetables."""
    async with AsyncSessionLocal() as session:
        # Check all active timetable details
        res = await session.execute(
            select(TimetableDetail)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .where(Timetable.is_active == True)
        )
        details = res.scalars().all()

        staff_slot_seen = {}
        room_slot_seen = {}

        for d in details:
            if d.staff_id and d.timeslot_id:
                staff_key = (d.staff_id, d.timeslot_id)
                assert staff_key not in staff_slot_seen, f"Staff clash detected: Staff {d.staff_id} double-booked at slot {d.timeslot_id} across timetables {staff_slot_seen[staff_key]} and {d.timetable_id}"
                staff_slot_seen[staff_key] = d.timetable_id

            if d.classroom_id and d.timeslot_id:
                room_key = (d.classroom_id, d.timeslot_id)
                assert room_key not in room_slot_seen, f"Room clash detected: Room {d.classroom_id} double-booked at slot {d.timeslot_id} across timetables {room_slot_seen[room_key]} and {d.timetable_id}"
                room_slot_seen[room_key] = d.timetable_id

