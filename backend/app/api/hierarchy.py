from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Any

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_admin
from backend.app.models.models import (
    Faculty, Department, AcademicProgram, Section, Staff, Student, Classroom, User
)
from backend.app.schemas.schemas import (
    FacultyOut, FacultyCreate, FacultyUpdate,
    DepartmentOut, DepartmentCreate, DepartmentUpdate,
    AcademicProgramOut, AcademicProgramCreate, AcademicProgramUpdate,
    SectionOut, SectionCreate,
    HierarchyTreeOut, HierarchyFacultyTree, HierarchyDepartmentTree,
    HierarchyProgramTree, HierarchySectionDetail, HierarchySummary
)

router = APIRouter(prefix="/hierarchy", tags=["hierarchy"])

# =========================================================================
# 1. HIERARCHY TREE & SUMMARY ENDPOINTS
# =========================================================================

@router.get("/tree", response_model=HierarchyTreeOut)
async def get_hierarchy_tree(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Returns full nested academic hierarchy:
    Faculty -> Departments -> Academic Programs -> Sections (with advisor & classroom info).
    """
    stmt = (
        select(Faculty)
        .options(
            selectinload(Faculty.departments)
            .selectinload(Department.academic_programs)
            .selectinload(AcademicProgram.sections)
            .selectinload(Section.classroom),
            selectinload(Faculty.departments)
            .selectinload(Department.academic_programs)
            .selectinload(AcademicProgram.sections)
            .selectinload(Section.class_advisor),
            selectinload(Faculty.departments)
            .selectinload(Department.hod_staff),
            selectinload(Faculty.departments)
            .selectinload(Department.staff_members)
        )
        .order_by(Faculty.id)
    )
    res = await db.execute(stmt)
    faculties = res.scalars().all()

    faculty_tree_list = []
    for fac in faculties:
        dept_tree_list = []
        fac_program_count = 0
        fac_section_count = 0

        for dept in fac.departments:
            prog_tree_list = []
            dept_section_count = 0

            for prog in dept.academic_programs:
                sec_detail_list = []
                for sec in prog.sections:
                    sec_detail_list.append(HierarchySectionDetail(
                        id=sec.id,
                        name=sec.name,
                        program=sec.program or prog.code,
                        program_id=sec.program_id or prog.id,
                        semester=sec.semester,
                        strength=sec.strength,
                        class_advisor_id=sec.class_advisor_id,
                        class_advisor_name=sec.class_advisor.name if sec.class_advisor else None,
                        classroom_id=sec.classroom_id,
                        classroom_number=sec.classroom.room_number if sec.classroom else None,
                        classroom_building=sec.classroom.building if sec.classroom else None,
                        classroom_floor=sec.classroom.floor if sec.classroom else None,
                        shift="General"
                    ))
                dept_section_count += len(sec_detail_list)

                prog_tree_list.append(HierarchyProgramTree(
                    id=prog.id,
                    department_id=prog.department_id,
                    name=prog.name,
                    code=prog.code,
                    degree_type=prog.degree_type,
                    duration_semesters=prog.duration_semesters,
                    is_active=prog.is_active,
                    sections_count=len(sec_detail_list),
                    sections=sec_detail_list
                ))

            fac_program_count += len(prog_tree_list)
            fac_section_count += dept_section_count

            dept_tree_list.append(HierarchyDepartmentTree(
                id=dept.id,
                faculty_id=dept.faculty_id,
                name=dept.name,
                code=dept.code,
                description=dept.description,
                hod_staff_id=dept.hod_staff_id,
                hod_name=dept.hod_staff.name if dept.hod_staff else None,
                is_active=dept.is_active,
                programs_count=len(prog_tree_list),
                sections_count=dept_section_count,
                faculty_count=len(dept.staff_members) if dept.staff_members else 0,
                programs=prog_tree_list
            ))

        faculty_tree_list.append(HierarchyFacultyTree(
            id=fac.id,
            name=fac.name,
            code=fac.code,
            description=fac.description,
            is_active=fac.is_active,
            departments_count=len(dept_tree_list),
            programs_count=fac_program_count,
            sections_count=fac_section_count,
            departments=dept_tree_list
        ))

    return HierarchyTreeOut(faculties=faculty_tree_list)


@router.get("/summary", response_model=HierarchySummary)
async def get_hierarchy_summary(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Returns aggregate counts dynamically calculated from the database:
    faculties_count, departments_count, programs_count, sections_count,
    total_staff_count, total_students_count, total_classrooms_count,
    department_breakdown, program_breakdown.
    """
    faculties = (await db.execute(select(Faculty))).scalars().all()
    departments = (await db.execute(
        select(Department)
        .where(Department.faculty_id.isnot(None), Department.is_active == True)
        .options(selectinload(Department.academic_programs), selectinload(Department.staff_members))
    )).scalars().all()
    programs = (await db.execute(select(AcademicProgram).options(selectinload(AcademicProgram.sections)))).scalars().all()
    sections = (await db.execute(select(Section))).scalars().all()
    staff_members = (await db.execute(select(Staff))).scalars().all()
    students = (await db.execute(select(Student))).scalars().all()
    classrooms = (await db.execute(select(Classroom))).scalars().all()

    # Department breakdown
    dept_breakdown = []
    for dept in departments:
        dept_progs = [p for p in programs if p.department_id == dept.id]
        dept_prog_ids = {p.id for p in dept_progs}
        dept_secs = [s for s in sections if s.program_id in dept_prog_ids]
        dept_staff = [st for st in staff_members if st.home_department_id == dept.id]
        dept_breakdown.append({
            "department_id": dept.id,
            "department_name": dept.name,
            "department_code": dept.code,
            "programs_count": len(dept_progs),
            "sections_count": len(dept_secs),
            "faculty_count": len(dept_staff)
        })

    # Program breakdown
    prog_breakdown = []
    for prog in programs:
        prog_secs = [s for s in sections if s.program_id == prog.id]
        prog_breakdown.append({
            "program_id": prog.id,
            "program_name": prog.name,
            "program_code": prog.code,
            "department_id": prog.department_id,
            "degree_type": prog.degree_type,
            "duration_semesters": prog.duration_semesters,
            "sections_count": len(prog_secs),
            "section_names": [s.name for s in prog_secs]
        })

    return HierarchySummary(
        faculties_count=len(faculties),
        departments_count=len(departments),
        programs_count=len(programs),
        sections_count=len(sections),
        total_staff_count=len(staff_members),
        total_students_count=len(students),
        total_classrooms_count=len(classrooms),
        department_breakdown=dept_breakdown,
        program_breakdown=prog_breakdown
    )


# =========================================================================
# 2. FACULTIES CRUD
# =========================================================================

@router.get("/faculties", response_model=List[FacultyOut])
async def list_faculties(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(Faculty).order_by(Faculty.id))
    return res.scalars().all()


@router.get("/faculties/{faculty_id}", response_model=FacultyOut)
async def get_faculty(
    faculty_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(Faculty).where(Faculty.id == faculty_id))
    faculty = res.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty not found")
    return faculty


@router.post("/faculties", response_model=FacultyOut, status_code=status.HTTP_201_CREATED)
async def create_faculty(
    fac_in: FacultyCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    existing = await db.execute(
        select(Faculty).where((Faculty.name == fac_in.name) | (Faculty.code == fac_in.code))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Faculty with this name or code already exists")

    new_faculty = Faculty(
        name=fac_in.name,
        code=fac_in.code,
        description=fac_in.description,
        is_active=fac_in.is_active if fac_in.is_active is not None else True
    )
    db.add(new_faculty)
    await db.commit()
    await db.refresh(new_faculty)
    return new_faculty


@router.put("/faculties/{faculty_id}", response_model=FacultyOut)
async def update_faculty(
    faculty_id: int,
    fac_in: FacultyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Faculty).where(Faculty.id == faculty_id))
    faculty = res.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty not found")

    if fac_in.name is not None:
        faculty.name = fac_in.name
    if fac_in.code is not None:
        faculty.code = fac_in.code
    if fac_in.description is not None:
        faculty.description = fac_in.description
    if fac_in.is_active is not None:
        faculty.is_active = fac_in.is_active

    await db.commit()
    await db.refresh(faculty)
    return faculty


@router.delete("/faculties/{faculty_id}")
async def delete_faculty(
    faculty_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Faculty).where(Faculty.id == faculty_id))
    faculty = res.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty not found")

    await db.delete(faculty)
    await db.commit()
    return {"message": "Faculty deleted successfully"}


# =========================================================================
# 3. DEPARTMENTS CRUD (with filtering)
# =========================================================================

@router.get("/departments", response_model=List[DepartmentOut])
async def list_departments(
    faculty_id: Optional[int] = Query(None, description="Filter by faculty ID"),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    stmt = select(Department).where(Department.faculty_id.isnot(None), Department.is_active == True)
    if faculty_id is not None:
        stmt = stmt.where(Department.faculty_id == faculty_id)
    stmt = stmt.order_by(Department.id)
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/departments/{department_id}", response_model=DepartmentOut)
async def get_department(
    department_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(Department).where(Department.id == department_id))
    department = res.scalar_one_or_none()
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    return department


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
async def create_department(
    dept_in: DepartmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    existing = await db.execute(select(Department).where(Department.name == dept_in.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Department with this name already exists")

    new_dept = Department(
        name=dept_in.name,
        faculty_id=dept_in.faculty_id,
        code=dept_in.code,
        description=dept_in.description,
        hod_staff_id=dept_in.hod_staff_id,
        is_active=dept_in.is_active if dept_in.is_active is not None else True
    )
    db.add(new_dept)
    await db.commit()
    await db.refresh(new_dept)
    return new_dept


@router.put("/departments/{department_id}", response_model=DepartmentOut)
async def update_department(
    department_id: int,
    dept_in: DepartmentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    if dept_in.name is not None:
        dept.name = dept_in.name
    if dept_in.faculty_id is not None:
        dept.faculty_id = dept_in.faculty_id
    if dept_in.code is not None:
        dept.code = dept_in.code
    if dept_in.description is not None:
        dept.description = dept_in.description
    if dept_in.hod_staff_id is not None:
        dept.hod_staff_id = dept_in.hod_staff_id
    if dept_in.is_active is not None:
        dept.is_active = dept_in.is_active

    await db.commit()
    await db.refresh(dept)
    return dept


@router.delete("/departments/{department_id}")
async def delete_department(
    department_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    await db.delete(dept)
    await db.commit()
    return {"message": "Department deleted successfully"}


# =========================================================================
# 4. ACADEMIC PROGRAMS CRUD (with filtering)
# =========================================================================

@router.get("/programs", response_model=List[AcademicProgramOut])
async def list_programs(
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    stmt = select(AcademicProgram)
    if department_id is not None:
        stmt = stmt.where(AcademicProgram.department_id == department_id)
    stmt = stmt.order_by(AcademicProgram.id)
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/programs/{program_id}", response_model=AcademicProgramOut)
async def get_program(
    program_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(AcademicProgram).where(AcademicProgram.id == program_id))
    prog = res.scalar_one_or_none()
    if not prog:
        raise HTTPException(status_code=404, detail="Academic program not found")
    return prog


@router.post("/programs", response_model=AcademicProgramOut, status_code=status.HTTP_201_CREATED)
async def create_program(
    prog_in: AcademicProgramCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    existing = await db.execute(select(AcademicProgram).where(AcademicProgram.code == prog_in.code))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Academic program with this code already exists")

    new_prog = AcademicProgram(
        department_id=prog_in.department_id,
        name=prog_in.name,
        code=prog_in.code,
        degree_type=prog_in.degree_type or "PG",
        duration_semesters=prog_in.duration_semesters or 4,
        is_active=prog_in.is_active if prog_in.is_active is not None else True
    )
    db.add(new_prog)
    await db.commit()
    await db.refresh(new_prog)
    return new_prog


@router.put("/programs/{program_id}", response_model=AcademicProgramOut)
async def update_program(
    program_id: int,
    prog_in: AcademicProgramUpdate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(AcademicProgram).where(AcademicProgram.id == program_id))
    prog = res.scalar_one_or_none()
    if not prog:
        raise HTTPException(status_code=404, detail="Academic program not found")

    if prog_in.department_id is not None:
        prog.department_id = prog_in.department_id
    if prog_in.name is not None:
        prog.name = prog_in.name
    if prog_in.code is not None:
        prog.code = prog_in.code
    if prog_in.degree_type is not None:
        prog.degree_type = prog_in.degree_type
    if prog_in.duration_semesters is not None:
        prog.duration_semesters = prog_in.duration_semesters
    if prog_in.is_active is not None:
        prog.is_active = prog_in.is_active

    await db.commit()
    await db.refresh(prog)
    return prog


@router.delete("/programs/{program_id}")
async def delete_program(
    program_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(AcademicProgram).where(AcademicProgram.id == program_id))
    prog = res.scalar_one_or_none()
    if not prog:
        raise HTTPException(status_code=404, detail="Academic program not found")

    await db.delete(prog)
    await db.commit()
    return {"message": "Academic program deleted successfully"}


# =========================================================================
# 5. SECTIONS CRUD (with multi-level filtering by faculty, dept, program)
# =========================================================================

@router.get("/sections", response_model=List[SectionOut])
async def list_sections(
    faculty_id: Optional[int] = Query(None, description="Filter by faculty ID"),
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    program_id: Optional[int] = Query(None, description="Filter by program ID"),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    stmt = select(Section)

    if program_id is not None:
        stmt = stmt.where(Section.program_id == program_id)
    elif department_id is not None:
        # Join AcademicProgram
        stmt = stmt.join(AcademicProgram, Section.program_id == AcademicProgram.id).where(
            AcademicProgram.department_id == department_id
        )
    elif faculty_id is not None:
        # Join AcademicProgram and Department
        stmt = (
            stmt.join(AcademicProgram, Section.program_id == AcademicProgram.id)
            .join(Department, AcademicProgram.department_id == Department.id)
            .where(Department.faculty_id == faculty_id)
        )

    stmt = stmt.order_by(Section.id)
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/sections/{section_id}", response_model=SectionOut)
async def get_section(
    section_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(Section).where(Section.id == section_id))
    sec = res.scalar_one_or_none()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")
    return sec


@router.post("/sections", response_model=SectionOut, status_code=status.HTTP_201_CREATED)
async def create_section(
    sec_in: SectionCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    existing = await db.execute(select(Section).where(Section.name == sec_in.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Section with this name already exists")

    new_sec = Section(
        name=sec_in.name,
        program=sec_in.program,
        program_id=sec_in.program_id,
        semester=sec_in.semester,
        strength=sec_in.strength,
        class_advisor_id=sec_in.class_advisor_id,
        classroom_id=sec_in.classroom_id,
        project_days=sec_in.project_days or "Monday,Wednesday,Friday",
        enable_zero_free_periods=sec_in.enable_zero_free_periods,
        enable_daily_coverage=sec_in.enable_daily_coverage,
        enable_project_cadence=sec_in.enable_project_cadence
    )
    db.add(new_sec)
    await db.commit()
    await db.refresh(new_sec)
    return new_sec


@router.put("/sections/{section_id}", response_model=SectionOut)
async def update_section(
    section_id: int,
    sec_in: SectionCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Section).where(Section.id == section_id))
    sec = res.scalar_one_or_none()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")

    sec.name = sec_in.name
    sec.program = sec_in.program
    if sec_in.program_id is not None:
        sec.program_id = sec_in.program_id
    sec.semester = sec_in.semester
    sec.strength = sec_in.strength
    sec.class_advisor_id = sec_in.class_advisor_id
    sec.classroom_id = sec_in.classroom_id
    if sec_in.project_days is not None:
        sec.project_days = sec_in.project_days
    if sec_in.enable_zero_free_periods is not None:
        sec.enable_zero_free_periods = sec_in.enable_zero_free_periods
    if sec_in.enable_daily_coverage is not None:
        sec.enable_daily_coverage = sec_in.enable_daily_coverage
    if sec_in.enable_project_cadence is not None:
        sec.enable_project_cadence = sec_in.enable_project_cadence

    await db.commit()
    await db.refresh(sec)
    return sec


@router.delete("/sections/{section_id}")
async def delete_section(
    section_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Section).where(Section.id == section_id))
    sec = res.scalar_one_or_none()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")

    await db.delete(sec)
    await db.commit()
    return {"message": "Section deleted successfully"}
