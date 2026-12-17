import io
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status, Form
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Any, Optional

from backend.app.core.database import get_db
from backend.app.core.security import get_password_hash
from backend.app.api.auth import get_current_admin, get_current_user
from backend.app.models.models import (
    User, Faculty, Department, AcademicProgram, Subject, Staff, Student, Section, Classroom,
    staff_subject_association, SectionSubject, PreAllocatedSlot, TimeSlot, Timetable
)
from backend.app.schemas.schemas import (
    DepartmentOut, DepartmentCreate, SubjectOut, SubjectCreate,
    ClassroomOut, ClassroomCreate, SectionOut, SectionCreate,
    StaffOut, StaffCreate, StaffUpdate, StudentOut, StudentCreate, SectionSubjectCreate, SectionSubjectOut,
    CalendarEventCreate, CalendarEventOut
)

router = APIRouter(prefix="/admin", tags=["admin"])

@router.get("/timeslots")
async def get_timeslots(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TimeSlot))
    return result.scalars().all()

@router.get("/download-template")
async def download_template(current_user = Depends(get_current_admin)):
    import os
    from pathlib import Path
    from fastapi.responses import FileResponse
    # Dynamically locate timetable_data.xlsx in project root
    project_root = Path(__file__).resolve().parent.parent.parent.parent
    file_path = project_root / "timetable_data.xlsx"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Template file not found at " + str(file_path))
    return FileResponse(
        str(file_path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="timetable_template.xlsx"
    )

@router.get("/stats")
async def get_admin_stats(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    Returns administrative statistics across the academic hierarchy:
    total_faculties, total_departments, total_programs, total_sections,
    total_staff, total_students, total_classrooms, sections_by_department, sections_by_program.
    """
    faculties = (await db.execute(select(Faculty).where(Faculty.is_active == True))).scalars().all()
    departments = (await db.execute(select(Department).where(Department.faculty_id.isnot(None), Department.is_active == True))).scalars().all()
    programs = (await db.execute(select(AcademicProgram))).scalars().all()
    sections = (await db.execute(select(Section))).scalars().all()
    staff_members = (await db.execute(select(Staff))).scalars().all()
    students = (await db.execute(select(Student))).scalars().all()
    classrooms = (await db.execute(select(Classroom))).scalars().all()

    dept_map = {d.id: d.name for d in departments}
    prog_map = {p.id: p for p in programs}

    sections_by_department = {d.name: 0 for d in departments}
    sections_by_program = {p.name: 0 for p in programs}

    for s in sections:
        prog = prog_map.get(s.program_id)
        if prog:
            dept_name = dept_map.get(prog.department_id, "Unknown")
            sections_by_department[dept_name] = sections_by_department.get(dept_name, 0) + 1
            sections_by_program[prog.name] = sections_by_program.get(prog.name, 0) + 1
        else:
            matched_prog = next((p for p in programs if p.code == s.program), None)
            if matched_prog:
                dept_name = dept_map.get(matched_prog.department_id, "Unknown")
                sections_by_department[dept_name] = sections_by_department.get(dept_name, 0) + 1
                sections_by_program[matched_prog.name] = sections_by_program.get(matched_prog.name, 0) + 1

    return {
        "total_faculties": len(faculties),
        "total_departments": len(departments),
        "total_programs": len(programs),
        "total_sections": len(sections),
        "total_staff": len(staff_members),
        "total_students": len(students),
        "total_classrooms": len(classrooms),
        "sections_by_department": sections_by_department,
        "sections_by_program": sections_by_program
    }

# Departments CRUD
@router.get("/departments", response_model=List[DepartmentOut])
async def get_departments(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Department).where(Department.faculty_id.isnot(None), Department.is_active == True))
    return result.scalars().all()

@router.post("/departments", response_model=DepartmentOut)
async def create_department(dept: DepartmentCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    # Check if a department with this name already exists to prevent unique constraint violation
    existing_res = await db.execute(select(Department).where(Department.name == dept.name))
    existing_dept = existing_res.scalar_one_or_none()
    if existing_dept:
        return existing_dept

    faculty_id = dept.faculty_id
    if faculty_id is None:
        fac_res = await db.execute(select(Faculty.id).where(Faculty.is_active == True).order_by(Faculty.id).limit(1))
        faculty_id = fac_res.scalar_one_or_none()

    db_dept = Department(
        name=dept.name,
        faculty_id=faculty_id,
        code=dept.code,
        description=dept.description,
        hod_staff_id=dept.hod_staff_id,
        is_active=dept.is_active if dept.is_active is not None else True,
    )
    db.add(db_dept)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing_res = await db.execute(select(Department).where(Department.name == dept.name))
        existing_dept = existing_res.scalar_one_or_none()
        if existing_dept:
            return existing_dept
        raise HTTPException(status_code=400, detail="Department with this name or code already exists")
    await db.refresh(db_dept)
    return db_dept

# Subjects CRUD
@router.get("/subjects", response_model=List[SubjectOut])
async def get_subjects(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Subject))
    return result.scalars().all()

@router.post("/subjects", response_model=SubjectOut)
async def create_subject(sub: SubjectCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    db_sub = Subject(
        code=sub.code,
        name=sub.name,
        credits=sub.credits,
        semester=sub.semester,
        department_id=sub.department_id,
        is_project=sub.is_project
    )
    db.add(db_sub)
    await db.commit()
    await db.refresh(db_sub)
    return db_sub

# Classrooms CRUD
@router.get("/classrooms", response_model=List[ClassroomOut])
async def get_classrooms(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Classroom))
    return result.scalars().all()

@router.post("/classrooms", response_model=ClassroomOut)
async def create_classroom(room: ClassroomCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    db_room = Classroom(
        room_number=room.room_number,
        building=room.building,
        floor=room.floor,
        capacity=room.capacity,
        is_available=room.is_available
    )
    db.add(db_room)
    await db.commit()
    await db.refresh(db_room)
    return db_room

# Sections CRUD
@router.get("/sections", response_model=List[SectionOut])
async def get_sections(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(
        select(Section)
        .options(
            selectinload(Section.academic_program)
            .selectinload(AcademicProgram.department)
        )
        .order_by(Section.program_id, Section.name)
    )
    sections = result.scalars().all()
    out = []
    for s in sections:
        item = SectionOut.model_validate(s)
        if s.academic_program:
            item.program_name = s.academic_program.name
            item.program_code = s.academic_program.code
            if s.academic_program.department:
                item.department_name = s.academic_program.department.name
                item.department_code = s.academic_program.department.code
        elif s.program in ['MCA_CA', 'MCA_GENAI', 'BCA_CA', 'BCA_GENAI'] or 'MCA' in s.name or 'BCA' in s.name:
            item.department_name = 'Department of Computer Applications'
            item.department_code = 'CA'
        elif s.program in ['MSC_CS', 'MSC_AIDS'] or 'M.Sc' in s.name:
            item.department_name = 'Department of Computer Science'
            item.department_code = 'CS'
        out.append(item)
    return out

@router.post("/sections", response_model=SectionOut)
async def create_section(sec: SectionCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    db_sec = Section(
        name=sec.name,
        program=sec.program,
        program_id=sec.program_id,
        semester=sec.semester,
        strength=sec.strength,
        class_advisor_id=sec.class_advisor_id,
        classroom_id=sec.classroom_id,
        project_days=sec.project_days,
        enable_zero_free_periods=sec.enable_zero_free_periods,
        enable_daily_coverage=sec.enable_daily_coverage,
        enable_project_cadence=sec.enable_project_cadence
    )
    db.add(db_sec)
    await db.commit()
    await db.refresh(db_sec)
    return db_sec

# Staff CRUD
@router.get("/staff", response_model=List[StaffOut])
async def get_staff(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Staff))
    return result.scalars().all()

@router.post("/staff", response_model=StaffOut)
async def create_staff(staff_in: StaffCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    # Check if user email exists
    result = await db.execute(select(User).where(User.email == staff_in.email))
    user = result.scalar_one_or_none()
    if user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists"
        )
    
    # Create User
    new_user = User(
        email=staff_in.email,
        password_hash=get_password_hash(staff_in.password),
        role="Staff"
    )
    db.add(new_user)
    await db.flush()

    # Create Staff
    new_staff = Staff(
        user_id=new_user.id,
        name=staff_in.name,
        phone=staff_in.phone,
        status=staff_in.status,
        profile_photo_url=staff_in.profile_photo_url
    )
    db.add(new_staff)
    await db.flush()

    # Handle subjects mappings (competency pools)
    if staff_in.subject_ids:
        for sub_id in staff_in.subject_ids:
            # Check subject exists
            sub_res = await db.execute(select(Subject).where(Subject.id == sub_id))
            sub = sub_res.scalar_one_or_none()
            if sub:
                # Add relationship to association table
                stmt = staff_subject_association.insert().values(
                    staff_id=new_staff.id,
                    subject_id=sub_id
                )
                await db.execute(stmt)
    
    await db.commit()
    await db.refresh(new_staff)
    return new_staff

# Students CRUD
@router.get("/students", response_model=List[StudentOut])
async def get_students(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Student))
    return result.scalars().all()

@router.post("/students", response_model=StudentOut)
async def create_student(student_in: StudentCreate, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_admin)):
    result = await db.execute(select(User).where(User.email == student_in.email))
    user = result.scalar_one_or_none()
    if user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists"
        )
    
    new_user = User(
        email=student_in.email,
        password_hash=get_password_hash(student_in.password),
        role="Student"
    )
    db.add(new_user)
    await db.flush()

    new_student = Student(
        user_id=new_user.id,
        register_number=student_in.register_number,
        section_id=student_in.section_id,
        semester=student_in.semester
    )
    db.add(new_student)
    await db.commit()
    await db.refresh(new_student)
    return new_student

# SectionSubject association CRUD (Maps which staff teaches which subject in which section)
@router.get("/section-subjects", response_model=List[SectionSubjectOut])
async def get_section_subjects(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(SectionSubject))
    return result.scalars().all()

@router.post("/section-subjects", response_model=SectionSubjectOut)
async def create_section_subject(
    ss: SectionSubjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    db_ss = SectionSubject(
        section_id=ss.section_id,
        subject_id=ss.subject_id,
        assigned_staff_id=ss.assigned_staff_id
    )
    db.add(db_ss)
    await db.commit()
    await db.refresh(db_ss)
    return db_ss

# Bulk Import CSV / Excel Endpoint
@router.post("/import")
async def bulk_import(
    type: str, # "staff", "classrooms", "subjects", "students", "sections"
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    contents = await file.read()
    
    # Read file using pandas
    try:
        if file.filename.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(contents))
        elif file.filename.endswith((".xls", ".xlsx")):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Must be CSV or Excel.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading file: {str(e)}")

    imported_count = 0

    if type == "classrooms":
        # Columns: room_number, building, floor, capacity
        for _, row in df.iterrows():
            room = Classroom(
                room_number=str(row["room_number"]),
                building=str(row["building"]),
                floor=int(row["floor"]),
                capacity=int(row["capacity"]),
                is_available=True
            )
            db.add(room)
            imported_count += 1

    elif type == "departments":
        # Columns: name
        for _, row in df.iterrows():
            dept = Department(name=str(row["name"]))
            db.add(dept)
            imported_count += 1

    elif type == "subjects":
        # Columns: code, name, credits, semester, department_id, is_project
        for _, row in df.iterrows():
            is_proj = bool(row.get("is_project")) if pd.notna(row.get("is_project")) else False
            subject = Subject(
                code=str(row["code"]),
                name=str(row["name"]),
                credits=int(row["credits"]),
                semester=int(row["semester"]),
                department_id=int(row["department_id"]),
                is_project=is_proj
            )
            db.add(subject)
            imported_count += 1

    elif type == "sections":
        # Columns: name, semester, strength, class_advisor_id (optional), classroom_id (optional), program, project_days (optional)
        for _, row in df.iterrows():
            advisor_id = int(row["class_advisor_id"]) if pd.notna(row.get("class_advisor_id")) else None
            classroom_id = int(row["classroom_id"]) if pd.notna(row.get("classroom_id")) else None
            section = Section(
                name=str(row["name"]),
                program=str(row.get("program", "MCA")),
                semester=int(row["semester"]),
                strength=int(row["strength"]),
                class_advisor_id=advisor_id,
                classroom_id=classroom_id,
                project_days=str(row.get("project_days", "Monday,Wednesday,Friday")),
                enable_zero_free_periods=True,
                enable_daily_coverage=True,
                enable_project_cadence=True
            )
            db.add(section)
            imported_count += 1

    elif type == "staff":
        # Columns: email, password, name, phone
        for _, row in df.iterrows():
            email = str(row["email"])
            res = await db.execute(select(User).where(User.email == email))
            if res.scalar_one_or_none():
                continue # Skip existing
            
            password = str(row.get("password", "StaffPassword123!"))
            user = User(
                email=email,
                password_hash=get_password_hash(password),
                role="Staff"
            )
            db.add(user)
            await db.flush()

            staff = Staff(
                user_id=user.id,
                name=str(row["name"]),
                phone=str(row.get("phone", "")),
                status="Active"
            )
            db.add(staff)
            imported_count += 1

    elif type == "students":
        # Columns: email, password, register_number, section_id, semester
        for _, row in df.iterrows():
            email = str(row["email"])
            res = await db.execute(select(User).where(User.email == email))
            if res.scalar_one_or_none():
                continue
            
            password = str(row.get("password", "StudentPassword123!"))
            user = User(
                email=email,
                password_hash=get_password_hash(password),
                role="Student"
            )
            db.add(user)
            await db.flush()

            section_id = int(row["section_id"]) if pd.notna(row.get("section_id")) else None
            student = Student(
                user_id=user.id,
                register_number=str(row["register_number"]),
                section_id=section_id,
                semester=int(row["semester"])
            )
            db.add(student)
            imported_count += 1

    elif type == "calendar":
        # Columns: date, title, type, description (optional)
        from backend.app.models.models import AcademicCalendarEvent
        for _, row in df.iterrows():
            new_event = AcademicCalendarEvent(
                date=str(row["date"]),
                title=str(row["title"]),
                type=str(row["type"]),
                description=str(row["description"]) if pd.notna(row.get("description")) else None
            )
            db.add(new_event)
            imported_count += 1
            
    else:
         raise HTTPException(status_code=400, detail="Invalid import type specified.")

    await db.commit()
    return {"message": f"Successfully imported {imported_count} records.", "count": imported_count}

@router.post("/import-college-workload/preview")
async def preview_college_workload(
    file: UploadFile = File(...),
    current_user = Depends(get_current_admin)
):
    """
    Dry-run parser & validation dashboard for college workload Excel (e.g. Sample_Workload(2).xlsx).
    Detects workload discrepancies (B3/B4/B5), duplicate subject codes, unresolved electives, and year mismatches.
    """
    from backend.app.services.college_excel_service import parse_college_workload_excel
    contents = await file.read()
    try:
        return parse_college_workload_excel(contents)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse college workload Excel: {str(e)}")


@router.post("/import-college-workload")
async def import_college_workload(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    Automatically extracts, normalizes, and commits Sample_Workload(2).xlsx into the internal
    data model (Faculty, Department, Programs, Classrooms, Staff, Sections, Subjects, SectionSubjects, TimeSlots).
    Idempotent on re-upload; sets enable_zero_free_periods=False for partial (<25 hr) sections.
    """
    import datetime as dt_mod
    import json
    from backend.app.models.models import ImportBatch, TeachingAllocation
    from backend.app.services.college_excel_service import parse_college_workload_excel, infer_program_info
    from backend.app.core.config import settings

    contents = await file.read()
    try:
        parsed = parse_college_workload_excel(contents)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse college workload Excel: {str(e)}")

    # 1. Ensure Faculty & Department
    fac_res = await db.execute(select(Faculty).where(Faculty.code == "FSH"))
    fac = fac_res.scalar_one_or_none()
    if not fac:
        fac = Faculty(name=settings.FACULTY_NAME, code="FSH", is_active=True)
        db.add(fac)
        await db.flush()

    dept_res = await db.execute(select(Department).where(Department.code == "CA"))
    dept = dept_res.scalar_one_or_none()
    if not dept:
        dept = Department(faculty_id=fac.id, name=settings.DEPARTMENT_NAME, code="CA", is_active=True)
        db.add(dept)
        await db.flush()

    # 2. Ensure exact 5 teaching periods + 1 break TimeSlots (08:15 - 12:30)
    existing_slots = (await db.execute(select(TimeSlot))).scalars().all()
    if not existing_slots:
        slot_defs = [
            (1, dt_mod.time(8, 15), dt_mod.time(9, 0), "Regular"),
            (2, dt_mod.time(9, 0), dt_mod.time(9, 45), "Regular"),
            (3, dt_mod.time(9, 45), dt_mod.time(10, 30), "Regular"),
            (4, dt_mod.time(10, 30), dt_mod.time(11, 0), "Break"),
            (5, dt_mod.time(11, 0), dt_mod.time(11, 45), "Regular"),
            (6, dt_mod.time(11, 45), dt_mod.time(12, 30), "Regular"),
        ]
        for day in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]:
            for p_num, st, en, s_type in slot_defs:
                db.add(TimeSlot(day_of_week=day, period_number=p_num, start_time=st, end_time=en, slot_type=s_type))
        await db.flush()

    # 3. Upsert Classrooms (preserving leading zeros)
    room_by_sec = {}
    rooms_created = 0
    for rm in parsed["classrooms"]:
        r_res = await db.execute(select(Classroom).where(Classroom.room_number == rm["room_number"]))
        r_obj = r_res.scalar_one_or_none()
        if not r_obj:
            r_obj = Classroom(
                room_number=rm["room_number"],
                building=rm["building"],
                floor=rm["floor"],
                capacity=rm["capacity"],
                is_available=True
            )
            db.add(r_obj)
            await db.flush()
            rooms_created += 1
        if rm.get("forenoon_section"):
            room_by_sec[rm["forenoon_section"]] = r_obj.id

    # 4. Upsert Staff (preserving C1-C3, B1-B5 without inventing names or phone numbers)
    staff_by_name = {}
    staff_created = 0
    for f_row in parsed["faculty"]:
        st_res = await db.execute(select(Staff).where(Staff.name == f_row["name"]))
        st_obj = st_res.scalar_one_or_none()
        if not st_obj:
            slug = "".join(ch for ch in f_row["name"].lower() if ch.isalnum()) or f"staff{len(staff_by_name)+1}"
            internal_email = f"{slug}@internal.local"
            u_res = await db.execute(select(User).where(User.email == internal_email))
            u_obj = u_res.scalar_one_or_none()
            if not u_obj:
                u_obj = User(email=internal_email, password_hash=get_password_hash("Staff123!"), role="Staff", is_active=True)
                db.add(u_obj)
                await db.flush()
            st_obj = Staff(
                user_id=u_obj.id,
                home_department_id=dept.id,
                name=f_row["name"],
                max_weekly_hours=25,  # Provisional 25-slot availability
                status="Active"
            )
            db.add(st_obj)
            await db.flush()
            staff_created += 1
        staff_by_name[f_row["name"]] = st_obj.id

    # 5. Upsert Programs & Sections
    prog_cache = {}
    sec_cache = {}
    all_sec_names = sorted(set(parsed["section_hours"].keys()) | set(room_by_sec.keys()))
    sections_created = 0
    for sec_name in all_sec_names:
        prog_code, prog_name, deg_type = infer_program_info(sec_name)
        if prog_code not in prog_cache:
            p_res = await db.execute(select(AcademicProgram).where(AcademicProgram.code == prog_code))
            p_obj = p_res.scalar_one_or_none()
            if not p_obj:
                p_obj = AcademicProgram(
                    department_id=dept.id,
                    name=prog_name,
                    code=prog_code,
                    degree_type=deg_type,
                    duration_semesters=6 if deg_type == "UG" else 4,
                    is_active=True
                )
                db.add(p_obj)
                await db.flush()
            prog_cache[prog_code] = p_obj.id

        sec_res = await db.execute(select(Section).where(Section.name == sec_name))
        sec_obj = sec_res.scalar_one_or_none()
        hrs = parsed["section_hours"].get(sec_name, 0)
        if not sec_obj:
            sec_obj = Section(
                name=sec_name,
                program=prog_code,
                program_id=prog_cache[prog_code],
                semester=1,
                strength=settings.DEFAULT_SECTION_STRENGTH,
                classroom_id=room_by_sec.get(sec_name),
                enable_zero_free_periods=(hrs >= 25),
                enable_daily_coverage=False,
                enable_project_cadence=False
            )
            db.add(sec_obj)
            await db.flush()
            sections_created += 1
        sec_cache[sec_name] = sec_obj.id

    # Record ImportBatch for idempotency & auditability
    existing_batch = (
        await db.execute(select(ImportBatch).where(ImportBatch.file_hash == parsed["file_hash"]).order_by(ImportBatch.id.desc()))
    ).scalars().first()
    batch = ImportBatch(
        filename=file.filename or "college_workload.xlsx",
        file_hash=parsed["file_hash"],
        academic_year=parsed["metadata"].get("detected_academic_year"),
        semester_label=parsed["metadata"].get("detected_semester"),
        mode="sample" if parsed["validation"]["partial_sections"] else "production",
        total_faculty=parsed["summary"]["total_faculty"],
        total_classrooms=parsed["summary"]["total_classrooms"],
        total_sections=parsed["summary"]["total_sections"],
        total_allocations=parsed["summary"]["total_allocations"],
        summary_json=json.dumps(parsed["summary"]),
        validation_json=json.dumps(parsed["validation"]),
        uploaded_by_user_id=current_user.id if current_user else None,
    )
    db.add(batch)
    await db.flush()

    # 6. Upsert Subjects (composite identity: code + title to avoid merging duplicate codes) & SectionSubjects + TeachingAllocations
    subj_cache = {}
    seen_sec_subs = set()
    sec_sub_created = 0
    teaching_allocs_created = 0
    for alloc in parsed["allocations"]:
        if not alloc["elective_resolved"] or not alloc["target_sections"] or not alloc["subject_code"]:
            continue
        comp_key = (alloc["subject_code"], alloc["course_title"].lower())
        if comp_key not in subj_cache:
            s_res = await db.execute(
                select(Subject).where(
                    Subject.name == alloc["course_title"],
                    Subject.code.like(f"{alloc['subject_code']}%")
                )
            )
            s_obj = s_res.scalars().first()
            if not s_obj:
                code_res = await db.execute(select(Subject).where(Subject.code == alloc["subject_code"]))
                existing_same_code = code_res.scalar_one_or_none()
                stored_code = alloc["subject_code"] if not existing_same_code else f"{alloc['subject_code']}-{alloc['program_code']}"
                suffix_idx = 1
                while (await db.execute(select(Subject).where(Subject.code == stored_code))).scalar_one_or_none():
                    stored_code = f"{alloc['subject_code']}-{suffix_idx}"
                    suffix_idx += 1
                s_obj = Subject(
                    code=stored_code,
                    name=alloc["course_title"],
                    credits=max(1, alloc["total_hours"]),
                    semester=1,
                    department_id=dept.id,
                    is_project=False
                )
                db.add(s_obj)
                await db.flush()
            subj_cache[comp_key] = s_obj.id

        sub_id = subj_cache[comp_key]
        stf_id = staff_by_name.get(alloc["staff_name"])
        for t_sec in alloc["target_sections"]:
            sec_id = sec_cache.get(t_sec)
            if not sec_id or not stf_id:
                continue
            if (sec_id, sub_id) not in seen_sec_subs:
                ss_res = await db.execute(
                    select(SectionSubject).where(
                        SectionSubject.section_id == sec_id,
                        SectionSubject.subject_id == sub_id
                    )
                )
                if not ss_res.scalar_one_or_none():
                    db.add(SectionSubject(section_id=sec_id, subject_id=sub_id, assigned_staff_id=stf_id))
                    await db.flush()
                    sec_sub_created += 1
                seen_sec_subs.add((sec_id, sub_id))

            # Preserve separate split-faculty TeachingAllocation (e.g. B2 Theory=3, B3 Practical=2)
            ta_res = await db.execute(
                select(TeachingAllocation).where(
                    TeachingAllocation.section_id == sec_id,
                    TeachingAllocation.subject_id == sub_id,
                    TeachingAllocation.staff_id == stf_id,
                )
            )
            ta_obj = ta_res.scalar_one_or_none()
            if not ta_obj:
                db.add(TeachingAllocation(
                    import_batch_id=batch.id,
                    section_id=sec_id,
                    subject_id=sub_id,
                    staff_id=stf_id,
                    theory_hours=alloc["theory_hours"],
                    practical_hours=alloc["practical_hours"],
                    total_hours=alloc["total_hours"],
                    source_sheet=alloc.get("sheet"),
                    source_row=alloc.get("source_row"),
                    is_elective=alloc.get("is_elective", False),
                ))
                teaching_allocs_created += 1

    # 7. Ensure Student class-login accounts for every imported Section
    students_created = 0
    for sec_name, sec_id in sec_cache.items():
        existing_stud = (await db.execute(select(Student).where(Student.section_id == sec_id).limit(1))).scalar_one_or_none()
        if not existing_stud:
            sec_slug = "".join(ch for ch in sec_name.lower() if ch.isalnum()) or f"sec{sec_id}"
            stud_email = f"student.{sec_slug}@college.edu"
            u_obj = (await db.execute(select(User).where(User.email == stud_email))).scalar_one_or_none()
            if u_obj and (await db.execute(select(Student).where(Student.user_id == u_obj.id))).scalar_one_or_none():
                stud_email = f"student.{sec_slug}.{sec_id}@college.edu"
                u_obj = (await db.execute(select(User).where(User.email == stud_email))).scalar_one_or_none()
            if not u_obj:
                u_obj = User(email=stud_email, password_hash=get_password_hash("Student123!"), role="Student", is_active=True)
                db.add(u_obj)
                await db.flush()
            db.add(Student(
                user_id=u_obj.id,
                register_number=f"REG2026{sec_id:04d}",
                section_id=sec_id,
                semester=1,
                academic_year="2026-2027"
            ))
            students_created += 1

    # 8. Seed official 2026-2027 SRMIST FSH Academic Calendar events if empty
    from backend.app.models.models import AcademicCalendarEvent
    calendar_events_created = 0
    existing_cal = (await db.execute(select(AcademicCalendarEvent).limit(1))).scalar_one_or_none()
    if not existing_cal:
        official_events = [
            ("2026-06-24", "Commencement of Odd Semester Classes (II & III Year UG & II Year PG)", "event"),
            ("2026-07-08", "Commencement of Odd Semester Classes (First Year UG & PG)", "event"),
            ("2026-08-15", "Independence Day — Holiday", "holiday"),
            ("2026-08-26", "Miladi Nabi — Holiday", "holiday"),
            ("2026-09-05", "Teachers' Day — Holiday", "holiday"),
            ("2026-09-14", "Vinayagar Chathurthi — Holiday", "holiday"),
            ("2026-10-02", "Gandhi Jayanthi — Holiday", "holiday"),
            ("2026-10-16", "Odd Semester Last Working Day", "announcement"),
            ("2026-10-19", "Saraswathi Pooja — Holiday", "holiday"),
            ("2026-10-20", "Vijayadasami — Holiday", "holiday"),
            ("2026-11-02", "Commencement of University Theory Examinations (Odd Sem)", "exam"),
            ("2026-11-08", "Deepawali — Holiday", "holiday"),
            ("2026-11-30", "Commencement of Even Semester Classes (ALL UG & PG)", "event"),
            ("2026-12-25", "Christmas — Holiday", "holiday"),
            ("2027-01-01", "New Year — Holiday", "holiday"),
            ("2027-01-14", "Bogi — Holiday", "holiday"),
            ("2027-01-15", "Pongal / Thiruvalluvar Day — Holiday", "holiday"),
            ("2027-01-16", "Uzhavar Thirunal — Holiday", "holiday"),
            ("2027-01-19", "Cycle Test – I Commencement (Even Sem)", "exam"),
            ("2027-01-26", "Republic Day — Holiday", "holiday"),
            ("2027-03-02", "Cycle Test – II Commencement (Even Sem)", "exam"),
            ("2027-03-09", "Commencement of Model Practical Examinations (Even Sem)", "exam"),
            ("2027-03-10", "Ramzan — Holiday", "holiday"),
            ("2027-03-22", "Holi Festival — Holiday", "holiday"),
            ("2027-03-24", "Commencement of Model Theory Examination (Even Sem)", "exam"),
            ("2027-03-26", "Good Friday — Holiday", "holiday"),
            ("2027-04-02", "Last Working Day (Even Sem)", "announcement"),
            ("2027-04-05", "Commencement of End Semester Practical Examination", "exam"),
            ("2027-04-14", "Ambedkar Jayanti / Tamil New Year — Holiday", "holiday"),
            ("2027-04-20", "Commencement of End Semester Theory Examination", "exam"),
        ]
        for dt_str, title, ev_type in official_events:
            db.add(AcademicCalendarEvent(date=dt_str, title=title, type=ev_type, description=title))
            calendar_events_created += 1

    await db.commit()
    return {
        "success": True,
        "duplicate_upload": bool(existing_batch),
        "import_batch_id": batch.id,
        "file_hash": parsed["file_hash"],
        "message": "College workload Excel imported with automatic master data generation.",
        "imported": {
            "classrooms_created": rooms_created,
            "staff_created": staff_created,
            "sections_created": sections_created,
            "section_subjects_created": sec_sub_created,
            "teaching_allocations_created": teaching_allocs_created,
            "students_created": students_created,
            "calendar_events_created": calendar_events_created,
        },
        "summary": parsed["summary"],
        "blocks": parsed["blocks"],
        "metadata": parsed["metadata"],
        "validation": parsed["validation"],
    }


@router.get("/import-history")
async def get_import_history(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from backend.app.models.models import ImportBatch
    rows = (await db.execute(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(25))).scalars().all()
    return [
        {
            "id": b.id,
            "filename": b.filename,
            "file_hash": b.file_hash,
            "academic_year": b.academic_year,
            "semester_label": b.semester_label,
            "mode": b.mode,
            "total_faculty": b.total_faculty,
            "total_classrooms": b.total_classrooms,
            "total_sections": b.total_sections,
            "total_allocations": b.total_allocations,
            "created_at": str(b.created_at),
        }
        for b in rows
    ]


@router.get("/workload-discrepancies")
async def get_workload_discrepancies(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    import json
    from backend.app.models.models import ImportBatch
    latest = (await db.execute(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(1))).scalar_one_or_none()
    if not latest or not latest.validation_json:
        return {"import_batch_id": None, "discrepancies": []}
    val = json.loads(latest.validation_json)
    return {
        "import_batch_id": latest.id,
        "filename": latest.filename,
        "discrepancies": val.get("workload_discrepancies", []),
    }


@router.post("/faculty-mapping")
async def map_placeholder_faculty(
    payload: dict,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Maps a placeholder faculty (e.g. C1, B1) to a real faculty name while preserving all allocations."""
    placeholder_name = str(payload.get("placeholder_name", "")).strip()
    real_name = str(payload.get("real_name", "")).strip()
    if not placeholder_name or not real_name:
        raise HTTPException(status_code=400, detail="Both placeholder_name and real_name are required.")
    stf = (await db.execute(select(Staff).where(Staff.name == placeholder_name))).scalar_one_or_none()
    if not stf:
        raise HTTPException(status_code=404, detail=f"Staff '{placeholder_name}' not found.")
    stf.name = real_name
    if payload.get("designation"):
        stf.designation = str(payload["designation"]).strip()
    if payload.get("phone"):
        stf.phone = str(payload["phone"]).strip()
    await db.commit()
    return {"success": True, "staff_id": stf.id, "old_name": placeholder_name, "new_name": stf.name}


@router.post("/import-calendar-pdf/preview")
async def preview_calendar_pdf(
    file: UploadFile = File(...),
    current_user = Depends(get_current_admin)
):
    """Extracts and validates events/holidays from an uploaded Academic Calendar PDF."""
    from backend.app.services.calendar_pdf_service import extract_calendar_from_pdf
    contents = await file.read()
    return extract_calendar_from_pdf(contents)


@router.post("/import-master/preview")
async def preview_master_excel(
    file: UploadFile = File(...),
    current_user = Depends(get_current_admin)
):
    """
    Dry-run Excel validation & preview endpoint.
    Validates sheet names, required columns, and duplicate keys without mutating the database.
    """
    contents = await file.read()
    try:
        xls = pd.ExcelFile(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading Excel file: {str(e)}")

    required_sheets = {
        "Departments": ["id", "name"],
        "Classrooms": ["id", "room_number", "building", "floor", "capacity"],
        "Subjects": ["id", "code", "name", "credits", "semester"],
        "Time Slots": ["id", "day_of_week", "period_number", "slot_type"],
        "Staff": ["id", "name", "email"],
        "Sections": ["id", "name", "program", "semester", "strength"],
        "Section Subjects": ["id", "section_id", "subject_id", "assigned_staff_id"],
    }

    errors = []
    warnings = []
    summary = {}

    for sheet_name, req_cols in required_sheets.items():
        if sheet_name not in xls.sheet_names:
            errors.append(f"Missing required sheet: '{sheet_name}'")
            continue
        df = pd.read_excel(xls, sheet_name=sheet_name)
        summary[sheet_name] = len(df)
        missing_cols = [c for c in req_cols if c not in df.columns]
        if missing_cols:
            errors.append(f"Sheet '{sheet_name}' missing required columns: {', '.join(missing_cols)}")
            continue
        if "id" in df.columns and df["id"].duplicated().any():
            dups = df[df["id"].duplicated()]["id"].tolist()
            errors.append(f"Sheet '{sheet_name}' has duplicate IDs: {dups[:5]}")
        if sheet_name == "Staff" and "email" in df.columns and df["email"].astype(str).str.strip().str.lower().duplicated().any():
            warnings.append("Sheet 'Staff' contains duplicate email addresses; existing accounts will be reused.")
        if sheet_name == "Subjects" and "code" in df.columns and df["code"].astype(str).str.strip().duplicated().any():
            errors.append("Sheet 'Subjects' contains duplicate subject codes.")
        if sheet_name == "Classrooms" and "room_number" in df.columns and df["room_number"].astype(str).str.strip().duplicated().any():
            errors.append("Sheet 'Classrooms' contains duplicate room numbers.")

    return {
        "valid": len(errors) == 0,
        "sheets_found": list(xls.sheet_names),
        "summary": summary,
        "errors": errors,
        "warnings": warnings
    }


@router.post("/import-master")
async def import_master(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    import datetime
    from sqlalchemy import text
    from backend.app.core.solver import generate_timetable_csp
    from backend.app.models.models import (
        User, Department, Subject, Staff, Student, Section, Classroom, TimeSlot, SectionSubject
    )
    
    contents = await file.read()
    try:
        xls = pd.ExcelFile(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading Excel file: {str(e)}")

    # Helper function to read sheet safely
    def read_sheet(sheet_name):
        if sheet_name in xls.sheet_names:
            return pd.read_excel(xls, sheet_name=sheet_name)
        return None

    # Load sheets
    df_facs = read_sheet("Faculties")
    df_depts = read_sheet("Departments")
    df_progs = read_sheet("Academic Programs")
    df_rooms = read_sheet("Classrooms")
    df_subs = read_sheet("Subjects")
    df_slots = read_sheet("Time Slots")
    df_staff = read_sheet("Staff")
    df_comp = read_sheet("Staff Competency")
    df_secs = read_sheet("Sections")
    df_sec_subs = read_sheet("Section Subjects")
    df_students = read_sheet("Students")
    df_calendar = read_sheet("Academic Calendar")
    df_pre_alloc = read_sheet("Pre-Allocated Slots")

    # Detect database dialect for correct truncation strategy
    from backend.app.core.config import settings
    is_sqlite = settings.DATABASE_URL.startswith("sqlite")

    if is_sqlite:
        await db.execute(text("PRAGMA foreign_keys = OFF"))

    # If Excel explicitly contains a Pre-Allocated Slots sheet, wipe and reload it.
    # Otherwise, PRESERVE existing pre-allocated slots already set in the database!
    pre_alloc_backup = []
    if df_pre_alloc is not None and len(df_pre_alloc) > 0:
        if is_sqlite:
            await db.execute(text("DELETE FROM pre_allocated_slots"))
        else:
            await db.execute(text("TRUNCATE TABLE pre_allocated_slots CASCADE"))
    else:
        # Backup existing pre-allocated slots before wiping tables so they can be re-linked
        res_existing_pre = await db.execute(select(PreAllocatedSlot))
        existing_pre_slots = res_existing_pre.scalars().all()
        for ps in existing_pre_slots:
            sec = (await db.execute(select(Section).where(Section.id == ps.section_id))).scalar_one_or_none()
            sub = (await db.execute(select(Subject).where(Subject.id == ps.subject_id))).scalar_one_or_none()
            stf = (await db.execute(select(Staff).where(Staff.id == ps.staff_id))).scalar_one_or_none()
            usr = (await db.execute(select(User).where(User.id == stf.user_id))).scalar_one_or_none() if stf else None
            ts = (await db.execute(select(TimeSlot).where(TimeSlot.id == ps.timeslot_id))).scalar_one_or_none()
            cr = (await db.execute(select(Classroom).where(Classroom.id == ps.classroom_id))).scalar_one_or_none() if ps.classroom_id else None
            
            if sec and sub and stf and ts:
                pre_alloc_backup.append({
                    "section_name": sec.name,
                    "subject_code": sub.code,
                    "subject_name": sub.name,
                    "staff_name": stf.name,
                    "staff_email": usr.email if usr else None,
                    "day_of_week": ts.day_of_week,
                    "period_number": ts.period_number,
                    "room_number": cr.room_number if cr else None
                })
        
        if is_sqlite:
            await db.execute(text("DELETE FROM pre_allocated_slots"))
        else:
            await db.execute(text("TRUNCATE TABLE pre_allocated_slots CASCADE"))

    # Truncate all master data and solved timetable tables
    tables_to_clear = [
        "substitutions",
        "timetable_details",
        "timetables",
        "academic_calendar",
        "section_subjects",
        "staff_subject",
        "students",
        "staff",
        "sections",
        "classrooms",
        "timeslots",
        "subjects",
        "departments"
    ]
    for table in tables_to_clear:
        if is_sqlite:
            await db.execute(text(f"DELETE FROM {table}"))
        else:
            await db.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
    
    # Delete non-admin users
    await db.execute(text("DELETE FROM users WHERE role != 'Admin'"))
    await db.flush()

    # 0. Insert Faculties (if present)
    if df_facs is not None:
        for _, row in df_facs.iterrows():
            fid = int(row["id"])
            existing_f = (await db.execute(select(Faculty).where(Faculty.id == fid))).scalar_one_or_none()
            if not existing_f:
                db.add(Faculty(
                    id=fid,
                    name=str(row["name"]),
                    code=str(row.get("code", "FSH")),
                    description=str(row["description"]) if pd.notna(row.get("description")) else None
                ))
        await db.flush()

    # 1. Insert Departments
    if df_depts is not None:
        for _, row in df_depts.iterrows():
            did = int(row["id"])
            existing_d = (await db.execute(select(Department).where(Department.id == did))).scalar_one_or_none()
            if existing_d:
                existing_d.name = str(row["name"])
                if pd.notna(row.get("code")):
                    existing_d.code = str(row["code"])
                if pd.notna(row.get("faculty_id")):
                    existing_d.faculty_id = int(row["faculty_id"])
            else:
                db.add(Department(
                    id=did,
                    faculty_id=int(row["faculty_id"]) if pd.notna(row.get("faculty_id")) else 1,
                    name=str(row["name"]),
                    code=str(row["code"]) if pd.notna(row.get("code")) else None,
                    description=str(row["description"]) if pd.notna(row.get("description")) else None
                ))
        await db.flush()

    # 1b. Insert Academic Programs (if present)
    if df_progs is not None:
        for _, row in df_progs.iterrows():
            pid = int(row["id"])
            existing_p = (await db.execute(select(AcademicProgram).where(AcademicProgram.id == pid))).scalar_one_or_none()
            if not existing_p:
                db.add(AcademicProgram(
                    id=pid,
                    department_id=int(row["department_id"]),
                    name=str(row["name"]),
                    code=str(row["code"]),
                    degree_type=str(row.get("degree_type", "PG")),
                    duration_semesters=int(row.get("duration_semesters", 4))
                ))
        await db.flush()

    # 2. Insert Classrooms
    if df_rooms is not None:
        for _, row in df_rooms.iterrows():
            db.add(Classroom(
                id=int(row["id"]),
                room_number=str(row["room_number"]),
                building=str(row["building"]),
                floor=int(row["floor"]),
                capacity=int(row["capacity"]),
                is_available=bool(row.get("is_available", True))
            ))
        await db.flush()

    # 3. Insert Subjects
    if df_subs is not None:
        for _, row in df_subs.iterrows():
            db.add(Subject(
                id=int(row["id"]),
                code=str(row["code"]),
                name=str(row["name"]),
                credits=int(row["credits"]),
                semester=int(row["semester"]),
                department_id=int(row["department_id"]),
                is_project=bool(row.get("is_project", False))
            ))
        await db.flush()

    # 4. Insert Time Slots
    if df_slots is not None:
        for _, row in df_slots.iterrows():
            start_time = row["start_time"]
            end_time = row["end_time"]
            if isinstance(start_time, datetime.time):
                pass
            else:
                start_time = pd.to_datetime(start_time).time()

            if isinstance(end_time, datetime.time):
                pass
            else:
                end_time = pd.to_datetime(end_time).time()
            
            db.add(TimeSlot(
                id=int(row["id"]),
                day_of_week=str(row["day_of_week"]),
                period_number=int(row["period_number"]),
                start_time=start_time,
                end_time=end_time,
                slot_type=str(row["slot_type"])
            ))
        await db.flush()

    # 5. Insert Users and Staff
    if df_staff is not None:
        for _, row in df_staff.iterrows():
            requested_uid = int(row["user_id"])
            email = str(row["email"]).strip()
            
            res_u = await db.execute(select(User).where(User.email.ilike(email)))
            existing_u = res_u.scalar_one_or_none()
            if existing_u:
                actual_user_id = existing_u.id
            else:
                res_id = await db.execute(select(User).where(User.id == requested_uid))
                if res_id.scalar_one_or_none():
                    new_user = User(
                        email=email,
                        password_hash=get_password_hash("Staff123!"),
                        role="Staff"
                    )
                else:
                    new_user = User(
                        id=requested_uid,
                        email=email,
                        password_hash=get_password_hash("Staff123!"),
                        role="Staff"
                    )
                db.add(new_user)
                await db.flush()
                actual_user_id = new_user.id
            
            db.add(Staff(
                id=int(row["id"]),
                user_id=actual_user_id,
                name=str(row["name"]),
                phone=str(row["phone"]) if pd.notna(row.get("phone")) else None,
                status=str(row.get("status", "Active")),
                profile_photo_url=str(row["profile_photo_url"]) if pd.notna(row.get("profile_photo_url")) else None,
                home_department_id=int(row["home_department_id"]) if pd.notna(row.get("home_department_id")) else 1,
                designation=str(row.get("designation", "Assistant Professor")),
                max_weekly_hours=int(row.get("max_weekly_hours", 20))
            ))
        await db.flush()

    # 6. Insert Staff Competency
    if df_comp is not None:
        for _, row in df_comp.iterrows():
            stmt = staff_subject_association.insert().values(
                staff_id=int(row["staff_id"]),
                subject_id=int(row["subject_id"])
            )
            await db.execute(stmt)
        await db.flush()

    # 7. Insert Sections
    if df_secs is not None:
        for _, row in df_secs.iterrows():
            advisor_id = int(row["class_advisor_id"]) if pd.notna(row.get("class_advisor_id")) else None
            classroom_id = int(row["classroom_id"]) if pd.notna(row.get("classroom_id")) else None
            prog_id = int(row["program_id"]) if pd.notna(row.get("program_id")) else None
            db.add(Section(
                id=int(row["id"]),
                name=str(row["name"]),
                program=str(row["program"]),
                program_id=prog_id,
                semester=int(row["semester"]),
                strength=int(row["strength"]),
                class_advisor_id=advisor_id,
                classroom_id=classroom_id,
                project_days=str(row.get("project_days", "Monday,Wednesday,Friday")),
                enable_zero_free_periods=bool(row.get("enable_zero_free_periods", True)),
                enable_daily_coverage=bool(row.get("enable_daily_coverage", True)),
                enable_project_cadence=bool(row.get("enable_project_cadence", True))
            ))
        await db.flush()

    # 8. Insert Section Subjects
    if df_sec_subs is not None:
        for _, row in df_sec_subs.iterrows():
            db.add(SectionSubject(
                id=int(row["id"]),
                section_id=int(row["section_id"]),
                subject_id=int(row["subject_id"]),
                assigned_staff_id=int(row["assigned_staff_id"])
            ))
        await db.flush()

    # 8b. Insert Pre-Allocated Slots if present in Excel, or restore from pre-upload backup
    restored_pre_alloc_count = 0
    if df_pre_alloc is not None and len(df_pre_alloc) > 0:
        for _, row in df_pre_alloc.iterrows():
            classroom_id = int(row["classroom_id"]) if pd.notna(row.get("classroom_id")) else None
            db.add(PreAllocatedSlot(
                section_id=int(row["section_id"]),
                subject_id=int(row["subject_id"]),
                staff_id=int(row["staff_id"]),
                timeslot_id=int(row["timeslot_id"]),
                classroom_id=classroom_id
            ))
            restored_pre_alloc_count += 1
        await db.flush()
    elif pre_alloc_backup:
        # Restore pre-allocated slots set in the UI prior to Excel upload
        for bkp in pre_alloc_backup:
            # 1. Find target Section by name
            sec_res = await db.execute(select(Section).where(Section.name == bkp["section_name"]))
            sec = sec_res.scalar_one_or_none()
            if not sec:
                continue

            # 2. Find or create Subject (e.g. Tamil, English, Maths, Hindi from other depts)
            sub_res = await db.execute(select(Subject).where(Subject.code == bkp["subject_code"]))
            sub = sub_res.scalar_one_or_none()
            if not sub and bkp["subject_name"]:
                sub_res_by_name = await db.execute(select(Subject).where(Subject.name == bkp["subject_name"]))
                sub = sub_res_by_name.scalar_one_or_none()
            
            if not sub:
                dept_res = await db.execute(select(Department))
                depts = dept_res.scalars().all()
                target_dept = next((d for d in depts if "Language" in d.name or "Science" in d.name or "General" in d.name), depts[0] if depts else None)
                dept_id = target_dept.id if target_dept else 1
                sub = Subject(
                    code=bkp["subject_code"] or f"EXT-{bkp['subject_name'][:3].upper()}",
                    name=bkp["subject_name"],
                    credits=3,
                    semester=sec.semester,
                    department_id=dept_id
                )
                db.add(sub)
                await db.flush()

            # 3. Find or create Staff (other dept faculty)
            stf = None
            if bkp["staff_email"]:
                usr_res = await db.execute(select(User).where(User.email == bkp["staff_email"]))
                usr_obj = usr_res.scalar_one_or_none()
                if usr_obj:
                    stf_res = await db.execute(select(Staff).where(Staff.user_id == usr_obj.id))
                    stf = stf_res.scalar_one_or_none()
            if not stf and bkp["staff_name"]:
                stf_res_by_name = await db.execute(select(Staff).where(Staff.name == bkp["staff_name"]))
                stf = stf_res_by_name.scalar_one_or_none()
            
            if not stf and bkp["staff_name"]:
                gen_email = bkp["staff_email"] or f"{bkp['staff_name'].lower().replace(' ', '.')}@srmist.edu.in"
                # Check user email collision
                user_res = await db.execute(select(User).where(User.email == gen_email))
                existing_usr = user_res.scalar_one_or_none()
                if not existing_usr:
                    new_usr = User(
                        email=gen_email,
                        password_hash=get_password_hash("Staff123!"),
                        role="Staff"
                    )
                    db.add(new_usr)
                    await db.flush()
                    user_id = new_usr.id
                else:
                    user_id = existing_usr.id

                stf = Staff(
                    user_id=user_id,
                    name=bkp["staff_name"]
                )
                db.add(stf)
                await db.flush()

            # 4. Find Timeslot by day and period
            ts_res = await db.execute(select(TimeSlot).where(
                TimeSlot.day_of_week == bkp["day_of_week"],
                TimeSlot.period_number == bkp["period_number"]
            ))
            ts = ts_res.scalar_one_or_none()

            # 5. Find Classroom if specified
            cr = None
            if bkp["room_number"]:
                cr_res = await db.execute(select(Classroom).where(Classroom.room_number == bkp["room_number"]))
                cr = cr_res.scalar_one_or_none()

            if sec and sub and stf and ts:
                # Ensure SectionSubject mapping exists so solver recognizes the assignment
                sec_sub_res = await db.execute(select(SectionSubject).where(
                    SectionSubject.section_id == sec.id,
                    SectionSubject.subject_id == sub.id
                ))
                sec_sub = sec_sub_res.scalar_one_or_none()
                if not sec_sub:
                    db.add(SectionSubject(
                        section_id=sec.id,
                        subject_id=sub.id,
                        assigned_staff_id=stf.id
                    ))
                    await db.flush()
                else:
                    sec_sub.assigned_staff_id = stf.id

                db.add(PreAllocatedSlot(
                    section_id=sec.id,
                    subject_id=sub.id,
                    staff_id=stf.id,
                    timeslot_id=ts.id,
                    classroom_id=cr.id if cr else None
                ))
                restored_pre_alloc_count += 1
        await db.flush()

    # 9. Insert Users and Students
    if df_students is not None:
        for _, row in df_students.iterrows():
            requested_uid = int(row["user_id"])
            email = str(row["email"]).strip()
            
            res_u = await db.execute(select(User).where(User.email.ilike(email)))
            existing_u = res_u.scalar_one_or_none()
            if existing_u:
                actual_user_id = existing_u.id
            else:
                res_id = await db.execute(select(User).where(User.id == requested_uid))
                if res_id.scalar_one_or_none():
                    new_u = User(
                        email=email,
                        password_hash=get_password_hash("Student123!"),
                        role="Student"
                    )
                else:
                    new_u = User(
                        id=requested_uid,
                        email=email,
                        password_hash=get_password_hash("Student123!"),
                        role="Student"
                    )
                db.add(new_u)
                await db.flush()
                actual_user_id = new_u.id
            
            db.add(Student(
                id=int(row["id"]),
                user_id=actual_user_id,
                register_number=str(row["register_number"]),
                section_id=int(row["section_id"]) if pd.notna(row.get("section_id")) else None,
                semester=int(row["semester"])
            ))
        await db.flush()

    # Synchronize PostgreSQL primary key sequences to avoid future auto-increment conflicts
    if not is_sqlite:
        seq_tables = [
            "departments", "classrooms", "subjects", "timeslots",
            "users", "staff", "sections", "section_subjects", "students", "timetables", "timetable_details", "pre_allocated_slots"
        ]
        for tbl in seq_tables:
            try:
                await db.execute(text(f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), COALESCE((SELECT MAX(id) FROM {tbl}), 1))"))
            except Exception:
                pass
        await db.flush()

    # Seed academic calendar events
    from backend.app.models.models import AcademicCalendarEvent
    if df_calendar is not None:
        for _, row in df_calendar.iterrows():
            db.add(AcademicCalendarEvent(
                date=str(row["date"]),
                title=str(row["title"]),
                type=str(row["type"]),
                description=str(row["description"]) if pd.notna(row.get("description")) else None
            ))
    else:
        # Seed default academic calendar events
        CALENDAR_EVENTS = [
            {"date": '2026-06-15', "title": 'Course Enrolment (II & III Year UG & II Year PG)', "type": 'event', "description": 'Course enrolment commences for II & III Year UG and II Year PG students.'},
            {"date": '2026-06-17', "title": 'Reopening for Faculty Members', "type": 'announcement', "description": 'Faculty members report back to campus after vacation.'},
            {"date": '2026-06-22', "title": 'Commencement of First Year Enrolment Process', "type": 'event', "description": 'First year UG & PG student enrolment process begins.'},
            {"date": '2026-06-24', "title": 'Commencement of Classes (II & III Year UG & II Year PG)', "type": 'event', "description": 'Classes commence for II & III Year UG and II Year PG students.'},
            {"date": '2026-06-26', "title": 'Moharam — Holiday', "type": 'holiday', "description": 'National/Religious Holiday — No classes.'},
            {"date": '2026-06-29', "title": 'Course Enrolment (First Year UG & PG)', "type": 'event', "description": 'Course enrolment for First Year UG & PG students.'},
            {"date": '2026-07-08', "title": 'Commencement of Classes — First Year UG & PG', "type": 'event', "description": 'Classes commence for all First Year UG & PG students.'},
            {"date": '2026-08-04', "title": 'Cycle Test – I (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Internal Assessment / Cycle Test I for II & III Year UG & II Year PG (Except First Year).'},
            {"date": '2026-08-05', "title": 'Cycle Test – I (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test I continues — II & III Year UG & II Year PG (Except First Year).'},
            {"date": '2026-08-06', "title": 'Cycle Test – I (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test I continues — II & III Year UG & II Year PG (Except First Year).'},
            {"date": '2026-08-07', "title": 'Cycle Test – I (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test I continues — II & III Year UG & II Year PG (Except First Year).'},
            {"date": '2026-08-11', "title": 'Cycle Test – I (First Year UG & PG)', "type": 'exam', "description": 'Internal Assessment / Cycle Test I for First Year UG & PG students.'},
            {"date": '2026-08-12', "title": 'Cycle Test – I (First Year UG & PG)', "type": 'exam', "description": 'Cycle Test I continues — First Year UG & PG students.'},
            {"date": '2026-08-13', "title": 'Cycle Test – I (First Year UG & PG)', "type": 'exam', "description": 'Cycle Test I continues — First Year UG & PG students.'},
            {"date": '2026-08-14', "title": 'Cycle Test – I (First Year UG & PG)', "type": 'exam', "description": 'Cycle Test I continues — First Year UG & PG students.'},
            {"date": '2026-08-15', "title": 'Independence Day — Holiday', "type": 'holiday', "description": 'National Holiday — No classes on Independence Day.'},
            {"date": '2026-08-17', "title": 'Question Paper Setting Last Date (SRMIST Exams)', "type": 'announcement', "description": 'Last date for question paper setting for all SRMIST IST Examinations — ALL UG & PG.'},
            {"date": '2026-08-26', "title": 'Miladi Nabi — Holiday', "type": 'holiday', "description": 'Religious Holiday — Prophet\'s Birthday. No classes.'},
            {"date": '2026-09-05', "title": "Teachers' Day — Holiday", "type": 'holiday', "description": 'Teachers\' Day celebration. Holiday for all.'},
            {"date": '2026-09-14', "title": 'Vinayagar Chathurthi — Holiday', "type": 'holiday', "description": 'Vinayagar Chathurthi festival. National/Regional Holiday.'},
            {"date": '2026-09-15', "title": 'Cycle Test – II (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test II begins for II & III Year UG & II Year PG (Except First Year).'},
            {"date": '2026-09-16', "title": 'Cycle Test – II (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test II continues.'},
            {"date": '2026-09-17', "title": 'Cycle Test – II (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test II continues.'},
            {"date": '2026-09-18', "title": 'Cycle Test – II (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Cycle Test II continues.'},
            {"date": '2026-09-21', "title": 'Cycle Test – II (First Year UG & PG)', "type": 'exam', "description": 'Cycle Test II for First Year UG & PG students.'},
            {"date": '2026-09-22', "title": 'Cycle Test – II (First Year UG & PG)', "type": 'exam', "description": 'Cycle Test II continues — First Year UG & PG.'},
            {"date": '2026-09-23', "title": 'Commencement of Model Practical Examination (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Model Practical Exam begins for II & III Year UG & II Year PG.'},
            {"date": '2026-09-25', "title": 'Commencement of Model Practical Examination (First Year UG & PG)', "type": 'exam', "description": 'Model Practical Exam commences for First Year UG & PG students.'},
            {"date": '2026-09-28', "title": 'Model Practical Examination', "type": 'exam', "description": 'Model Practical Examination continues for all UG & PG.'},
            {"date": '2026-09-29', "title": 'Model Practical Examination', "type": 'exam', "description": 'Model Practical Examination continues.'},
            {"date": '2026-09-30', "title": 'Model Practical Examination', "type": 'exam', "description": 'Model Practical Examination continues.'},
            {"date": '2026-10-01', "title": 'Model Practical Examination', "type": 'exam', "description": 'Model Practical Examination continues.'},
            {"date": '2026-10-02', "title": 'Gandhi Jayanthi — Holiday', "type": 'holiday', "description": 'National Holiday — Gandhi Jayanthi. No classes.'},
            {"date": '2026-10-05', "title": 'Model Practical Examination', "type": 'exam', "description": 'Model Practical Examination continues.'},
            {"date": '2026-10-06', "title": 'Commencement of Model Theory Examination (II & III Year UG & II Year PG)', "type": 'exam', "description": 'Model Theory Examination commences for II & III Year UG & II Year PG.'},
            {"date": '2026-10-08', "title": 'Commencement of Model Theory Examination (First Year UG & PG)', "type": 'exam', "description": 'Model Theory Examination commences for First Year UG & PG.'},
            {"date": '2026-10-14', "title": 'University Practical / Project Viva Voce Examination (ALL UG & PG, Except First Year)', "type": 'exam', "description": 'Commencement of University Practical / Project Viva Voce Examination.'},
            {"date": '2026-10-16', "title": 'University Practical / Project Viva Voce Examination (First Year UG & PG) — Last Working Day', "type": 'exam', "description": 'University Practical / Project Viva Voce Examination for First Year. Also Last Working Day for First Year.'},
            {"date": '2026-10-19', "title": 'Saraswathi Pooja — Holiday', "type": 'holiday', "description": 'Saraswathi Pooja Festival Holiday.'},
            {"date": '2026-10-20', "title": 'Vijayadasami — Holiday', "type": 'holiday', "description": 'Vijayadasami Festival Holiday. No classes.'},
            {"date": '2026-10-21', "title": 'Detention List Submission / Practical Examination', "type": 'announcement', "description": 'Detention List Submission deadline. University Practical Examination also continues.'},
            {"date": '2026-10-26', "title": 'Internal Marks Submission (ALL UG & PG)', "type": 'announcement', "description": 'Last date for Internal Marks Submission for all UG & PG programmes.'},
            {"date": '2026-11-02', "title": 'Commencement of University Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester University Theory Examinations begin for all UG & PG programmes.'},
            {"date": '2026-11-03', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-04', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-05', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-06', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-08', "title": 'Deepawali — Holiday', "type": 'holiday', "description": 'Deepawali Festival Holiday. No examinations.'},
            {"date": '2026-11-10', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations resume after Deepawali.'},
            {"date": '2026-11-11', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-12', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-13', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-14', "title": 'End Semester Theory Examination (ALL UG & PG)', "type": 'exam', "description": 'End Semester Theory Examinations continue.'},
            {"date": '2026-11-16', "title": 'Commencement of Central Valuation', "type": 'announcement', "description": 'Answer scripts central valuation commences for all UG & PG programmes.'},
            {"date": '2026-11-20', "title": 'Course Enrolment for Even Semester (ALL UG & PG)', "type": 'event', "description": 'Course Enrolment opens for Even Semester for all UG & PG students.'},
            {"date": '2026-11-30', "title": 'Commencement of Even Semester Classes (ALL UG & PG)', "type": 'event', "description": 'Even Semester classes begin for all UG & PG programmes.'},
            {"date": '2027-01-19', "title": 'Cycle Test – I (Even Semester)', "type": 'exam', "description": 'Cycle Test I for Even Semester — All UG & PG.'},
            {"date": '2027-01-29', "title": 'Question Paper Setting Last Date (Even Semester SRM IST Exams)', "type": 'announcement', "description": 'Last date for question paper setting for Even Semester SRMIST Examinations.'},
            {"date": '2027-03-02', "title": 'Cycle Test – II (Even Semester)', "type": 'exam', "description": 'Cycle Test II for Even Semester — All UG & PG.'},
            {"date": '2027-03-09', "title": 'Commencement of Model Practical Examinations (Even Sem)', "type": 'exam', "description": 'Model Practical Examinations commence for Even Semester.'},
            {"date": '2027-03-24', "title": 'Commencement of Model Theory Examination (Even Sem)', "type": 'exam', "description": 'Model Theory Examinations commence for Even Semester.'},
            {"date": '2027-04-02', "title": 'Last Working Day (Even Semester)', "type": 'announcement', "description": 'Last working day for Even Semester 2026-27.'},
            {"date": '2027-04-05', "title": 'Detention List Submission (Even Semester)', "type": 'announcement', "description": 'Detention list submission deadline for Even Semester.'},
            {"date": '2027-04-05', "title": 'University Practical Examination (Even Semester)', "type": 'exam', "description": 'Commencement of University Practical / Project Viva Voce Examinations — Even Semester.'},
            {"date": '2027-04-09', "title": 'Internal Marks Submission (Even Semester)', "type": 'announcement', "description": 'Last date for Internal Marks Submission for Even Semester.'},
            {"date": '2027-04-20', "title": 'Commencement of University Theory Examination (Even Sem)', "type": 'exam', "description": 'End Semester University Theory Examinations begin for Even Semester 2026-27.'},
            {"date": '2027-05-05', "title": 'Commencement of Central Valuation (Even Semester)', "type": 'announcement', "description": 'Central Valuation of answer scripts begins for Even Semester.'}
        ]
        for ev in CALENDAR_EVENTS:
            db.add(AcademicCalendarEvent(
                date=ev["date"],
                title=ev["title"],
                type=ev["type"],
                description=ev["description"]
            ))
    await db.flush()

    # Re-enable foreign keys (SQLite only)
    if is_sqlite:
        await db.execute(text("PRAGMA foreign_keys = ON"))
    await db.commit()

    # Automatically generate timetable for unique semesters
    res_secs = await db.execute(select(Section))
    all_sections = res_secs.scalars().all()
    semesters = {sec.semester for sec in all_sections}
    
    generation_results = []
    for sem in sorted(semesters):
        gen_res = await generate_timetable_csp(db, "2026-2027", sem)
        generation_results.append({
            "semester": sem,
            "success": gen_res.get("success", False),
            "message": gen_res.get("message", "")
        })

    return {
        "message": "Master Excel imported successfully. Timetables have been auto-generated.",
        "count": len(all_sections),
        "imported_sheets": list(xls.sheet_names),
        "generation_results": generation_results
    }


# =========================================================================
# DEPARTMENT-SCOPED EXCEL TEMPLATE & SMART MERGE UPLOAD
# =========================================================================

@router.get("/download-department-template/{department_id}")
async def download_department_template(
    department_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    Generates a dedicated Excel template containing only data for the selected department.
    HODs can edit and re-upload this file without touching any other department's data.
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    dept_res = await db.execute(select(Department).where(Department.id == department_id))
    dept = dept_res.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    HEADER_FILL = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
    HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ROW_FONT = Font(name="Calibri", size=10)
    THIN_BORDER = Border(
        left=Side(style='thin', color='E2E8F0'), right=Side(style='thin', color='E2E8F0'),
        top=Side(style='thin', color='E2E8F0'), bottom=Side(style='thin', color='E2E8F0')
    )
    ALT_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    def format_sheet(ws, title):
        ws.title = title
        ws.views.sheetView[0].showGridLines = True
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row_idx in range(2, ws.max_row + 1):
            is_even = (row_idx % 2 == 0)
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = ROW_FONT
                cell.border = THIN_BORDER
                if is_even:
                    cell.fill = ALT_FILL
        for col in ws.columns:
            max_len = max(len(str(c.value or '')) for c in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 14)
        ws.freeze_panes = "A2"

    # 1. Department Info
    ws_d = wb.create_sheet("Department Info")
    ws_d.append(["Department ID", "Department Name", "Code", "Description"])
    ws_d.append([dept.id, dept.name, dept.code, dept.description or ""])
    format_sheet(ws_d, "Department Info")

    # 2. Academic Programs
    ws_p = wb.create_sheet("Academic Programs")
    ws_p.append(["Program Code", "Program Name", "Degree Type", "Semesters"])
    progs = (await db.execute(select(AcademicProgram).where(AcademicProgram.department_id == department_id))).scalars().all()
    prog_ids = [p.id for p in progs]
    for p in progs:
        ws_p.append([p.code, p.name, p.degree_type, p.duration_semesters])
    format_sheet(ws_p, "Academic Programs")

    # 3. Staff (Faculty)
    ws_s = wb.create_sheet("Staff")
    ws_s.append(["Full Name", "Email", "Phone", "Designation", "Max Weekly Hours", "Status"])
    staff_members = (await db.execute(select(Staff).options(selectinload(Staff.user)).where(Staff.home_department_id == department_id))).scalars().all()
    for s in staff_members:
        email = s.user.email if s.user else ""
        ws_s.append([s.name, email, s.phone or "", s.designation or "Assistant Professor", s.max_weekly_hours or 20, s.status or "Active"])
    format_sheet(ws_s, "Staff")

    # 4. Subjects
    ws_sub = wb.create_sheet("Subjects")
    ws_sub.append(["Subject Code", "Subject Name", "Credits", "Semester", "Is Practical / Lab"])
    subs = (await db.execute(select(Subject).where(Subject.department_id == department_id))).scalars().all()
    for sub in subs:
        ws_sub.append([sub.code, sub.name, sub.credits, sub.semester, "Yes" if sub.is_project else "No"])
    format_sheet(ws_sub, "Subjects")

    # 5. Sections
    ws_sec = wb.create_sheet("Sections")
    ws_sec.append(["Section Name", "Program Code", "Semester", "Strength", "Class Advisor Name", "Room Number"])
    secs = []
    if prog_ids:
        sec_res = await db.execute(
            select(Section)
            .options(selectinload(Section.class_advisor), selectinload(Section.classroom))
            .where(Section.program_id.in_(prog_ids))
        )
        secs = sec_res.scalars().all()
    for sec in secs:
        advisor = sec.class_advisor.name if sec.class_advisor else ""
        room = sec.classroom.room_number if sec.classroom else ""
        ws_sec.append([sec.name, sec.program, sec.semester, sec.strength, advisor, room])
    format_sheet(ws_sec, "Sections")

    # 6. Section Subjects (Course Allocations)
    ws_ss = wb.create_sheet("Section Subjects")
    ws_ss.append(["Section Name", "Subject Code", "Assigned Faculty Name"])
    sec_ids = [s.id for s in secs]
    if sec_ids:
        sec_subs = (await db.execute(
            select(SectionSubject)
            .options(selectinload(SectionSubject.section), selectinload(SectionSubject.subject), selectinload(SectionSubject.assigned_staff))
            .where(SectionSubject.section_id.in_(sec_ids))
        )).scalars().all()
        for ss in sec_subs:
            s_name = ss.section.name if ss.section else ""
            sub_code = ss.subject.code if ss.subject else ""
            f_name = ss.assigned_staff.name if ss.assigned_staff else ""
            ws_ss.append([s_name, sub_code, f_name])
    format_sheet(ws_ss, "Section Subjects")

    # 7. Available Campus Classrooms (Reference Sheet)
    ws_cr = wb.create_sheet("Available Classrooms (Ref)")
    ws_cr.append(["Room Number", "Building / Block", "Floor", "Capacity"])
    all_rooms = (await db.execute(select(Classroom).order_by(Classroom.id))).scalars().all()
    for cr in all_rooms:
        ws_cr.append([cr.room_number, cr.building, cr.floor, cr.capacity])
    format_sheet(ws_cr, "Available Classrooms (Ref)")

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    filename = f"{dept.code or 'DEPT'}_Timetable_Template.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/upload-department-excel")
async def upload_department_excel(
    file: UploadFile = File(...),
    department_id: Optional[int] = Form(None),
    upload_mode: str = Form("merge"),
    auto_generate: bool = Form(True),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    Department-Scoped Excel Importer.
    Upserts faculty, programs, subjects, sections and course allocations for this department
    WITHOUT wiping or altering any other department's data.
    """
    from backend.app.core.solver import generate_timetable_csp

    contents = await file.read()
    try:
        xls = pd.ExcelFile(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading Excel file: {str(e)}")

    def read_sheet(sheet_name):
        if sheet_name in xls.sheet_names:
            return pd.read_excel(xls, sheet_name=sheet_name)
        return None

    # Resolve target department
    target_dept = None
    if department_id is not None:
        target_dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()

    if not target_dept:
        df_dinfo = read_sheet("Department Info") or read_sheet("Departments")
        if df_dinfo is not None and len(df_dinfo) > 0:
            first_row = df_dinfo.iloc[0]
            d_id = first_row.get("Department ID") if "Department ID" in first_row else first_row.get("id")
            d_code = first_row.get("Code") if "Code" in first_row else first_row.get("code")
            d_name = first_row.get("Department Name") if "Department Name" in first_row else first_row.get("name")
            if pd.notna(d_id):
                target_dept = (await db.execute(select(Department).where(Department.id == int(d_id)))).scalar_one_or_none()
            elif pd.notna(d_code):
                target_dept = (await db.execute(select(Department).where(Department.code == str(d_code).strip()))).scalar_one_or_none()
            elif pd.notna(d_name):
                target_dept = (await db.execute(select(Department).where(Department.name.ilike(str(d_name).strip())))).scalar_one_or_none()

    if not target_dept:
        target_dept = (await db.execute(select(Department).where(Department.faculty_id.isnot(None)).order_by(Department.id))).scalars().first()

    if not target_dept:
        raise HTTPException(status_code=400, detail="Could not determine target department for this upload.")

    target_dept_id = target_dept.id

    # 1. Staff Sheet
    df_staff = read_sheet("Staff")
    staff_upserted = 0
    if df_staff is not None:
        for _, row in df_staff.iterrows():
            name = str(row.get("Full Name") or row.get("name") or "").strip()
            if not name:
                continue
            email = str(row.get("Email") or row.get("email") or "").strip()
            if not email:
                email = f"{name.lower().replace(' ', '').replace('.', '')}@college.edu"
            phone = str(row.get("Phone") or row.get("phone") or "").strip()
            designation = str(row.get("Designation") or row.get("designation") or "Assistant Professor").strip()
            raw_hrs = row.get("Max Weekly Hours") or row.get("max_weekly_hours")
            if raw_hrs and str(raw_hrs).strip().isdigit() and int(str(raw_hrs).strip()) != 20:
                max_hrs = int(str(raw_hrs).strip())
            else:
                desig_l = designation.lower()
                if "hod" in desig_l or ("professor" in desig_l and "assistant" not in desig_l and "associate" not in desig_l):
                    max_hrs = 12
                elif "associate" in desig_l:
                    max_hrs = 16
                else:
                    max_hrs = 22

            # Find or create User
            u_res = await db.execute(select(User).where(User.email.ilike(email)))
            usr = u_res.scalar_one_or_none()
            if not usr:
                usr = User(
                    email=email,
                    password_hash=get_password_hash("Staff123!"),
                    role="Staff"
                )
                db.add(usr)
                await db.flush()

            # Find or create Staff
            stf_res = await db.execute(select(Staff).where((Staff.user_id == usr.id) | (Staff.name.ilike(name))))
            stf = stf_res.scalar_one_or_none()
            if stf:
                stf.name = name
                stf.phone = phone if phone else stf.phone
                stf.designation = designation
                stf.home_department_id = target_dept_id
                stf.max_weekly_hours = max_hrs
                stf.user_id = usr.id
            else:
                stf = Staff(
                    user_id=usr.id,
                    name=name,
                    phone=phone,
                    status="Active",
                    home_department_id=target_dept_id,
                    designation=designation,
                    max_weekly_hours=max_hrs
                )
                db.add(stf)
            staff_upserted += 1
        await db.flush()

    # 2. Academic Programs Sheet
    df_progs = read_sheet("Academic Programs")
    progs_upserted = 0
    if df_progs is not None:
        for _, row in df_progs.iterrows():
            p_code = str(row.get("Program Code") or row.get("code") or "").strip()
            p_name = str(row.get("Program Name") or row.get("name") or p_code).strip()
            deg_type = str(row.get("Degree Type") or row.get("degree_type") or "PG").strip()
            duration = int(row.get("Semesters") or row.get("duration_semesters") or 4)
            if not p_code:
                continue
            p_res = await db.execute(select(AcademicProgram).where((AcademicProgram.code == p_code) | (AcademicProgram.name == p_name)))
            p_obj = p_res.scalar_one_or_none()
            if p_obj:
                p_obj.name = p_name
                p_obj.code = p_code
                p_obj.degree_type = deg_type
                p_obj.duration_semesters = duration
                p_obj.department_id = target_dept_id
            else:
                db.add(AcademicProgram(
                    department_id=target_dept_id,
                    name=p_name,
                    code=p_code,
                    degree_type=deg_type,
                    duration_semesters=duration
                ))
            progs_upserted += 1
        await db.flush()

    # 3. Subjects Sheet
    df_subs = read_sheet("Subjects")
    subs_upserted = 0
    if df_subs is not None:
        for _, row in df_subs.iterrows():
            sub_code = str(row.get("Subject Code") or row.get("code") or "").strip()
            sub_name = str(row.get("Subject Name") or row.get("name") or sub_code).strip()
            credits = int(row.get("Credits") or row.get("credits") or 4)
            sem = int(row.get("Semester") or row.get("semester") or 1)
            is_lab = str(row.get("Is Practical / Lab") or row.get("is_project") or "").lower() in ("yes", "true", "1")
            if not sub_code:
                continue
            sub_res = await db.execute(select(Subject).where(Subject.code == sub_code))
            sub_obj = sub_res.scalar_one_or_none()
            if sub_obj:
                sub_obj.name = sub_name
                sub_obj.credits = credits
                sub_obj.semester = sem
                sub_obj.department_id = target_dept_id
                sub_obj.is_project = is_lab
            else:
                db.add(Subject(
                    code=sub_code,
                    name=sub_name,
                    credits=credits,
                    semester=sem,
                    department_id=target_dept_id,
                    is_project=is_lab
                ))
            subs_upserted += 1
        await db.flush()

    # 4. Sections Sheet
    df_secs = read_sheet("Sections")
    secs_upserted = 0
    if df_secs is not None:
        for _, row in df_secs.iterrows():
            s_name = str(row.get("Section Name") or row.get("name") or "").strip()
            if not s_name:
                continue
            p_code = str(row.get("Program Code") or row.get("program") or "").strip()
            sem = int(row.get("Semester") or row.get("semester") or 1)
            strength = int(row.get("Strength") or row.get("strength") or 45)
            adv_name = str(row.get("Class Advisor Name") or row.get("class_advisor_name") or "").strip()
            room_num = str(row.get("Room Number") or row.get("room_number") or "").strip()

            prog = None
            if p_code:
                prog_res = await db.execute(select(AcademicProgram).where((AcademicProgram.code == p_code) | (AcademicProgram.name.ilike(f"%{p_code}%"))))
                prog = prog_res.scalar_one_or_none()
            if not prog:
                prog = (await db.execute(select(AcademicProgram).where(AcademicProgram.department_id == target_dept_id))).scalars().first()

            cr = None
            if room_num:
                cr_res = await db.execute(select(Classroom).where(Classroom.room_number == room_num))
                cr = cr_res.scalar_one_or_none()

            adv = None
            if adv_name:
                adv_res = await db.execute(select(Staff).where(Staff.name.ilike(f"%{adv_name}%")))
                adv = adv_res.scalar_one_or_none()

            sec_res = await db.execute(select(Section).where(Section.name == s_name))
            sec_obj = sec_res.scalar_one_or_none()
            if sec_obj:
                sec_obj.semester = sem
                sec_obj.strength = strength
                if prog:
                    sec_obj.program = prog.code
                    sec_obj.program_id = prog.id
                if cr:
                    sec_obj.classroom_id = cr.id
                if adv:
                    sec_obj.class_advisor_id = adv.id
            else:
                sec_obj = Section(
                    name=s_name,
                    program=prog.code if prog else "GEN",
                    program_id=prog.id if prog else None,
                    semester=sem,
                    strength=strength,
                    class_advisor_id=adv.id if adv else None,
                    classroom_id=cr.id if cr else None,
                    project_days="Monday,Wednesday,Friday",
                    enable_zero_free_periods=True,
                    enable_daily_coverage=True,
                    enable_project_cadence=True
                )
                db.add(sec_obj)
                await db.flush()

            # Ensure student account exists for this section
            sec_clean = s_name.lower().replace(' ', '').replace('-', '').replace('–', '').replace('(', '').replace(')', '')
            student_email = f"student.{sec_clean}@college.edu"
            u_check = (await db.execute(select(User).where(User.email == student_email))).scalar_one_or_none()
            if not u_check:
                u_check = User(
                    email=student_email,
                    password_hash=get_password_hash("Student123!"),
                    role="Student"
                )
                db.add(u_check)
                await db.flush()
            st_check = (await db.execute(select(Student).where(Student.section_id == sec_obj.id))).scalar_one_or_none()
            if not st_check:
                db.add(Student(
                    user_id=u_check.id,
                    register_number=f"REG2026{sec_obj.id:04d}",
                    section_id=sec_obj.id,
                    semester=sem,
                    academic_year="2026-2027"
                ))
            secs_upserted += 1
        await db.flush()

    # 5. Section Subjects Sheet (Course Allocation)
    df_ss = read_sheet("Section Subjects")
    allocs_upserted = 0
    if df_ss is not None:
        for _, row in df_ss.iterrows():
            sec_name = str(row.get("Section Name") or row.get("section_name") or "").strip()
            sub_code = str(row.get("Subject Code") or row.get("subject_code") or "").strip()
            fac_name = str(row.get("Assigned Faculty Name") or row.get("assigned_staff_name") or row.get("faculty_name") or "").strip()
            if not (sec_name and sub_code):
                continue

            sec_obj = (await db.execute(select(Section).where(Section.name == sec_name))).scalar_one_or_none()
            sub_obj = (await db.execute(select(Subject).where(Subject.code == sub_code))).scalar_one_or_none()
            stf_obj = None
            if fac_name:
                stf_obj = (await db.execute(select(Staff).where(Staff.name.ilike(f"%{fac_name}%")))).scalar_one_or_none()

            if sec_obj and sub_obj:
                ss_res = await db.execute(select(SectionSubject).where(
                    SectionSubject.section_id == sec_obj.id,
                    SectionSubject.subject_id == sub_obj.id
                ))
                ss_obj = ss_res.scalar_one_or_none()
                if ss_obj:
                    if stf_obj:
                        ss_obj.assigned_staff_id = stf_obj.id
                else:
                    if stf_obj:
                        db.add(SectionSubject(
                            section_id=sec_obj.id,
                            subject_id=sub_obj.id,
                            assigned_staff_id=stf_obj.id
                        ))
                allocs_upserted += 1
        await db.flush()

    await db.commit()

    # Auto-generate timetable for this department
    solver_status = None
    if auto_generate:
        try:
            gen_res = await generate_timetable_csp(
                db,
                academic_year="2026-2027",
                semester=1,
                scope="DEPARTMENT",
                department_id=target_dept_id
            )
            solver_status = gen_res.get("status") or ("OPTIMAL" if gen_res.get("success") else "FAILED")
        except Exception as e:
            solver_status = f"Solver note: {str(e)}"

    return {
        "status": "success",
        "message": f"Successfully updated {target_dept.name}: {staff_upserted} staff, {subs_upserted} subjects, {secs_upserted} sections, {allocs_upserted} course allocations merged safely without touching other departments.",
        "department_id": target_dept_id,
        "department_name": target_dept.name,
        "staff_count": staff_upserted,
        "subjects_count": subs_upserted,
        "sections_count": secs_upserted,
        "allocations_count": allocs_upserted,
        "solver_status": solver_status
    }


# --- Calendar Event CRUD ---
@router.get("/calendar-events", response_model=List[CalendarEventOut])
async def get_calendar_events(
    db: AsyncSession = Depends(get_db),
):
    from backend.app.models.models import AcademicCalendarEvent
    res = await db.execute(select(AcademicCalendarEvent))
    events = res.scalars().all()
    return events

@router.post("/calendar-events", response_model=CalendarEventOut, status_code=status.HTTP_201_CREATED)
async def create_calendar_event(
    req: CalendarEventCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from backend.app.models.models import AcademicCalendarEvent
    new_event = AcademicCalendarEvent(
        date=req.date,
        title=req.title,
        type=req.type,
        description=req.description
    )
    db.add(new_event)
    await db.commit()
    await db.refresh(new_event)
    return new_event

@router.delete("/calendar-events-clear", status_code=status.HTTP_200_OK)
async def clear_all_calendar_events(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from sqlalchemy import text
    await db.execute(text("DELETE FROM academic_calendar"))
    await db.commit()
    return {"message": "All academic calendar events have been wiped successfully."}

@router.delete("/calendar-events/{event_id}", status_code=status.HTTP_200_OK)
async def delete_calendar_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from backend.app.models.models import AcademicCalendarEvent
    res = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.id == event_id))
    event = res.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    await db.delete(event)
    await db.commit()
    return {"message": "Event deleted successfully"}

@router.post("/wipe-all", status_code=status.HTTP_200_OK)
async def wipe_all_database_data(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from sqlalchemy import text
    from backend.app.core.config import settings
    import traceback
    
    is_sqlite = settings.DATABASE_URL.startswith("sqlite")
    
    try:
        if is_sqlite:
            await db.execute(text("PRAGMA foreign_keys = OFF"))

        tables_to_clear = [
            "pre_allocated_slots",
            "substitutions",
            "timetable_change_logs",
            "timetable_versions",
            "timetable_details",
            "timetables",
            "academic_calendar",
            "teaching_allocations",
            "import_batches",
            "section_subjects",
            "staff_subject",
            "attendance_corrections",
            "attendance_records",
            "class_sessions",
            "faculty_leave_requests",
            "room_reservations",
            "syllabus_progress",
            "syllabus_units",
            "assignment_submissions",
            "assignments",
            "notifications",
            "students",
            "staff",
            "sections",
            "classrooms",
            "timeslots",
            "subjects",
            "academic_programs",
            "departments",
            "faculties",
        ]
        for table in tables_to_clear:
            try:
                if is_sqlite:
                    await db.execute(text(f"DELETE FROM {table}"))
                else:
                    await db.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
            except Exception:
                try:
                    await db.execute(text(f"DELETE FROM {table}"))
                except Exception:
                    pass

        if is_sqlite:
            await db.execute(text("PRAGMA foreign_keys = ON"))

        await db.commit()
        return {"message": "All database records (Master Registry & Timetables) have been wiped successfully."}
    except Exception as e:
        traceback.print_exc()
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Database wipe failed: {str(e)}")

# Single Resource Update & Delete Endpoints

@router.put("/staff/{staff_id}", response_model=StaffOut)
async def update_staff(
    staff_id: int,
    staff_in: StaffUpdate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Staff).where(Staff.id == staff_id))
    stf = res.scalar_one_or_none()
    if not stf:
        raise HTTPException(status_code=404, detail="Staff member not found")

    stf.name = staff_in.name
    stf.phone = staff_in.phone
    if staff_in.status:
        stf.status = staff_in.status

    if stf.user_id:
        u_res = await db.execute(select(User).where(User.id == stf.user_id))
        u = u_res.scalar_one_or_none()
        if u:
            if staff_in.email:
                u.email = staff_in.email
            if staff_in.password:
                u.hashed_password = get_password_hash(staff_in.password)

    await db.commit()
    await db.refresh(stf)
    return stf

@router.delete("/staff/{staff_id}")
async def delete_staff(
    staff_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Staff).where(Staff.id == staff_id))
    stf = res.scalar_one_or_none()
    if not stf:
        raise HTTPException(status_code=404, detail="Staff member not found")

    await db.execute(text(f"DELETE FROM pre_allocated_slots WHERE staff_id = {staff_id}"))
    await db.execute(text(f"DELETE FROM timetable_details WHERE staff_id = {staff_id}"))
    await db.execute(text(f"DELETE FROM section_subjects WHERE assigned_staff_id = {staff_id}"))
    
    if stf.user_id:
        await db.execute(text(f"DELETE FROM users WHERE id = {stf.user_id}"))

    await db.delete(stf)
    await db.commit()
    return {"message": "Staff member deleted successfully"}

@router.put("/classrooms/{classroom_id}", response_model=ClassroomOut)
async def update_classroom(
    classroom_id: int,
    cr_in: ClassroomCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Classroom).where(Classroom.id == classroom_id))
    cr = res.scalar_one_or_none()
    if not cr:
        raise HTTPException(status_code=404, detail="Classroom not found")

    cr.room_number = cr_in.room_number
    cr.building = cr_in.building
    cr.floor = cr_in.floor
    cr.capacity = cr_in.capacity
    if getattr(cr_in, 'room_type', None) and hasattr(cr, 'room_type'):
        cr.room_type = getattr(cr_in, 'room_type')

    await db.commit()
    await db.refresh(cr)
    return cr

@router.delete("/classrooms/{classroom_id}")
async def delete_classroom(
    classroom_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Classroom).where(Classroom.id == classroom_id))
    cr = res.scalar_one_or_none()
    if not cr:
        raise HTTPException(status_code=404, detail="Classroom not found")

    await db.execute(text(f"UPDATE pre_allocated_slots SET classroom_id = NULL WHERE classroom_id = {classroom_id}"))
    await db.execute(text(f"UPDATE timetable_details SET classroom_id = NULL WHERE classroom_id = {classroom_id}"))
    await db.execute(text(f"UPDATE sections SET classroom_id = NULL WHERE classroom_id = {classroom_id}"))

    await db.delete(cr)
    await db.commit()
    return {"message": "Classroom deleted successfully"}

@router.put("/subjects/{subject_id}", response_model=SubjectOut)
async def update_subject(
    subject_id: int,
    sub_in: SubjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Subject).where(Subject.id == subject_id))
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")

    sub.code = sub_in.code
    sub.name = sub_in.name
    sub.credits = sub_in.credits
    sub.semester = sub_in.semester
    sub.department_id = sub_in.department_id
    sub.is_project = sub_in.is_project

    await db.commit()
    await db.refresh(sub)
    return sub

@router.delete("/subjects/{subject_id}")
async def delete_subject(
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(Subject).where(Subject.id == subject_id))
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found")

    await db.execute(text(f"DELETE FROM pre_allocated_slots WHERE subject_id = {subject_id}"))
    await db.execute(text(f"DELETE FROM timetable_details WHERE subject_id = {subject_id}"))
    await db.execute(text(f"DELETE FROM section_subjects WHERE subject_id = {subject_id}"))

    await db.delete(sub)
    await db.commit()
    return {"message": "Subject deleted successfully"}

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
    sec.enable_zero_free_periods = sec_in.enable_zero_free_periods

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

    tt_res = await db.execute(select(Timetable).where(Timetable.section_id == section_id))
    for tt in tt_res.scalars().all():
        await db.execute(text(f"DELETE FROM timetable_details WHERE timetable_id = {tt.id}"))
        await db.delete(tt)

    await db.execute(text(f"DELETE FROM pre_allocated_slots WHERE section_id = {section_id}"))
    await db.execute(text(f"DELETE FROM section_subjects WHERE section_id = {section_id}"))
    await db.execute(text(f"DELETE FROM students WHERE section_id = {section_id}"))

    await db.delete(sec)
    await db.commit()
    return {"message": "Section deleted successfully"}

@router.put("/section-subjects/{id}")
async def update_section_subject(
    id: int,
    ss_in: SectionSubjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(SectionSubject).where(SectionSubject.id == id))
    ss = res.scalar_one_or_none()
    if not ss:
        raise HTTPException(status_code=404, detail="Mapping not found")

    ss.section_id = ss_in.section_id
    ss.subject_id = ss_in.subject_id
    ss.assigned_staff_id = ss_in.assigned_staff_id
    if ss_in.weekly_periods:
        ss.weekly_periods = ss_in.weekly_periods

    await db.commit()
    await db.refresh(ss)
    return ss

@router.delete("/section-subjects/{id}")
async def delete_section_subject(
    id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(SectionSubject).where(SectionSubject.id == id))
    ss = res.scalar_one_or_none()
    if not ss:
        raise HTTPException(status_code=404, detail="Mapping not found")

    await db.delete(ss)
    await db.commit()
    return {"message": "Section subject mapping deleted successfully"}


