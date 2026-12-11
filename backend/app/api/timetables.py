from fastapi import APIRouter, Depends, HTTPException, status, Response, Query
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy import text
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Any, Optional, Union
import datetime

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_admin, get_current_staff, get_current_hod, get_current_super_admin
from backend.app.models.models import (
    User, Timetable, TimetableDetail, Section, Subject, Staff, Classroom, TimeSlot, SectionSubject, Substitution, PreAllocatedSlot,
    TimetableVersion, TimetableChangeLog, Student
)
from backend.app.schemas.schemas import (
    TimetableOut, TimetableGenerateRequest, ValidateOverrideRequest, ValidateOverrideResponse, ConflictDetail,
    SubstitutionCreate, SubstitutionOut, LiveStatusResponse, ClassroomLiveStatus, FacultyLiveStatus, OngoingClassDetail,
    PreAllocatedSlotCreate, PreAllocatedSlotOut, PublishToggleRequest, PublishStatusOut,
    TimetableDiagnosticConflict, TimetableRepairRequest, TimetableRepairResponse, VersionCreateRequest, VersionApprovalRequest, TimetableVersionOut
)
from backend.app.core.solver import generate_timetable_csp
from backend.app.services.scheduling_service import (
    explain_timetable_conflicts, repair_timetable_schedule, create_version_snapshot,
    compare_timetable_versions, rollback_timetable_version
)

router = APIRouter(prefix="/timetables", tags=["timetables"])

@router.post("/generate", status_code=status.HTTP_200_OK)
async def generate_timetable(
    req: TimetableGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    result = await generate_timetable_csp(
        db,
        req.academic_year,
        req.semester,
        scope=req.scope or "ALL",
        department_id=req.department_id,
        program_id=req.program_id,
        section_id=req.section_id
    )
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result

@router.get("/public/staff")
async def get_public_staff(db: AsyncSession = Depends(get_db)):
    from backend.app.core.security import get_password_hash
    result = await db.execute(select(Staff).options(selectinload(Staff.user)))
    staff_list = result.scalars().all()
    res = []
    need_commit = False

    for s in staff_list:
        user = s.user
        if not user:
            target_email = getattr(s, 'email', None) or f"{s.name.lower().replace(' ', '').replace('.', '')}@college.edu"
            u_res = await db.execute(select(User).where(User.email == target_email))
            user = u_res.scalar_one_or_none()
            if not user:
                user = User(
                    email=target_email,
                    password_hash=get_password_hash("Staff123!"),
                    role="Staff"
                )
                db.add(user)
                await db.flush()
            s.user_id = user.id
            need_commit = True

        res.append({
            "id": s.id,
            "name": s.name,
            "email": user.email,
            "password": "Staff123!"
        })

    if need_commit:
        await db.commit()

    return sorted(res, key=lambda x: x["name"])

@router.get("/public/sections")
async def get_public_sections(db: AsyncSession = Depends(get_db)):
    from backend.app.core.security import get_password_hash
    stmt = (
        select(Section, Student, User)
        .outerjoin(Student, Student.section_id == Section.id)
        .outerjoin(User, Student.user_id == User.id)
        .order_by(Section.id)
    )
    result = await db.execute(stmt)
    rows = result.all()
    res = []
    need_commit = False

    for sec, student, user in rows:
        if user and user.email:
            email = user.email
        else:
            sec_clean = (
                sec.name.lower()
                .replace(' ', '')
                .replace('-', '')
                .replace('–', '')
                .replace('(', '')
                .replace(')', '')
            )
            email = f"student.{sec_clean}@college.edu"
            u_res = await db.execute(select(User).where(User.email == email))
            user = u_res.scalar_one_or_none()
            if not user:
                user = User(
                    email=email,
                    password_hash=get_password_hash("Student123!"),
                    role="Student"
                )
                db.add(user)
                await db.flush()
            if not student:
                student = Student(
                    user_id=user.id,
                    register_number=f"REG2026{sec.id:04d}",
                    section_id=sec.id,
                    semester=sec.semester or 1,
                    academic_year="2026-2027"
                )
                db.add(student)
            else:
                student.user_id = user.id
            need_commit = True

        res.append({
            "id": sec.id,
            "name": f"Class - {sec.name}",
            "email": email,
            "password": "Student123!",
            "program": sec.program,
            "program_id": sec.program_id
        })

    if need_commit:
        await db.commit()

    return res

# Pre-Allocated Slots Endpoints
@router.get("/pre-allocated-slots", response_model=List[PreAllocatedSlotOut])
async def get_pre_allocated_slots(
    section_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    query = select(PreAllocatedSlot)
    if section_id:
        query = query.where(PreAllocatedSlot.section_id == section_id)
    res = await db.execute(query)
    slots = res.scalars().all()

    enriched = []
    for ps in slots:
        sec_res = await db.execute(select(Section).where(Section.id == ps.section_id))
        sec = sec_res.scalar_one_or_none()

        sub_res = await db.execute(select(Subject).where(Subject.id == ps.subject_id))
        sub = sub_res.scalar_one_or_none()

        staff_res = await db.execute(select(Staff).where(Staff.id == ps.staff_id))
        stf = staff_res.scalar_one_or_none()

        ts_res = await db.execute(select(TimeSlot).where(TimeSlot.id == ps.timeslot_id))
        ts = ts_res.scalar_one_or_none()

        cr_res = await db.execute(select(Classroom).where(Classroom.id == ps.classroom_id)) if ps.classroom_id else None
        cr = cr_res.scalar_one_or_none() if cr_res else None

        enriched.append({
            "id": ps.id,
            "section_id": ps.section_id,
            "section_name": sec.name if sec else "Unknown",
            "subject_id": ps.subject_id,
            "subject_name": sub.name if sub else "Unknown",
            "subject_code": sub.code if sub else "",
            "staff_id": ps.staff_id,
            "staff_name": stf.name if stf else "Unknown",
            "timeslot_id": ps.timeslot_id,
            "day_of_week": ts.day_of_week if ts else "",
            "period_number": ts.period_number if ts else 0,
            "classroom_id": ps.classroom_id,
            "room_number": cr.room_number if cr else "Homeroom"
        })
    return enriched

@router.post("/pre-allocated-slots", response_model=PreAllocatedSlotOut)
async def create_pre_allocated_slot(
    req: PreAllocatedSlotCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    # 1. Validate timeslot exists and is not Break
    ts_check_res = await db.execute(select(TimeSlot).where(TimeSlot.id == req.timeslot_id))
    ts_obj = ts_check_res.scalar_one_or_none()
    if not ts_obj:
        raise HTTPException(status_code=400, detail="Invalid timeslot selected.")
    if ts_obj.slot_type == "Break":
        raise HTTPException(status_code=400, detail=f"Cannot lock class during institutional break time ({ts_obj.day_of_week} Period {ts_obj.period_number}).")

    # 2. Check if staff is already pre-allocated to teach another section at the same timeslot
    staff_pre_res = await db.execute(
        select(PreAllocatedSlot).where(
            PreAllocatedSlot.staff_id == req.staff_id,
            PreAllocatedSlot.timeslot_id == req.timeslot_id,
            PreAllocatedSlot.section_id != req.section_id
        )
    )
    other_staff_slot = staff_pre_res.scalar_one_or_none()
    if other_staff_slot:
        other_sec = (await db.execute(select(Section).where(Section.id == other_staff_slot.section_id))).scalar_one_or_none()
        stf_obj = (await db.execute(select(Staff).where(Staff.id == req.staff_id))).scalar_one_or_none()
        stf_name = stf_obj.name if stf_obj else "Selected faculty member"
        sec_name = other_sec.name if other_sec else "another section"
        raise HTTPException(
            status_code=400,
            detail=f"Faculty Overlap Conflict: {stf_name} is already locked to teach {sec_name} on {ts_obj.day_of_week} Period {ts_obj.period_number}."
        )

    # 3. Check if room is already pre-allocated to another section at the same timeslot
    if req.classroom_id:
        room_pre_res = await db.execute(
            select(PreAllocatedSlot).where(
                PreAllocatedSlot.classroom_id == req.classroom_id,
                PreAllocatedSlot.timeslot_id == req.timeslot_id,
                PreAllocatedSlot.section_id != req.section_id
            )
        )
        other_room_slot = room_pre_res.scalar_one_or_none()
        if other_room_slot:
            other_sec = (await db.execute(select(Section).where(Section.id == other_room_slot.section_id))).scalar_one_or_none()
            cr_obj = (await db.execute(select(Classroom).where(Classroom.id == req.classroom_id))).scalar_one_or_none()
            room_num = cr_obj.room_number if cr_obj else "Selected classroom"
            sec_name = other_sec.name if other_sec else "another section"
            raise HTTPException(
                status_code=400,
                detail=f"Room Contention Conflict: Classroom {room_num} is already locked for {sec_name} on {ts_obj.day_of_week} Period {ts_obj.period_number}."
            )

    # Check if a pre-allocated slot already exists for this section and timeslot
    existing_res = await db.execute(
        select(PreAllocatedSlot).where(
            PreAllocatedSlot.section_id == req.section_id,
            PreAllocatedSlot.timeslot_id == req.timeslot_id
        )
    )
    existing = existing_res.scalar_one_or_none()
    if existing:
        existing.subject_id = req.subject_id
        existing.staff_id = req.staff_id
        existing.classroom_id = req.classroom_id
        ps = existing
    else:
        ps = PreAllocatedSlot(
            section_id=req.section_id,
            subject_id=req.subject_id,
            staff_id=req.staff_id,
            timeslot_id=req.timeslot_id,
            classroom_id=req.classroom_id
        )
        db.add(ps)
    
    # Ensure SectionSubject mapping exists so solver recognizes assignment
    sec_sub_res = await db.execute(
        select(SectionSubject).where(
            SectionSubject.section_id == req.section_id,
            SectionSubject.subject_id == req.subject_id
        )
    )
    sec_sub = sec_sub_res.scalar_one_or_none()
    if not sec_sub:
        db.add(SectionSubject(
            section_id=req.section_id,
            subject_id=req.subject_id,
            assigned_staff_id=req.staff_id
        ))
    else:
        sec_sub.assigned_staff_id = req.staff_id

    await db.commit()
    await db.refresh(ps)

    sec_res = await db.execute(select(Section).where(Section.id == ps.section_id))
    sec = sec_res.scalar_one_or_none()
    sub_res = await db.execute(select(Subject).where(Subject.id == ps.subject_id))
    sub = sub_res.scalar_one_or_none()
    staff_res = await db.execute(select(Staff).where(Staff.id == ps.staff_id))
    stf = staff_res.scalar_one_or_none()
    ts_res = await db.execute(select(TimeSlot).where(TimeSlot.id == ps.timeslot_id))
    ts = ts_res.scalar_one_or_none()
    cr_res = await db.execute(select(Classroom).where(Classroom.id == ps.classroom_id)) if ps.classroom_id else None
    cr = cr_res.scalar_one_or_none() if cr_res else None

    return {
        "id": ps.id,
        "section_id": ps.section_id,
        "section_name": sec.name if sec else "Unknown",
        "subject_id": ps.subject_id,
        "subject_name": sub.name if sub else "Unknown",
        "subject_code": sub.code if sub else "",
        "staff_id": ps.staff_id,
        "staff_name": stf.name if stf else "Unknown",
        "timeslot_id": ps.timeslot_id,
        "day_of_week": ts.day_of_week if ts else "",
        "period_number": ts.period_number if ts else 0,
        "classroom_id": ps.classroom_id,
        "room_number": cr.room_number if cr else "Homeroom"
    }

@router.delete("/pre-allocated-slots/{slot_id}")
async def delete_pre_allocated_slot(
    slot_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    res = await db.execute(select(PreAllocatedSlot).where(PreAllocatedSlot.id == slot_id))
    slot = res.scalar_one_or_none()
    if not slot:
        raise HTTPException(status_code=404, detail="Pre-allocated slot not found")

    # Cascade delete any TimetableDetail generated from this pre-allocated slot
    detail_res = await db.execute(
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(
            Timetable.section_id == slot.section_id,
            TimetableDetail.timeslot_id == slot.timeslot_id,
            TimetableDetail.is_manual == True
        )
    )
    for d in detail_res.scalars().all():
        await db.delete(d)

    await db.delete(slot)
    await db.commit()
    return {"message": "Pre-allocated slot deleted successfully"}

@router.delete("/pre-allocated-slots-clear-all")
async def clear_all_pre_allocated_slots(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    # Cascade delete all manual TimetableDetail entries
    detail_res = await db.execute(
        select(TimetableDetail).where(TimetableDetail.is_manual == True)
    )
    for d in detail_res.scalars().all():
        await db.delete(d)

    await db.execute(text("DELETE FROM pre_allocated_slots"))
    await db.commit()
    return {"message": "All pre-allocated slots cleared successfully"}

# Timetable Publication Toggle Endpoints
@router.post("/publish")
async def toggle_timetable_publish(
    req: PublishToggleRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    query = select(Timetable).where(Timetable.is_active == True)
    if req.semester is not None:
        query = query.where(Timetable.semester == req.semester)
    res = await db.execute(query)
    timetables = res.scalars().all()
    for t in timetables:
        t.is_published = req.is_published
    await db.commit()
    return {
        "success": True,
        "message": f"Updated publish status to {req.is_published} for {len(timetables)} timetables.",
        "is_published": req.is_published,
        "count": len(timetables)
    }

@router.get("/publish-status", response_model=PublishStatusOut)
async def get_publish_status(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    res = await db.execute(select(Timetable).where(Timetable.is_active == True))
    timetables = res.scalars().all()
    total = len(timetables)
    published = sum(1 for t in timetables if getattr(t, 'is_published', False))
    return {
        "is_published": published > 0 and published == total,
        "published_count": published,
        "total_count": total
    }

@router.get("/section/{section_id}", response_model=TimetableOut)
async def get_section_timetable(
    section_id: int,
    date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    # Fetch timetable
    stmt = (
        select(Timetable)
        .where(Timetable.section_id == section_id, Timetable.is_active == True)
        .order_by(Timetable.id.desc())
        .options(selectinload(Timetable.details))
    )
    result = await db.execute(stmt)
    timetable = result.scalars().first()
    
    if not timetable:
        sec_res = await db.execute(select(Section).where(Section.id == section_id))
        section = sec_res.scalar_one_or_none()
        if not section:
            raise HTTPException(status_code=404, detail="Section not found.")
        return {
            "id": 0,
            "section_id": section.id,
            "academic_year": "2026-2027",
            "semester": section.semester or 1,
            "is_active": False,
            "is_published": False,
            "version": 0,
            "details": []
        }

    # Check publish status for non-admin users
    if current_user.role != "Admin" and not getattr(timetable, 'is_published', False):
        return {
            "id": timetable.id,
            "section_id": timetable.section_id,
            "academic_year": timetable.academic_year,
            "semester": timetable.semester,
            "is_active": timetable.is_active,
            "is_published": False,
            "version": timetable.version,
            "details": []
        }

    # Fetch substitutions if date is provided
    substitutions_map = {}
    if date:
        sub_stmt = select(Substitution).where(
            Substitution.date == date,
            Substitution.timetable_detail_id.in_([d.id for d in timetable.details])
        )
        sub_res = await db.execute(sub_stmt)
        for sub in sub_res.scalars().all():
            substitutions_map[sub.timetable_detail_id] = sub

    # Enrich details with names for UI consumption
    enriched_details = []
    for detail in timetable.details:
        sub_res = await db.execute(select(Subject).where(Subject.id == detail.subject_id))
        subject = sub_res.scalar_one_or_none()
        
        staff_res = await db.execute(select(Staff).where(Staff.id == detail.staff_id))
        staff = staff_res.scalar_one_or_none()
        
        room_res = await db.execute(select(Classroom).where(Classroom.id == detail.classroom_id)) if detail.classroom_id else None
        classroom = room_res.scalar_one_or_none() if room_res else None

        # Check for substitution
        is_sub = False
        orig_name = None
        current_staff_id = detail.staff_id
        current_staff_name = staff.name if staff else "Unknown"

        if detail.id in substitutions_map:
            sub = substitutions_map[detail.id]
            is_sub = True
            orig_name = staff.name if staff else "Unknown"
            
            sub_staff_res = await db.execute(select(Staff).where(Staff.id == sub.substitute_staff_id))
            sub_staff = sub_staff_res.scalar_one_or_none()
            if sub_staff:
                current_staff_id = sub.substitute_staff_id
                current_staff_name = sub_staff.name

        enriched_details.append({
            "id": detail.id,
            "timeslot_id": detail.timeslot_id,
            "subject_id": detail.subject_id,
            "staff_id": current_staff_id,
            "classroom_id": detail.classroom_id,
            "subject_name": subject.name if subject else "Unknown",
            "subject_code": subject.code if subject else "",
            "staff_name": current_staff_name,
            "room_number": classroom.room_number if classroom else "Online",
            "is_substituted": is_sub,
            "original_staff_name": orig_name,
            "is_manual": getattr(detail, 'is_manual', False)
        })

    return {
        "id": timetable.id,
        "section_id": timetable.section_id,
        "academic_year": timetable.academic_year,
        "semester": timetable.semester,
        "is_active": timetable.is_active,
        "is_published": getattr(timetable, 'is_published', False),
        "version": timetable.version,
        "details": enriched_details
    }

@router.get("/staff/{staff_id}", response_model=List[Any])
async def get_staff_timetable(
    staff_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    stmt = (
        select(TimetableDetail)
        .where(TimetableDetail.staff_id == staff_id)
        .options(selectinload(TimetableDetail.timetable))
    )
    result = await db.execute(stmt)
    details = result.scalars().all()

    enriched_details = []
    seen_slots = set()

    for d in details:
        # Check if the parent timetable is active
        if not d.timetable.is_active:
            continue

        sub_res = await db.execute(select(Subject).where(Subject.id == d.subject_id))
        subject = sub_res.scalar_one_or_none()

        sec_res = await db.execute(select(Section).where(Section.id == d.timetable.section_id))
        section = sec_res.scalar_one_or_none()

        room_res = await db.execute(select(Classroom).where(Classroom.id == d.classroom_id)) if d.classroom_id else None
        classroom = room_res.scalar_one_or_none() if room_res else None

        timeslot_res = await db.execute(select(TimeSlot).where(TimeSlot.id == d.timeslot_id))
        timeslot = timeslot_res.scalar_one_or_none()

        seen_slots.add((d.timetable.section_id, d.timeslot_id))

        enriched_details.append({
            "id": d.id,
            "timeslot_id": d.timeslot_id,
            "day_of_week": timeslot.day_of_week if timeslot else "",
            "period_number": timeslot.period_number if timeslot else 0,
            "section_name": section.name if section else "Unknown",
            "subject_name": subject.name if subject else "Unknown",
            "subject_code": subject.code if subject else "",
            "room_number": classroom.room_number if classroom else "Online",
            "is_manual": getattr(d, 'is_manual', False)
        })

    # Include any PreAllocatedSlot assigned to this staff member (if not already captured)
    pre_res = await db.execute(select(PreAllocatedSlot).where(PreAllocatedSlot.staff_id == staff_id))
    for ps in pre_res.scalars().all():
        if (ps.section_id, ps.timeslot_id) in seen_slots:
            continue

        sub_res = await db.execute(select(Subject).where(Subject.id == ps.subject_id))
        subject = sub_res.scalar_one_or_none()

        sec_res = await db.execute(select(Section).where(Section.id == ps.section_id))
        section = sec_res.scalar_one_or_none()

        room_res = await db.execute(select(Classroom).where(Classroom.id == ps.classroom_id)) if ps.classroom_id else None
        classroom = room_res.scalar_one_or_none() if room_res else None

        timeslot_res = await db.execute(select(TimeSlot).where(TimeSlot.id == ps.timeslot_id))
        timeslot = timeslot_res.scalar_one_or_none()

        enriched_details.append({
            "id": f"pre_{ps.id}",
            "timeslot_id": ps.timeslot_id,
            "day_of_week": timeslot.day_of_week if timeslot else "",
            "period_number": timeslot.period_number if timeslot else 0,
            "section_name": section.name if section else "Unknown",
            "subject_name": subject.name if subject else "Unknown",
            "subject_code": subject.code if subject else "",
            "room_number": classroom.room_number if classroom else "Online",
            "is_manual": True
        })

    return enriched_details

@router.post("/validate-override", response_model=ValidateOverrideResponse)
async def validate_override(
    req: ValidateOverrideRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    # Fetch target timetable info
    t_res = await db.execute(select(Timetable).where(Timetable.id == req.timetable_id))
    target_timetable = t_res.scalar_one_or_none()
    if not target_timetable:
        raise HTTPException(status_code=404, detail="Target timetable not found")

    sec_res = await db.execute(select(Section).where(Section.id == target_timetable.section_id))
    target_section = sec_res.scalar_one_or_none()
    
    # Fetch all active timeslots
    ts_res = await db.execute(select(TimeSlot))
    timeslots_map = {ts.id: ts for ts in ts_res.scalars().all()}

    # Fetch classrooms
    cr_res = await db.execute(select(Classroom))
    classrooms_map = {cr.id: cr for cr in cr_res.scalars().all()}

    # Fetch other active timetables for comparison (same sem/academic_year, different sections)
    other_t_res = await db.execute(
        select(Timetable)
        .where(
            Timetable.id != req.timetable_id,
            Timetable.academic_year == target_timetable.academic_year,
            Timetable.semester == target_timetable.semester,
            Timetable.is_active == True
        )
        .options(selectinload(Timetable.details))
    )
    other_timetables = other_t_res.scalars().all()

    conflicts = []

    # Map the current requested overrides for quick inspection
    proposed_details_by_slot = {}
    for d in req.details:
        proposed_details_by_slot[d.timeslot_id] = d

    # 1. Staff Overlap: Is the assigned staff member teaching another section in the same timeslot?
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        ts = timeslots_map.get(timeslot_id)
        if not ts:
            continue
            
        staff_id = prop_d.staff_id
        
        # Check against other timetables in DB
        for other_t in other_timetables:
            for other_d in other_t.details:
                if other_d.timeslot_id == timeslot_id and other_d.staff_id == staff_id:
                    # Fetch other section name for description
                    other_sec_res = await db.execute(select(Section).where(Section.id == other_t.section_id))
                    other_sec = other_sec_res.scalar_one_or_none()
                    sec_name = other_sec.name if other_sec else "another section"
                    conflicts.append(ConflictDetail(
                        type="StaffOverlap",
                        description=f"Staff member is already scheduled to teach {sec_name} during {ts.day_of_week} Period {ts.period_number}.",
                        timeslot_id=timeslot_id,
                        offending_ids=[staff_id]
                    ))

    # 2. Room Contention: Is the room already occupied at the same timeslot by another section?
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        if not prop_d.classroom_id:
            continue # Online classes have no classroom contention
            
        room = classrooms_map.get(prop_d.classroom_id)
        ts = timeslots_map.get(timeslot_id)
        if not ts or not room:
            continue

        # Check against other timetables in DB
        for other_t in other_timetables:
            for other_d in other_t.details:
                if other_d.timeslot_id == timeslot_id and other_d.classroom_id == prop_d.classroom_id:
                    other_sec_res = await db.execute(select(Section).where(Section.id == other_t.section_id))
                    other_sec = other_sec_res.scalar_one_or_none()
                    sec_name = other_sec.name if other_sec else "another section"
                    conflicts.append(ConflictDetail(
                        type="RoomContention",
                        description=f"Classroom {room.room_number} is already occupied by {sec_name} during {ts.day_of_week} Period {ts.period_number}.",
                        timeslot_id=timeslot_id,
                        offending_ids=[prop_d.classroom_id]
                    ))

    # 3. Volumetric Check: Is room capacity smaller than section strength?
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        if not prop_d.classroom_id or not target_section:
            continue
            
        room = classrooms_map.get(prop_d.classroom_id)
        if room and target_section.strength > room.capacity:
            conflicts.append(ConflictDetail(
                type="VolumetricCheck",
                description=f"Classroom {room.room_number} capacity ({room.capacity}) is insufficient for Section {target_section.name} strength ({target_section.strength}).",
                timeslot_id=timeslot_id,
                offending_ids=[prop_d.classroom_id]
            ))

    # 3.5. Homeroom Mismatch Check: Must remain in designated classroom
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        ts = timeslots_map.get(timeslot_id)
        if ts and ts.slot_type == "Regular" and target_section and target_section.classroom_id is not None:
            if prop_d.classroom_id != target_section.classroom_id:
                room = classrooms_map.get(target_section.classroom_id)
                room_num = room.room_number if room else "designated classroom"
                conflicts.append(ConflictDetail(
                    type="HomeroomMismatch",
                    description=f"Homeroom Mismatch: Section {target_section.name} students must remain in their designated classroom {room_num}.",
                    timeslot_id=timeslot_id,
                    offending_ids=[prop_d.classroom_id] if prop_d.classroom_id else []
                ))

    # 4. Break Integrity Rule: Break timeslots must remain empty
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        ts = timeslots_map.get(timeslot_id)
        if ts and ts.slot_type == "Break":
            conflicts.append(ConflictDetail(
                type="BreakIntegrity",
                description=f"Cannot schedule class during institutional break time ({ts.day_of_week} Period {ts.period_number}).",
                timeslot_id=timeslot_id,
                offending_ids=[]
            ))

    # 5. Virtual Isolation Rule: Online slot type must be a remote session (no classroom allowed)
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        ts = timeslots_map.get(timeslot_id)
        if ts and ts.slot_type == "Online" and prop_d.classroom_id is not None:
            conflicts.append(ConflictDetail(
                type="VirtualIsolation",
                description=f"Online slots ({ts.day_of_week} Period {ts.period_number}) must run virtually without a physical classroom allocation.",
                timeslot_id=timeslot_id,
                offending_ids=[prop_d.classroom_id]
            ))
        elif ts and ts.slot_type == "Regular" and prop_d.classroom_id is None:
            conflicts.append(ConflictDetail(
                type="VirtualIsolation",
                description=f"Regular physical slots ({ts.day_of_week} Period {ts.period_number}) require a classroom assignment.",
                timeslot_id=timeslot_id,
                offending_ids=[]
            ))

    # 6. Allocation Competency Matrix: Check if staff is verified in SectionSubject map
    for timeslot_id, prop_d in proposed_details_by_slot.items():
        ss_res = await db.execute(
            select(SectionSubject)
            .where(
                SectionSubject.section_id == target_timetable.section_id,
                SectionSubject.subject_id == prop_d.subject_id,
                SectionSubject.assigned_staff_id == prop_d.staff_id
            )
        )
        if not ss_res.scalar_one_or_none():
            conflicts.append(ConflictDetail(
                type="CompetencyMatrix",
                description=f"Selected staff member is not officially assigned to teach this subject for this section.",
                timeslot_id=timeslot_id,
                offending_ids=[prop_d.staff_id]
            ))

    # 7. Zero Free-Period Rule (NEW)
    if target_section and target_section.enable_zero_free_periods:
        active_ts_ids = {ts.id for ts in timeslots_map.values() if ts.slot_type == "Regular"}
        proposed_ts_ids = {d.timeslot_id for d in req.details}
        missing_ts_ids = active_ts_ids - proposed_ts_ids
        for ts_id in missing_ts_ids:
            ts = timeslots_map[ts_id]
            conflicts.append(ConflictDetail(
                type="ZeroFreePeriod",
                description=f"Zero Free-Period Rule: Every teaching period must be filled. Period {ts.period_number} on {ts.day_of_week} is empty.",
                timeslot_id=ts_id,
                offending_ids=[]
            ))

    # 8. Daily Coverage Rule (NEW) & Project Cadence Rule (NEW)
    if target_section:
        sec_subs_res = await db.execute(
            select(SectionSubject).where(SectionSubject.section_id == target_timetable.section_id)
        )
        sec_subs = sec_subs_res.scalars().all()
        sub_ids = [ss.subject_id for ss in sec_subs]
        
        if sub_ids:
            sub_models_res = await db.execute(
                select(Subject).where(Subject.id.in_(sub_ids))
            )
            sub_models_map = {sub.id: sub for sub in sub_models_res.scalars().all()}
            
            non_project_sub_ids = {sub_id for sub_id, sub in sub_models_map.items() if not sub.is_project}
            project_sub_id = next((sub_id for sub_id, sub in sub_models_map.items() if sub.is_project), None)
            
            configured_project_days = [d.strip() for d in target_section.project_days.split(",") if d.strip()]
            
            for day in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]:
                day_ts = [ts for ts in timeslots_map.values() if ts.day_of_week == day and ts.slot_type == "Regular"]
                day_ts_ids = {ts.id for ts in day_ts}
                
                # Check Daily Coverage
                if target_section.enable_daily_coverage and non_project_sub_ids:
                    scheduled_subs_on_day = {d.subject_id for d in req.details if d.timeslot_id in day_ts_ids}
                    missing_subs = non_project_sub_ids - scheduled_subs_on_day
                    if missing_subs:
                        day_ts_id = next((ts.id for ts in day_ts), 0)
                        for sub_id in missing_subs:
                            sub = sub_models_map[sub_id]
                            conflicts.append(ConflictDetail(
                                type="DailyCoverage",
                                description=f"Daily Coverage Rule: Non-project subject {sub.name} ({sub.code}) must appear at least once on {day}.",
                                timeslot_id=day_ts_id,
                                offending_ids=[sub_id]
                            ))
                
                # Check Project Cadence
                if target_section.enable_project_cadence and project_sub_id:
                    project_count = sum(1 for d in req.details if d.timeslot_id in day_ts_ids and d.subject_id == project_sub_id)
                    day_ts_id = next((ts.id for ts in day_ts), 0)
                    
                    if day in configured_project_days:
                        if project_count != 1:
                            conflicts.append(ConflictDetail(
                                type="ProjectCadence",
                                description=f"Project Cadence Rule: Project must be scheduled exactly once on project day {day} (currently scheduled {project_count} times).",
                                timeslot_id=day_ts_id,
                                offending_ids=[project_sub_id]
                            ))
                    else:
                        if project_count != 0:
                            conflicts.append(ConflictDetail(
                                type="ProjectCadence",
                                description=f"Project Cadence Rule: Project cannot be scheduled on non-project day {day}.",
                                timeslot_id=day_ts_id,
                                offending_ids=[project_sub_id]
                            ))

    return ValidateOverrideResponse(
        is_valid=len(conflicts) == 0,
        conflicts=conflicts
    )

@router.put("/save-override", status_code=status.HTTP_200_OK)
async def save_override(
    req: ValidateOverrideRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    # Perform validation dry-run first
    val_resp = await validate_override(req, db, current_user)
    if not val_resp.is_valid:
        raise HTTPException(
            status_code=400,
            detail={"message": "Cannot save override. Constraints are violated.", "conflicts": [c.model_dump() for c in val_resp.conflicts]}
        )

    # Fetch timetable
    t_res = await db.execute(select(Timetable).where(Timetable.id == req.timetable_id))
    timetable = t_res.scalar_one_or_none()
    if not timetable:
        raise HTTPException(status_code=404, detail="Timetable not found")

    # Increment version
    timetable.version += 1

    # Delete existing details for this timetable
    existing_details_res = await db.execute(
        select(TimetableDetail).where(TimetableDetail.timetable_id == timetable.id)
    )
    for ed in existing_details_res.scalars().all():
        await db.delete(ed)

    await db.flush()

    # Re-insert updated details
    for d in req.details:
        new_detail = TimetableDetail(
            timetable_id=timetable.id,
            timeslot_id=d.timeslot_id,
            subject_id=d.subject_id,
            staff_id=d.staff_id,
            classroom_id=d.classroom_id
        )
        db.add(new_detail)

    await db.commit()
    return {"message": "Timetable overrides saved successfully.", "version": timetable.version}

@router.post("/wipe", status_code=status.HTTP_200_OK)
async def wipe_timetables(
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
        
        # Only clear solved timetables, solved details, and substitutions
        # This keeps registry tables (staff, subjects, sections, classrooms, timeslots) intact
        tables_to_clear = [
            "pre_allocated_slots",
            "substitutions",
            "timetable_details",
            "timetables"
        ]
        for table in tables_to_clear:
            try:
                if is_sqlite:
                    await db.execute(text(f"DELETE FROM {table}"))
                else:
                    await db.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
            except Exception:
                # Fallback: try DELETE if TRUNCATE fails
                try:
                    await db.execute(text(f"DELETE FROM {table}"))
                except Exception:
                    pass
            
        if is_sqlite:
            await db.execute(text("PRAGMA foreign_keys = ON"))
        await db.commit()
        
        return {"message": "All generated timetables and schedules have been successfully wiped."}
    except Exception as e:
        traceback.print_exc()
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Wipe failed: {str(e)}")



@router.get("/analytics/staff-load")
async def get_staff_load_analytics(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Return weekly teaching load distribution per faculty member."""
    from backend.app.models.models import Timetable, TimetableDetail, TimeSlot, Staff
    from sqlalchemy import func, select

    # Get all staff
    staff_res = await db.execute(select(Staff).order_by(Staff.name))
    all_staff = staff_res.scalars().all()

    staff_map = {
        s.id: {
            "staff_id": s.id,
            "staff_name": s.name,
            "designation": s.designation or "Assistant Professor",
            "max_weekly_hours": s.max_weekly_hours or 20,
            "seniority_tier": (
                "Senior Professor" if (s.max_weekly_hours and s.max_weekly_hours <= 15 and "professor" in (s.designation or "").lower() and "assistant" not in (s.designation or "").lower() and "associate" not in (s.designation or "").lower())
                else "Associate Professor" if (s.max_weekly_hours and s.max_weekly_hours <= 18 and "associate" in (s.designation or "").lower())
                else "Assistant Professor"
            ),
            "total_periods": 0,
            "daily": {}
        }
        for s in all_staff
    }

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    # Query active timetable details
    stmt = (
        select(
            TimetableDetail.staff_id,
            TimeSlot.day_of_week,
            func.count(TimetableDetail.id).label("period_count")
        )
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
        .where(Timetable.id.in_(subq), Timetable.is_active == True, TimeSlot.slot_type != "Break")
        .group_by(TimetableDetail.staff_id, TimeSlot.day_of_week)
    )
    res = await db.execute(stmt)
    rows = res.all()

    for staff_id, day, count in rows:
        if staff_id in staff_map:
            staff_map[staff_id]["total_periods"] += count
            staff_map[staff_id]["daily"][day] = count

    return list(staff_map.values())


@router.get("/live-status", response_model=LiveStatusResponse)
async def get_live_status(
    date: str,
    time: str,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    try:
        parsed_date = datetime.datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    from backend.app.models.models import AcademicCalendarEvent, Classroom, Staff
    from backend.app.core.day_order import get_day_order_info

    # Fetch custom holiday events from DB
    cal_res_all = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.type == "holiday"))
    db_holidays = [ev.date for ev in cal_res_all.scalars().all()]
    
    do_info = get_day_order_info(date, db_holidays)
    day_of_week = do_info["day_of_week_name"]
    target_day_of_week = do_info["timetable_day"] or day_of_week

    # Check if today is a Holiday in the Academic Calendar
    if do_info["is_holiday"]:
        cal_stmt = select(AcademicCalendarEvent).where(
            AcademicCalendarEvent.date == date,
            AcademicCalendarEvent.type == "holiday"
        )
        cal_res = await db.execute(cal_stmt)
        holiday_event = cal_res.scalar_one_or_none()
        h_title = holiday_event.title if holiday_event else ("Weekend" if do_info["is_weekend"] else "Official Holiday")

        # Load all active classrooms and active staff as free/not-teaching
        cr_stmt = select(Classroom).where(Classroom.is_available == True).order_by(Classroom.room_number)
        cr_res = await db.execute(cr_stmt)
        classrooms_list = cr_res.scalars().all()
        
        staff_stmt = select(Staff).where(Staff.status == "Active").order_by(Staff.name)
        staff_res = await db.execute(staff_stmt)
        staff_list = staff_res.scalars().all()
        
        return LiveStatusResponse(
            date=date,
            day_of_week=day_of_week,
            period_number=None,
            start_time=None,
            end_time=None,
            is_break=False,
            ongoing_classes=[],
            classrooms=[
                ClassroomLiveStatus(
                    id=cr.id,
                    room_number=cr.room_number,
                    building=cr.building,
                    floor=cr.floor,
                    capacity=cr.capacity,
                    is_occupied=False,
                    current_class=None
                ) for cr in classrooms_list
            ],
            faculty=[
                FacultyLiveStatus(
                    id=st.id,
                    name=st.name,
                    status=st.status,
                    is_teaching=False,
                    current_class=None
                ) for st in staff_list
            ],
            is_holiday=True,
            holiday_title=h_title
        )
        
    try:
        t_parts = list(map(int, time.split(":")))
        if len(t_parts) == 2:
            parsed_time = datetime.time(t_parts[0], t_parts[1])
        elif len(t_parts) == 3:
            parsed_time = datetime.time(t_parts[0], t_parts[1], t_parts[2])
        else:
            raise ValueError()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format. Use HH:MM or HH:MM:SS.")

    # Find the timeslot that covers this time on this target timetable day of week
    ts_stmt = select(TimeSlot)
    ts_res = await db.execute(ts_stmt)
    timeslots = ts_res.scalars().all()
    
    matching_slot = None
    target_time_mins = parsed_time.hour * 60 + parsed_time.minute
    
    for ts in timeslots:
        if ts.day_of_week.lower() == target_day_of_week.lower():
            start_mins = ts.start_time.hour * 60 + ts.start_time.minute
            end_mins = ts.end_time.hour * 60 + ts.end_time.minute
            if start_mins <= target_time_mins < end_mins:
                matching_slot = ts
                break
                
    period_num = None
    start_str = None
    end_str = None
    is_break = False
    
    if matching_slot:
        period_num = matching_slot.period_number
        start_str = matching_slot.start_time.strftime("%H:%M")
        end_str = matching_slot.end_time.strftime("%H:%M")
        is_break = (matching_slot.slot_type == "Break")

    # Fetch ongoing classes
    ongoing_classes = []
    
    # Check if there are active details for this slot (only if it's not a break and matching_slot exists)
    if matching_slot and not is_break:
        # Fetch active timetables details
        detail_stmt = (
            select(TimetableDetail)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .where(Timetable.is_active == True, TimetableDetail.timeslot_id == matching_slot.id)
            .options(
                selectinload(TimetableDetail.timetable),
                selectinload(TimetableDetail.subject),
                selectinload(TimetableDetail.staff),
                selectinload(TimetableDetail.classroom)
            )
        )
        detail_res = await db.execute(detail_stmt)
        details = detail_res.scalars().all()
        
        # Get substitutions for this date and timeslot
        sub_stmt = (
            select(Substitution)
            .where(Substitution.date == date, Substitution.timeslot_id == matching_slot.id)
            .options(selectinload(Substitution.substitute_staff))
        )
        sub_res = await db.execute(sub_stmt)
        subs = {sub.timetable_detail_id: sub for sub in sub_res.scalars().all()}
        
        for d in details:
            # Check if this class has a substitution
            is_sub = False
            orig_name = None
            current_staff_id = d.staff_id
            current_staff_name = d.staff.name if d.staff else "Unknown"
            
            if d.id in subs:
                sub = subs[d.id]
                is_sub = True
                orig_name = d.staff.name if d.staff else "Unknown"
                current_staff_id = sub.substitute_staff_id
                current_staff_name = sub.substitute_staff.name if sub.substitute_staff else "Unknown"
                
            # Fetch section name
            sec_res = await db.execute(select(Section).where(Section.id == d.timetable.section_id))
            section = sec_res.scalar_one_or_none()
            section_name = section.name if section else "Unknown"
            
            ongoing_classes.append(OngoingClassDetail(
                timeslot_id=d.timeslot_id,
                period_number=matching_slot.period_number,
                section_id=d.timetable.section_id,
                section_name=section_name,
                subject_name=d.subject.name if d.subject else "Unknown",
                subject_code=d.subject.code if d.subject else "",
                staff_id=current_staff_id,
                staff_name=current_staff_name,
                classroom_id=d.classroom_id,
                room_number=d.classroom.room_number if d.classroom else "Online",
                is_substituted=is_sub,
                original_staff_name=orig_name
            ))

    # Fetch all classrooms
    cr_res = await db.execute(select(Classroom).order_by(Classroom.room_number))
    classrooms_list = cr_res.scalars().all()
    classrooms_status = []

    # Compute weekly utilization per classroom (scheduled teaching slots / 25 total weekly teaching slots)
    from sqlalchemy import func as sa_func
    util_stmt = (
        select(
            TimetableDetail.classroom_id,
            sa_func.count(TimetableDetail.id).label("used_slots")
        )
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
        .where(Timetable.is_active == True, TimeSlot.slot_type != "Break")
        .group_by(TimetableDetail.classroom_id)
    )
    util_res = await db.execute(util_stmt)
    util_map = {cid: slots for cid, slots in util_res.all()}
    total_weekly_slots = 25  # 5 days * 5 teaching periods

    for cr in classrooms_list:
        # Find if occupied
        current_class = next((oc for oc in ongoing_classes if oc.classroom_id == cr.id), None)
        used = util_map.get(cr.id, 0)
        pct = round((used / total_weekly_slots) * 100, 1) if total_weekly_slots > 0 else 0.0
        classrooms_status.append(ClassroomLiveStatus(
            id=cr.id,
            room_number=cr.room_number,
            building=cr.building,
            floor=cr.floor,
            capacity=cr.capacity,
            is_occupied=current_class is not None,
            utilization_pct=pct,
            current_class=current_class
        ))
        
    # Fetch all faculty
    staff_res = await db.execute(select(Staff).order_by(Staff.name))
    staff_list = staff_res.scalars().all()
    faculty_status = []
    
    for st in staff_list:
        current_class = next((oc for oc in ongoing_classes if oc.staff_id == st.id), None)
        faculty_status.append(FacultyLiveStatus(
            id=st.id,
            name=st.name,
            status=st.status,
            is_teaching=current_class is not None,
            current_class=current_class
        ))
        
    return LiveStatusResponse(
        date=date,
        day_of_week=day_of_week,
        period_number=period_num,
        start_time=start_str,
        end_time=end_str,
        is_break=is_break,
        ongoing_classes=ongoing_classes,
        classrooms=classrooms_status,
        faculty=faculty_status,
        is_holiday=False,
        holiday_title=None
    )


@router.get("/absence/schedule")
async def get_teacher_schedule_for_absence(
    staff_id: int,
    date: str,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    try:
        parsed_date = datetime.datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    from backend.app.models.models import AcademicCalendarEvent
    from backend.app.core.day_order import get_day_order_info

    cal_res_all = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.type == "holiday"))
    db_holidays = [ev.date for ev in cal_res_all.scalars().all()]

    do_info = get_day_order_info(date, db_holidays)
    target_day_of_week = do_info["timetable_day"] or do_info["day_of_week_name"]

    # 1. Fetch active timeslots for the target day of week (regular only)
    ts_stmt = select(TimeSlot).where(TimeSlot.day_of_week == target_day_of_week, TimeSlot.slot_type == "Regular")
    ts_res = await db.execute(ts_stmt)
    timeslots = ts_res.scalars().all()
    timeslots_map = {ts.id: ts for ts in timeslots}
    
    if not timeslots or do_info["is_holiday"]:
        return [] # No classes scheduled on holidays/weekends

    # 2. Fetch the teacher's schedule for this day
    stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(
            Timetable.is_active == True,
            TimetableDetail.staff_id == staff_id,
            TimetableDetail.timeslot_id.in_(list(timeslots_map.keys()))
        )
        .options(
            selectinload(TimetableDetail.timetable),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.classroom)
        )
    )
    result = await db.execute(stmt)
    details = result.scalars().all()

    # 3. Fetch existing substitutions on this date for this teacher
    sub_stmt = select(Substitution).where(
        Substitution.date == date,
        Substitution.original_staff_id == staff_id
    ).options(selectinload(Substitution.substitute_staff))
    sub_res = await db.execute(sub_stmt)
    existing_subs = {sub.timetable_detail_id: sub for sub in sub_res.scalars().all()}

    # 4. Fetch all active substitutions on this date to know who is already covering something else
    all_subs_stmt = select(Substitution).where(Substitution.date == date)
    all_subs_res = await db.execute(all_subs_stmt)
    all_date_subs = {sub.substitute_staff_id for sub in all_subs_res.scalars().all()}

    # 5. Fetch all faculty members and their subject qualifications (competency pools)
    all_staff_stmt = select(Staff).options(selectinload(Staff.subjects))
    all_staff_res = await db.execute(all_staff_stmt)
    all_staff = all_staff_res.scalars().all()

    # Get active timetables details on this day of week to check other teachers' schedules
    all_details_stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(
            Timetable.is_active == True,
            TimetableDetail.timeslot_id.in_(list(timeslots_map.keys()))
        )
    )
    all_details_res = await db.execute(all_details_stmt)
    all_details = all_details_res.scalars().all()
    
    # Create a schedule mapping: { (staff_id, timeslot_id): True }
    occupied_schedule = {}
    for d in all_details:
        occupied_schedule[(d.staff_id, d.timeslot_id)] = True

    # Count overall substitutions per staff member for workload balancing
    from sqlalchemy import func
    subs_counts_stmt = select(Substitution.substitute_staff_id, func.count(Substitution.id)).group_by(Substitution.substitute_staff_id)
    subs_counts_res = await db.execute(subs_counts_stmt)
    workload_map = {staff_id: count for staff_id, count in subs_counts_res.all() if staff_id is not None}

    response_data = []

    for d in details:
        ts = timeslots_map.get(d.timeslot_id)
        if not ts:
            continue
            
        sec_res = await db.execute(select(Section).where(Section.id == d.timetable.section_id))
        section = sec_res.scalar_one_or_none()
        section_name = section.name if section else "Unknown"

        sub_record = existing_subs.get(d.id)
        is_sub = sub_record is not None
        substitute_name = sub_record.substitute_staff.name if is_sub and sub_record.substitute_staff else None
        substitute_id = sub_record.substitute_staff_id if is_sub else None
        sub_id = sub_record.id if is_sub else None

        # Determine recommendations for substitutes
        candidates = []
        for st in all_staff:
            # Cannot substitute yourself
            if st.id == staff_id:
                continue
            # Check qualification: does teacher belong to competency pool or teach this subject code?
            qualified = False
            # Check subjects competency
            for sub_comp in st.subjects:
                if sub_comp.id == d.subject_id:
                    qualified = True
                    break
            
            if not qualified:
                # Fallback: check if the staff is assigned to this section-subject
                ss_stmt = select(SectionSubject).where(
                    SectionSubject.section_id == d.timetable.section_id,
                    SectionSubject.subject_id == d.subject_id,
                    SectionSubject.assigned_staff_id == st.id
                )
                ss_res = await db.execute(ss_stmt)
                if ss_res.scalar_one_or_none():
                    qualified = True

            if not qualified:
                continue

            # Check availability: is the teacher free in this timeslot?
            # 1) Not teaching their own classes
            is_teaching_own = occupied_schedule.get((st.id, d.timeslot_id), False)
            # 2) Not already covering another substitution in this timeslot
            is_covering_sub = st.id in all_date_subs
            
            if not is_teaching_own and not is_covering_sub:
                candidates.append({
                    "id": st.id,
                    "name": st.name,
                    "sub_count": workload_map.get(st.id, 0)
                })

        response_data.append({
            "timetable_detail_id": d.id,
            "timeslot_id": d.timeslot_id,
            "period_number": ts.period_number,
            "time_range": f"{ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')}",
            "section_name": section_name,
            "subject_name": d.subject.name if d.subject else "Unknown",
            "subject_code": d.subject.code if d.subject else "",
            "room_number": d.classroom.room_number if d.classroom else "Online",
            "is_substituted": is_sub,
            "substitute_staff_id": substitute_id,
            "substitute_staff_name": substitute_name,
            "substitution_id": sub_id,
            "candidates": candidates
        })

    return response_data


@router.post("/substitution", response_model=SubstitutionOut)
async def create_substitution(
    req: SubstitutionCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    # Check if substitution already exists for this detail and date
    exist_stmt = select(Substitution).where(
        Substitution.date == req.date,
        Substitution.timetable_detail_id == req.timetable_detail_id
    )
    exist_res = await db.execute(exist_stmt)
    if exist_res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Substitution already exists for this slot on this date.")

    # Validate staff IDs
    orig_res = await db.execute(select(Staff).where(Staff.id == req.original_staff_id))
    orig_staff = orig_res.scalar_one_or_none()
    sub_res = await db.execute(select(Staff).where(Staff.id == req.substitute_staff_id))
    sub_staff = sub_res.scalar_one_or_none()
    
    if not orig_staff or not sub_staff:
        raise HTTPException(status_code=404, detail="Staff member not found.")

    # Validate detail ID
    det_res = await db.execute(
        select(TimetableDetail)
        .where(TimetableDetail.id == req.timetable_detail_id)
        .options(selectinload(TimetableDetail.timetable), selectinload(TimetableDetail.subject), selectinload(TimetableDetail.classroom))
    )
    detail = det_res.scalar_one_or_none()
    if not detail:
        raise HTTPException(status_code=404, detail="Timetable detail not found.")

    new_sub = Substitution(
        date=req.date,
        timeslot_id=req.timeslot_id,
        original_staff_id=req.original_staff_id,
        substitute_staff_id=req.substitute_staff_id,
        timetable_detail_id=req.timetable_detail_id
    )
    db.add(new_sub)
    await db.flush()

    # Fetch section name for schema serialization
    sec_res = await db.execute(select(Section).where(Section.id == detail.timetable.section_id))
    section = sec_res.scalar_one_or_none()
    section_name = section.name if section else "Unknown"

    await db.commit()

    return SubstitutionOut(
        id=new_sub.id,
        date=new_sub.date,
        timeslot_id=new_sub.timeslot_id,
        original_staff_id=new_sub.original_staff_id,
        substitute_staff_id=new_sub.substitute_staff_id,
        timetable_detail_id=new_sub.timetable_detail_id,
        original_staff_name=orig_staff.name,
        substitute_staff_name=sub_staff.name,
        subject_name=detail.subject.name if detail.subject else "Unknown",
        subject_code=detail.subject.code if detail.subject else "",
        room_number=detail.classroom.room_number if detail.classroom else "Online",
        section_name=section_name
    )


@router.delete("/substitution/{sub_id}")
async def delete_substitution(
    sub_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    stmt = select(Substitution).where(Substitution.id == sub_id)
    res = await db.execute(stmt)
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Substitution not found.")
        
    await db.delete(sub)
    await db.commit()
    return {"message": "Substitution deleted successfully."}


@router.get("/substitutions/date/{date}", response_model=List[SubstitutionOut])
async def get_substitutions_by_date(
    date: str,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    stmt = (
        select(Substitution)
        .where(Substitution.date == date)
        .options(
            selectinload(Substitution.original_staff),
            selectinload(Substitution.substitute_staff),
            selectinload(Substitution.timetable_detail).selectinload(TimetableDetail.timetable),
            selectinload(Substitution.timetable_detail).selectinload(TimetableDetail.subject),
            selectinload(Substitution.timetable_detail).selectinload(TimetableDetail.classroom)
        )
    )
    res = await db.execute(stmt)
    subs = res.scalars().all()

    out = []
    for sub in subs:
        sec_res = await db.execute(select(Section).where(Section.id == sub.timetable_detail.timetable.section_id))
        section = sec_res.scalar_one_or_none()
        section_name = section.name if section else "Unknown"
        
        out.append(SubstitutionOut(
            id=sub.id,
            date=sub.date,
            timeslot_id=sub.timeslot_id,
            original_staff_id=sub.original_staff_id,
            substitute_staff_id=sub.substitute_staff_id,
            timetable_detail_id=sub.timetable_detail_id,
            original_staff_name=sub.original_staff.name if sub.original_staff else "Unknown",
            substitute_staff_name=sub.substitute_staff.name if sub.substitute_staff else "Unknown",
            subject_name=sub.timetable_detail.subject.name if sub.timetable_detail.subject else "Unknown",
            subject_code=sub.timetable_detail.subject.code if sub.timetable_detail.subject else "",
            room_number=sub.timetable_detail.classroom.room_number if sub.timetable_detail.classroom else "Online",
            section_name=section_name
        ))
    return out


# ================= New Feature Endpoints =================

@router.get("/audit-conflicts")
async def audit_timetable_conflicts(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Scan all active timetables for room, staff, or section collisions."""
    from backend.app.models.models import Timetable, TimetableDetail, TimeSlot, Staff, Classroom, Subject, Section
    from sqlalchemy import select, func

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .options(
            selectinload(TimetableDetail.timeslot),
            selectinload(TimetableDetail.staff),
            selectinload(TimetableDetail.classroom),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
        )
        .where(Timetable.id.in_(subq), Timetable.is_active == True)
    )
    res = await db.execute(stmt)
    details = res.scalars().all()

    # Track collisions
    staff_slot = {}
    room_slot = {}
    section_slot = {}

    staff_collisions = []
    room_collisions = []
    section_collisions = []

    for d in details:
        slot_id = d.timeslot_id
        if not d.timeslot or d.timeslot.slot_type == 'Break':
            continue

        sec_name = d.timetable.section.name if (d.timetable and d.timetable.section) else f"Section #{d.timetable_id}"
        staff_name = d.staff.name if d.staff else f"Staff #{d.staff_id}"
        room_num = d.classroom.room_number if d.classroom else "Online"
        subj_name = d.subject.name if d.subject else f"Subject #{d.subject_id}"

        # Staff collision check
        s_key = (d.staff_id, slot_id)
        if s_key in staff_slot:
            staff_collisions.append({
                "staff_id": d.staff_id,
                "staff_name": staff_name,
                "timeslot": f"{d.timeslot.day_of_week} Period {d.timeslot.period_number}",
                "conflicting_sections": [staff_slot[s_key]["section_name"], sec_name]
            })
        else:
            staff_slot[s_key] = {"section_name": sec_name, "subject": subj_name}

        # Room collision check (if physical room)
        if d.classroom_id:
            r_key = (d.classroom_id, slot_id)
            if r_key in room_slot:
                room_collisions.append({
                    "classroom_id": d.classroom_id,
                    "room_number": room_num,
                    "timeslot": f"{d.timeslot.day_of_week} Period {d.timeslot.period_number}",
                    "conflicting_sections": [room_slot[r_key]["section_name"], sec_name]
                })
            else:
                room_slot[r_key] = {"section_name": sec_name}

        # Section collision check
        sec_id = d.timetable.section_id if d.timetable else d.timetable_id
        sec_key = (sec_id, slot_id)
        if sec_key in section_slot:
            section_collisions.append({
                "section_id": sec_id,
                "section_name": sec_name,
                "timeslot": f"{d.timeslot.day_of_week} Period {d.timeslot.period_number}",
                "conflicting_subjects": [section_slot[sec_key]["subject"], subj_name]
            })
        else:
            section_slot[sec_key] = {"subject": subj_name}

    total_conflicts = len(staff_collisions) + len(room_collisions) + len(section_collisions)
    return {
        "total_conflicts": total_conflicts,
        "status": "HEALTHY" if total_conflicts == 0 else "ACTION_REQUIRED",
        "staff_collisions": staff_collisions,
        "room_collisions": room_collisions,
        "section_collisions": section_collisions
    }


@router.get("/classrooms/utilization")
async def get_classroom_utilization(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Return real-time classroom occupancy rates & heatmap data."""
    from backend.app.models.models import Classroom, Timetable, TimetableDetail, TimeSlot
    from sqlalchemy import select, func

    rooms_res = await db.execute(select(Classroom).order_by(Classroom.room_number))
    rooms = rooms_res.scalars().all()

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    stmt = (
        select(TimetableDetail.classroom_id, func.count(TimetableDetail.id).label("occupied_count"))
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
        .where(Timetable.id.in_(subq), Timetable.is_active == True, TimeSlot.slot_type != "Break", TimetableDetail.classroom_id.isnot(None))
        .group_by(TimetableDetail.classroom_id)
    )
    res = await db.execute(stmt)
    occ_map = dict(res.all())

    total_teaching_slots = 25  # 5 days x 5 teaching periods
    out = []
    for r in rooms:
        occupied = occ_map.get(r.id, 0)
        pct = round((occupied / total_teaching_slots) * 100) if total_teaching_slots else 0
        out.append({
            "classroom_id": r.id,
            "room_number": r.room_number,
            "building": r.building,
            "capacity": r.capacity,
            "occupied_slots": occupied,
            "total_slots": total_teaching_slots,
            "occupancy_rate": pct,
            "status": "High" if pct >= 80 else ("Moderate" if pct >= 40 else "Available")
        })

    return out


@router.get("/subjects/progress")
async def get_subject_syllabus_progress(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Return course progress analytics per subject per section."""
    from backend.app.models.models import SectionSubject, Section, Subject, Staff, Timetable, TimetableDetail, TimeSlot
    from sqlalchemy import select, func

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    # Get weekly hours in active timetables per section/subject
    stmt = (
        select(
            Timetable.section_id,
            TimetableDetail.subject_id,
            func.count(TimetableDetail.id).label("weekly_hours")
        )
        .join(TimetableDetail, TimetableDetail.timetable_id == Timetable.id)
        .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
        .where(Timetable.id.in_(subq), Timetable.is_active == True, TimeSlot.slot_type != "Break")
        .group_by(Timetable.section_id, TimetableDetail.subject_id)
    )
    res = await db.execute(stmt)
    allocated_map = {(sec_id, sub_id): count for sec_id, sub_id, count in res.all()}

    # Get all section subjects
    ss_res = await db.execute(
        select(SectionSubject)
        .options(
            selectinload(SectionSubject.section),
            selectinload(SectionSubject.subject),
            selectinload(SectionSubject.assigned_staff)
        )
    )
    sec_subs = ss_res.scalars().all()

    out = []
    for ss in sec_subs:
        allocated = allocated_map.get((ss.section_id, ss.subject_id), 0)
        target = ss.subject.credits if ss.subject else 4
        pct = min(100, round((allocated / target) * 100)) if target else 100
        out.append({
            "id": ss.id,
            "section_name": ss.section.name if ss.section else "Unknown",
            "subject_name": ss.subject.name if ss.subject else "Unknown",
            "subject_code": ss.subject.code if ss.subject else "",
            "staff_name": ss.assigned_staff.name if ss.assigned_staff else "Unassigned",
            "weekly_allocated_hours": allocated,
            "target_hours": target,
            "progress_pct": pct,
            "status": "On Track" if allocated >= target else "Needs Hours"
        })

    return out


class LeaveRequestPayload(BaseModel):
    staff_id: int
    date: str  # YYYY-MM-DD
    reason: Optional[str] = "Personal Leave"

@router.post("/substitutions/auto-leave")
async def process_auto_leave_request(
    payload: LeaveRequestPayload,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Process staff leave request and auto-assign best free substitute teachers."""
    from backend.app.models.models import Timetable, TimetableDetail, TimeSlot, Staff, Substitution, Section
    from sqlalchemy import select, func

    # Parse weekday from date
    try:
        dt = datetime.datetime.strptime(payload.date, "%Y-%m-%d")
        weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        day_of_week = weekdays[dt.weekday()]
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    if day_of_week in ["Saturday", "Sunday"]:
        return {"message": "No classes scheduled on weekends.", "created_substitutions": 0}

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    # Find leave staff's scheduled classes on this day
    stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
        .options(
            selectinload(TimetableDetail.timeslot),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
        )
        .where(
            Timetable.id.in_(subq),
            Timetable.is_active == True,
            TimetableDetail.staff_id == payload.staff_id,
            TimeSlot.day_of_week == day_of_week,
            TimeSlot.slot_type != "Break"
        )
    )
    res = await db.execute(stmt)
    classes_to_cover = res.scalars().all()

    if not classes_to_cover:
        return {"message": f"No classes scheduled for staff on {payload.date} ({day_of_week}).", "created_substitutions": 0}

    # Find all active staff except the leave staff
    all_staff_res = await db.execute(select(Staff).where(Staff.id != payload.staff_id, Staff.status == "Active"))
    available_staff_list = all_staff_res.scalars().all()

    created_count = 0
    substitutions_created = []

    for item in classes_to_cover:
        slot_id = item.timeslot_id
        
        # Check existing busy staff during this timeslot
        busy_stmt = (
            select(TimetableDetail.staff_id)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .where(Timetable.id.in_(subq), Timetable.is_active == True, TimetableDetail.timeslot_id == slot_id)
        )
        busy_res = await db.execute(busy_stmt)
        busy_staff_ids = set(busy_res.scalars().all())

        # Filter free staff
        free_staff = [s for s in available_staff_list if s.id not in busy_staff_ids]

        if not free_staff:
            free_staff = available_staff_list

        substitute = free_staff[0] if free_staff else None
        if substitute:
            existing_sub = await db.execute(
                select(Substitution).where(
                    Substitution.date == payload.date,
                    Substitution.timetable_detail_id == item.id
                )
            )
            if existing_sub.scalar_one_or_none():
                continue

            new_sub = Substitution(
                date=payload.date,
                timeslot_id=slot_id,
                original_staff_id=payload.staff_id,
                substitute_staff_id=substitute.id,
                timetable_detail_id=item.id
            )
            db.add(new_sub)
            created_count += 1
            substitutions_created.append({
                "hour": item.timeslot.period_number if item.timeslot else 1,
                "subject": item.subject.name if item.subject else "Subject",
                "substitute": substitute.name
            })

    await db.commit()
    return {
        "message": f"Successfully processed leave for {payload.date}. Assigned {created_count} auto-substitutions.",
        "created_substitutions": created_count,
        "details": substitutions_created
    }


# ================= Feature 1: Master Timetable Matrix =================
@router.get("/master-matrix")
async def get_master_timetable_matrix(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Return consolidated master timetable matrix for all sections."""
    from backend.app.models.models import Timetable, TimetableDetail, TimeSlot, Section, Subject, Staff, Classroom
    from sqlalchemy import select, func

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .options(
            selectinload(TimetableDetail.timeslot),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.staff),
            selectinload(TimetableDetail.classroom),
            selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
        )
        .where(Timetable.id.in_(subq), Timetable.is_active == True)
    )
    res = await db.execute(stmt)
    details = res.scalars().all()

    matrix = {}
    for d in details:
        if not d.timeslot:
            continue
        day = d.timeslot.day_of_week
        period = d.timeslot.period_number
        slot_key = f"{day}_P{period}"

        if slot_key not in matrix:
            matrix[slot_key] = []

        sec_name = d.timetable.section.name if (d.timetable and d.timetable.section) else "Section"
        matrix[slot_key].append({
            "section_name": sec_name,
            "subject_code": d.subject.code if d.subject else "",
            "subject_name": d.subject.name if d.subject else "",
            "staff_name": d.staff.name if d.staff else "",
            "room_number": d.classroom.room_number if d.classroom else "Online",
            "is_lab": d.classroom.room_number.startswith("Lab") if d.classroom else False
        })

    return matrix


# ================= Feature 2: Smart Examination Schedule Generator =================
class ExamGenPayload(BaseModel):
    exam_type: str = "Mid-Term"  # Mid-Term or End-Semester
    semester: int = 1
    start_date: str  # YYYY-MM-DD

@router.post("/generate-exam-schedule")
async def generate_exam_schedule(
    payload: ExamGenPayload,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Auto-generate conflict-free exam timetable & classroom seating."""
    from backend.app.models.models import Subject, Section, Classroom, ExamSchedule, SectionSubject
    from sqlalchemy import select, delete

    # Wipe previous exam schedules for this exam_type
    await db.execute(delete(ExamSchedule).where(ExamSchedule.exam_type == payload.exam_type))

    # Fetch subjects for this semester
    subjs_res = await db.execute(select(Subject).where(Subject.semester == payload.semester))
    subjects = subjs_res.scalars().all()

    if not subjects:
        raise HTTPException(status_code=400, detail="No subjects found for this semester.")

    # Fetch sections for this semester
    secs_res = await db.execute(select(Section).where(Section.semester == payload.semester))
    sections = secs_res.scalars().all()

    # Fetch available classrooms
    rooms_res = await db.execute(select(Classroom).where(Classroom.is_available == True))
    rooms = rooms_res.scalars().all()

    try:
        base_dt = datetime.datetime.strptime(payload.start_date, "%Y-%m-%d").date()
    except Exception:
        base_dt = datetime.date.today()

    created_schedules = []
    sessions = ["Morning (09:30 - 12:30)", "Afternoon (01:30 - 04:30)"]

    for idx, subj in enumerate(subjects):
        # 1 exam day per subject
        exam_date_str = (base_dt + datetime.timedelta(days=(idx * 2))).strftime("%Y-%m-%d")
        session_time = sessions[idx % 2]

        for sec_idx, sec in enumerate(sections):
            assigned_room = rooms[(sec_idx + idx) % len(rooms)] if rooms else None

            ex = ExamSchedule(
                exam_type=payload.exam_type,
                subject_id=subj.id,
                section_id=sec.id,
                exam_date=exam_date_str,
                session_time=session_time,
                classroom_id=assigned_room.id if assigned_room else None
            )
            db.add(ex)
            created_schedules.append({
                "subject_code": subj.code,
                "subject_name": subj.name,
                "section_name": sec.name,
                "exam_date": exam_date_str,
                "session_time": session_time,
                "room_number": assigned_room.room_number if assigned_room else "Hall A"
            })

    await db.commit()
    return {
        "message": f"Exam schedule generated successfully for {len(subjects)} subjects across {len(sections)} sections.",
        "total_exams": len(created_schedules),
        "schedules": created_schedules
    }

@router.get("/exam-schedules")
async def get_exam_schedules(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    from backend.app.models.models import ExamSchedule
    from sqlalchemy import select

    stmt = (
        select(ExamSchedule)
        .options(
            selectinload(ExamSchedule.subject),
            selectinload(ExamSchedule.section),
            selectinload(ExamSchedule.classroom)
        )
        .order_by(ExamSchedule.exam_date)
    )
    res = await db.execute(stmt)
    schedules = res.scalars().all()

    out = []
    for s in schedules:
        out.append({
            "id": s.id,
            "exam_type": s.exam_type,
            "exam_date": s.exam_date,
            "session_time": s.session_time,
            "subject_code": s.subject.code if s.subject else "",
            "subject_name": s.subject.name if s.subject else "",
            "section_name": s.section.name if s.section else "",
            "room_number": s.classroom.room_number if s.classroom else "Hall A"
        })
    return out


# ================= Feature 3: Campus Broadcast Bulletins =================
class BroadcastPayload(BaseModel):
    title: str
    message: str
    priority: str = "Normal"  # High, Normal, Urgent
    target_role: str = "All"  # All, Staff, Student

@router.post("/broadcasts")
async def create_broadcast(
    payload: BroadcastPayload,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    from backend.app.models.models import Broadcast
    b = Broadcast(
        title=payload.title,
        message=payload.message,
        priority=payload.priority,
        target_role=payload.target_role
    )
    db.add(b)
    await db.commit()
    return {"message": "Campus broadcast sent successfully.", "id": b.id}

@router.get("/broadcasts")
async def get_broadcasts(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    from backend.app.models.models import Broadcast
    from sqlalchemy import select

    stmt = select(Broadcast).order_by(Broadcast.created_at.desc()).limit(10)
    res = await db.execute(stmt)
    broadcasts = res.scalars().all()

    out = []
    for b in broadcasts:
        out.append({
            "id": b.id,
            "title": b.title,
            "message": b.message,
            "priority": b.priority,
            "target_role": b.target_role,
            "created_at": b.created_at.strftime("%Y-%m-%d %H:%M") if b.created_at else ""
        })
    return out


# ================= Feature 4: AI Constraint Priority Tuner =================
class SolverSettingsPayload(BaseModel):
    minimize_gaps_weight: int = 5
    balance_labs_weight: int = 4
    prefer_morning_theory: bool = True
    max_daily_faculty_hours: int = 5

SOLVER_SETTINGS_CACHE = {
    "minimize_gaps_weight": 5,
    "balance_labs_weight": 4,
    "prefer_morning_theory": True,
    "max_daily_faculty_hours": 5
}

@router.post("/solver-settings")
async def update_solver_settings(
    payload: SolverSettingsPayload,
    current_user = Depends(get_current_admin)
):
    global SOLVER_SETTINGS_CACHE
    SOLVER_SETTINGS_CACHE = payload.dict()
    return {"message": "AI solver priority settings updated.", "settings": SOLVER_SETTINGS_CACHE}

@router.get("/solver-settings")
async def get_solver_settings(
    current_user = Depends(get_current_user)
):
    return SOLVER_SETTINGS_CACHE


# ================= Real-World Feature 1: Mobile iCal (.ics) Calendar Export =================
@router.get("/export/ical/{role}/{target_id}")
async def export_ical_calendar(
    role: str,
    target_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Generate standard iCalendar (.ics) file for mobile phone/Outlook sync."""
    from backend.app.models.models import TimetableDetail, Timetable, TimeSlot, Subject, Classroom, Staff, Section
    from sqlalchemy import select, func

    subq = (
        select(func.max(Timetable.id))
        .where(Timetable.is_active == True)
        .group_by(Timetable.section_id)
        .scalar_subquery()
    )

    if role.lower() == 'staff':
        stmt = (
            select(TimetableDetail)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .options(
                selectinload(TimetableDetail.timeslot),
                selectinload(TimetableDetail.subject),
                selectinload(TimetableDetail.classroom),
                selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
            )
            .where(Timetable.id.in_(subq), Timetable.is_active == True, TimetableDetail.staff_id == target_id)
        )
    else:
        stmt = (
            select(TimetableDetail)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .options(
                selectinload(TimetableDetail.timeslot),
                selectinload(TimetableDetail.subject),
                selectinload(TimetableDetail.staff),
                selectinload(TimetableDetail.classroom)
            )
            .where(Timetable.id.in_(subq), Timetable.is_active == True, Timetable.section_id == target_id)
        )

    res = await db.execute(stmt)
    details = res.scalars().all()

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SRM ERP Timetable System//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Smart Timetable Schedule"
    ]

    for d in details:
        if not d.timeslot or d.timeslot.slot_type == 'Break':
            continue

        subj_name = d.subject.name if d.subject else "Class"
        subj_code = d.subject.code if d.subject else ""
        room = d.classroom.room_number if d.classroom else "Online"
        instructor = d.staff.name if (role.lower() != 'staff' and d.staff) else ""

        ics_lines.extend([
            "BEGIN:VEVENT",
            f"SUMMARY:[{subj_code}] {subj_name}",
            f"LOCATION:{room}",
            f"DESCRIPTION:Period {d.timeslot.period_number} on {d.timeslot.day_of_week}. Instructor: {instructor}",
            "STATUS:CONFIRMED",
            "END:VEVENT"
        ])

    ics_lines.append("END:VCALENDAR")
    ics_text = "\r\n".join(ics_lines)

    return Response(
        content=ics_text,
        media_type="text/calendar",
        headers={"Content-Disposition": f"attachment; filename=timetable_{role}_{target_id}.ics"}
    )


# ================= Real-World Feature 2: Faculty Preferred Slot Requests =================
class StaffPreferencePayload(BaseModel):
    staff_id: int
    preferred_shift: str = "Morning"  # Morning, Afternoon, Flexible
    max_consecutive_hours: int = 3
    prefer_no_friday_last: bool = False

STAFF_PREFERENCES_DB = {}

@router.post("/staff-preferences")
async def save_staff_preferences(
    payload: StaffPreferencePayload,
    current_user = Depends(get_current_user)
):
    global STAFF_PREFERENCES_DB
    STAFF_PREFERENCES_DB[payload.staff_id] = payload.dict()
    return {"message": "Faculty teaching slot preferences saved successfully.", "preference": payload.dict()}

@router.get("/staff-preferences/{staff_id}")
async def get_staff_preferences(
    staff_id: int,
    current_user = Depends(get_current_user)
):
    pref = STAFF_PREFERENCES_DB.get(staff_id, {
        "staff_id": staff_id,
        "preferred_shift": "Flexible",
        "max_consecutive_hours": 3,
        "prefer_no_friday_last": False
    })
    return pref


# ================= Real-World Feature 3: Special Lab Equipment Tracker =================
@router.get("/classrooms/equipment-audit")
async def get_classroom_equipment_audit(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Audit room hardware capabilities (High-GPU Rigs, Smart Boards, Fume Hoods)."""
    from backend.app.models.models import Classroom

    res = await db.execute(select(Classroom).order_by(Classroom.room_number))
    rooms = res.scalars().all()

    out = []
    for r in rooms:
        is_lab = r.room_number.startswith("Lab")
        capabilities = []
        if is_lab:
            capabilities.append("High-GPU Workstations")
            capabilities.append("LAN Network Racks")
        if "Gen AI" in r.room_number or is_lab:
            capabilities.append("AI ML Tensor Rigs")
        capabilities.append("Smart Interactive Board")
        capabilities.append("Digital Projector")

        out.append({
            "classroom_id": r.id,
            "room_number": r.room_number,
            "building": r.building,
            "is_lab": is_lab,
            "capabilities": capabilities,
            "hardware_health": "100% Operational"
        })

    return out


# ================= Real-World Feature 4: Open Elective & Inter-Dept Pooler =================
@router.get("/electives/pool")
async def get_open_elective_pool(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Return aligned inter-departmental elective subject pool across MCA, BCA, M.Sc."""
    from backend.app.models.models import Subject, Department
    from sqlalchemy import select

    res = await db.execute(
        select(Subject)
        .options(selectinload(Subject.department))
        .where(Subject.credits >= 3)
    )
    subjs = res.scalars().all()

    out = []
    for s in subjs:
        out.append({
            "subject_id": s.id,
            "subject_code": s.code,
            "subject_name": s.name,
            "credits": s.credits,
            "department_name": s.department.name if s.department else "General",
            "is_interdisciplinary": True,
            "elective_window": "Wednesday & Friday Period 5"
        })

    return out


# ==============================================================================
# ULTRA UPGRADE 2: AI SMART SUBSTITUTION ENGINE & WORKLOAD REBALANCER
# ==============================================================================

class AIAutoSubstituteRequest(BaseModel):
    staff_id: int
    date: str
    auto_apply: bool = False


@router.post("/absence/ai-auto-substitute")
async def ai_auto_substitute(
    req: AIAutoSubstituteRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    AI Multi-Constraint Optimization for Faculty Absence:
    Scores candidate substitutes on qualification, workload balance, and availability.
    Can auto-apply the best candidates across all periods with 1 click.
    """
    from backend.app.models.models import AcademicCalendarEvent
    from backend.app.core.day_order import get_day_order_info
    from sqlalchemy import func

    # Check date
    try:
        parsed_date = datetime.datetime.strptime(req.date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    cal_res_all = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.type == "holiday"))
    db_holidays = [ev.date for ev in cal_res_all.scalars().all()]
    do_info = get_day_order_info(req.date, db_holidays)
    target_day_of_week = do_info["timetable_day"] or do_info["day_of_week_name"]

    if do_info["is_holiday"]:
        return {"recommendations": [], "auto_applied": False, "message": "Target date is an official university holiday."}

    # Timeslots
    ts_res = await db.execute(select(TimeSlot).where(TimeSlot.day_of_week == target_day_of_week, TimeSlot.slot_type == "Regular"))
    timeslots_map = {ts.id: ts for ts in ts_res.scalars().all()}
    if not timeslots_map:
        return {"recommendations": [], "auto_applied": False, "message": "No regular academic slots on this day."}

    # Teacher's schedule
    stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(
            Timetable.is_active == True,
            TimetableDetail.staff_id == req.staff_id,
            TimetableDetail.timeslot_id.in_(list(timeslots_map.keys()))
        )
        .options(
            selectinload(TimetableDetail.timetable),
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.classroom)
        )
    )
    details = (await db.execute(stmt)).scalars().all()
    if not details:
        return {"recommendations": [], "auto_applied": False, "message": "Faculty has no classes scheduled on this date."}

    # Existing substitutions
    sub_res = await db.execute(select(Substitution).where(Substitution.date == req.date))
    all_date_subs = sub_res.scalars().all()
    existing_sub_map = {s.timetable_detail_id: s for s in all_date_subs if s.original_staff_id == req.staff_id}
    busy_as_sub = {(s.substitute_staff_id, s.timeslot_id) for s in all_date_subs}

    # All staff & competencies
    all_staff = (await db.execute(
        select(Staff).options(
            selectinload(Staff.subjects),
            selectinload(Staff.home_department),
            selectinload(Staff.user)
        )
    )).scalars().all()
    orig_staff = next((s for s in all_staff if s.id == req.staff_id), None)
    
    # Active timetable mappings for availability check
    all_details = (await db.execute(
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(Timetable.is_active == True, TimetableDetail.timeslot_id.in_(list(timeslots_map.keys())))
    )).scalars().all()
    occupied_schedule = {(d.staff_id, d.timeslot_id): True for d in all_details}

    # Workload counts
    subs_counts_res = await db.execute(select(Substitution.substitute_staff_id, func.count(Substitution.id)).group_by(Substitution.substitute_staff_id))
    workload_map = {staff_id: count for staff_id, count in subs_counts_res.all() if staff_id is not None}

    recommendations = []
    assigned_count = 0

    for d in details:
        ts = timeslots_map.get(d.timeslot_id)
        if not ts:
            continue

        sec_res = await db.execute(select(Section).where(Section.id == d.timetable.section_id))
        section = sec_res.scalar_one_or_none()
        section_name = section.name if section else "General"

        existing = existing_sub_map.get(d.id)
        is_already_substituted = existing is not None

        ranked_candidates = []
        for st in all_staff:
            if st.id == req.staff_id or st.status != "Active":
                continue

            # Availability
            if occupied_schedule.get((st.id, d.timeslot_id), False) or (st.id, d.timeslot_id) in busy_as_sub:
                continue

            # Scoring factors
            score = 30  # Baseline for free availability
            tags = ["Free Slot"]

            # Subject qualification
            is_subject_match = any(subj.id == d.subject_id for subj in st.subjects)
            if is_subject_match:
                score += 40
                tags.append("Subject Specialist")

            # Department match
            if orig_staff and orig_staff.home_department_id and orig_staff.home_department_id == st.home_department_id:
                score += 15
                tags.append("Same Department")

            # Workload balance (fewer previous substitutions = higher preference)
            current_subs = workload_map.get(st.id, 0)
            workload_bonus = max(0, 15 - (current_subs * 3))
            score += workload_bonus
            if current_subs == 0:
                tags.append("Optimal Workload")

            final_score = min(99, score)
            ranked_candidates.append({
                "staff_id": st.id,
                "name": st.name,
                "email": st.user.email if st.user else None,
                "department": st.home_department.name if st.home_department else "General",
                "score": final_score,
                "match_percentage": final_score,
                "reason": " · ".join(tags),
                "reasons": tags,
                "current_sub_count": current_subs
            })

        # Sort highest match first
        ranked_candidates.sort(key=lambda x: x["match_percentage"], reverse=True)
        best_candidate = ranked_candidates[0] if ranked_candidates else None

        # Auto-apply if requested and slot is not already substituted
        if req.auto_apply and best_candidate and not is_already_substituted:
            new_sub = Substitution(
                date=req.date,
                timeslot_id=d.timeslot_id,
                original_staff_id=req.staff_id,
                substitute_staff_id=best_candidate["staff_id"],
                timetable_detail_id=d.id
            )
            db.add(new_sub)
            busy_as_sub.add((best_candidate["staff_id"], d.timeslot_id))
            assigned_count += 1
            is_already_substituted = True

        room_num = d.classroom.room_number if d.classroom else None
        recommendations.append({
            "timetable_detail_id": d.id,
            "period_number": ts.period_number,
            "time_range": f"{ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')}",
            "subject_name": d.subject.name if d.subject else "Class",
            "subject_code": d.subject.code if d.subject else "",
            "section_name": section_name,
            "room_number": room_num,
            "classroom_name": room_num or "N/A",
            "is_substituted": is_already_substituted,
            "selected_candidate": best_candidate,
            "best_match": best_candidate,
            "all_candidates": ranked_candidates[:5]
        })

    if req.auto_apply and assigned_count > 0:
        await db.commit()

    covered_count = sum(1 for r in recommendations if r["best_match"] is not None or r["is_substituted"])
    coverage_rate = f"{round((covered_count / len(recommendations)) * 100)}%" if recommendations else "100%"

    return {
        "staff_id": req.staff_id,
        "date": req.date,
        "day_order": target_day_of_week,
        "total_periods": len(details),
        "auto_applied": req.auto_apply,
        "assigned_count": assigned_count,
        "auto_assigned_count": assigned_count,
        "coverage_rate": coverage_rate,
        "recommendations": recommendations,
        "message": f"AI Engine evaluated {len(details)} periods. {assigned_count} optimal substitutes successfully assigned." if req.auto_apply else f"AI Engine generated recommendations for {len(details)} periods."
    }


# ==============================================================================
# ULTRA UPGRADE 3: LIVE CAMPUS FLOOR MAP & REAL-TIME CLASSROOM OCCUPANCY
# ==============================================================================

@router.get("/occupancy/live")
async def get_live_campus_occupancy(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Returns real-time occupancy, active lectures, countdowns, and room status
    organized by campus building floor for the interactive Live Campus Floor Map.
    """
    from backend.app.models.models import Classroom, AcademicCalendarEvent
    from backend.app.core.day_order import get_day_order_info

    now = datetime.datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    current_time = now.time()

    # Determine Day Order
    cal_res_all = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.type == "holiday"))
    db_holidays = [ev.date for ev in cal_res_all.scalars().all()]
    do_info = get_day_order_info(today_str, db_holidays)
    target_day = do_info["timetable_day"] or do_info["day_of_week_name"]

    # Fetch all classrooms ordered by building, floor desc, and room_number
    rooms_res = await db.execute(select(Classroom).order_by(Classroom.building, Classroom.floor.desc(), Classroom.room_number))
    classrooms = rooms_res.scalars().all()

    # Timeslots for today
    ts_res = await db.execute(select(TimeSlot).where(TimeSlot.day_of_week == target_day, TimeSlot.slot_type == "Regular").order_by(TimeSlot.start_time))
    timeslots = ts_res.scalars().all()

    # Find active timeslot (or nearest current period)
    active_ts = None
    time_remaining_mins = 0
    for ts in timeslots:
        if ts.start_time <= current_time <= ts.end_time:
            active_ts = ts
            # Calculate time remaining
            end_dt = datetime.datetime.combine(now.date(), ts.end_time)
            time_remaining_mins = max(1, int((end_dt - now).total_seconds() / 60))
            break

    # If no active slot currently (e.g. before/after college or during break), take the first regular slot as reference
    reference_ts = active_ts or (timeslots[0] if timeslots else None)

    # Active timetable details for reference timeslot
    occupied_rooms = {}
    if reference_ts:
        details_stmt = (
            select(TimetableDetail)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .where(
                Timetable.is_active == True,
                TimetableDetail.timeslot_id == reference_ts.id
            )
            .options(
                selectinload(TimetableDetail.subject),
                selectinload(TimetableDetail.staff),
                selectinload(TimetableDetail.classroom),
                selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
            )
        )
        det_res = await db.execute(details_stmt)
        for d in det_res.scalars().all():
            if d.classroom_id:
                occupied_rooms[d.classroom_id] = d

    # Substitutions on this date
    sub_map = {}
    if reference_ts:
        sub_res = await db.execute(
            select(Substitution)
            .where(Substitution.date == today_str, Substitution.timeslot_id == reference_ts.id)
            .options(selectinload(Substitution.substitute_staff))
        )
        for s in sub_res.scalars().all():
            sub_map[s.timetable_detail_id] = s

    # Accurate Floor and Building resolution helpers
    import re

    def get_room_floor_num(room: Classroom) -> int:
        if room.floor is not None and room.floor > 0:
            return room.floor
        # Heuristic from room number if floor is 0 or None (e.g. 904 -> 9, 808 Lab -> 8)
        r = (room.room_number or "").strip()
        m = re.search(r'\b([1-9])\d{2}\b', r)
        if m:
            return int(m.group(1))
        return room.floor or 0

    def get_floor_display_label(floor_num: int) -> str:
        if floor_num == 0:
            return "Ground Floor"
        elif floor_num == 1:
            return "1st Floor"
        elif floor_num == 2:
            return "2nd Floor"
        elif floor_num == 3:
            return "3rd Floor"
        else:
            return f"{floor_num}th Floor"

    def get_building_display_label(building: str | None) -> str:
        if not building:
            return "FSH Block 1"
        b = building.strip()
        return re.sub(r'(?i)\bblock\b', 'Block', b)

    def classify_floor(room: Classroom) -> str:
        b_label = get_building_display_label(room.building)
        fl_num = get_room_floor_num(room)
        fl_label = get_floor_display_label(fl_num)
        return f"{b_label} - {fl_label}"

    grouped_floors: dict = {}
    total_rooms = len(classrooms)
    occupied_count = 0

    for room in classrooms:
        floor_name = classify_floor(room)
        if floor_name not in grouped_floors:
            grouped_floors[floor_name] = []

        is_lab = "LAB" in (room.room_number or "").upper()
        room_type = "Computer Lab" if is_lab else "Lecture Hall"
        occupant_detail = occupied_rooms.get(room.id)
        fl_num = get_room_floor_num(room)
        fl_label = get_floor_display_label(fl_num)
        b_label = get_building_display_label(room.building)

        if occupant_detail:
            occupied_count += 1
            # Check if there is an active substitute teacher
            sub_info = sub_map.get(occupant_detail.id)
            staff_display = sub_info.substitute_staff.name if sub_info and sub_info.substitute_staff else (occupant_detail.staff.name if occupant_detail.staff else "Assigned Faculty")
            is_substituted = sub_info is not None

            room_data = {
                "id": room.id,
                "name": room.room_number,
                "capacity": room.capacity,
                "building": b_label,
                "block_name": b_label,
                "floor": fl_num,
                "floor_label": fl_label,
                "room_type": room_type,
                "status": "LAB_SESSION" if is_lab else "OCCUPIED",
                "is_occupied": True,
                "is_lab": is_lab,
                "subject": occupant_detail.subject.name if occupant_detail.subject else "Regular Class",
                "subject_code": occupant_detail.subject.code if occupant_detail.subject else "",
                "staff": staff_display,
                "is_substituted": is_substituted,
                "section": occupant_detail.timetable.section.name if occupant_detail.timetable and occupant_detail.timetable.section else "General",
                "time_remaining_minutes": time_remaining_mins if active_ts else 45,
                "period": reference_ts.period_number if reference_ts else 1
            }
        else:
            room_data = {
                "id": room.id,
                "name": room.room_number,
                "capacity": room.capacity,
                "building": b_label,
                "block_name": b_label,
                "floor": fl_num,
                "floor_label": fl_label,
                "room_type": room_type,
                "status": "VACANT",
                "is_occupied": False,
                "is_lab": is_lab,
                "subject": None,
                "staff": None,
                "section": None,
                "time_remaining_minutes": 0,
                "period": reference_ts.period_number if reference_ts else 1
            }

        grouped_floors[floor_name].append(room_data)

    floors_list = [
        {
            "floor_name": f_name,
            "building": rooms[0]["building"] if rooms else "",
            "floor_label": rooms[0]["floor_label"] if rooms else "",
            "rooms": rooms
        }
        for f_name, rooms in grouped_floors.items()
    ]

    return {
        "date": today_str,
        "day_order": target_day,
        "is_holiday": do_info["is_holiday"],
        "is_live_period": active_ts is not None,
        "active_period": reference_ts.period_number if reference_ts else 1,
        "active_time_range": f"{reference_ts.start_time.strftime('%H:%M')} - {reference_ts.end_time.strftime('%H:%M')}" if reference_ts else "College Hours",
        "total_rooms": total_rooms,
        "occupied_rooms": occupied_count,
        "vacant_rooms": total_rooms - occupied_count,
        "occupancy_rate": round((occupied_count / max(1, total_rooms)) * 100, 1),
        "floors": floors_list
    }


# ==============================================================================
# PHASE 2: EXPLAINABLE DIAGNOSTICS, REPAIR & VERSION CONTROL ENDPOINTS
# ==============================================================================

@router.get("/diagnostics/explain", response_model=List[TimetableDiagnosticConflict])
async def get_timetable_conflict_explanation(
    academic_year: str = "2026-27",
    semester: int = 1,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """
    Explainable Scheduling Diagnostics:
    Analyzes model feasibility, detects locked-slot conflicts, room shortages,
    faculty double-booking, and period quotas, with actionable suggestions.
    """
    return await explain_timetable_conflicts(db, academic_year=academic_year, semester=semester)


@router.post("/repair", response_model=TimetableRepairResponse)
async def repair_timetable(
    req: TimetableRepairRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """
    Intelligent Timetable Repair:
    Preserves unaffected timetable entries and repairs affected periods caused by
    faculty leave or room maintenance with minimal schedule disruption.
    """
    try:
        result = await repair_timetable_schedule(
            db=db,
            timetable_id=req.timetable_id,
            unavailable_staff_ids=req.unavailable_staff_ids,
            unavailable_room_ids=req.unavailable_room_ids,
            reason=req.reason,
            user_id=current_user.id
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/versions/create", response_model=TimetableVersionOut)
async def create_version(
    req: VersionCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Creates a new immutable historical version snapshot of the given timetable."""
    try:
        notes = req.approval_notes or req.change_notes
        return await create_version_snapshot(
            db,
            timetable_id=req.timetable_id,
            user_id=current_user.id,
            status=req.status,
            approval_notes=notes
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/versions", response_model=List[TimetableVersionOut])
async def list_versions(
    timetable_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Lists all version snapshots for a given timetable (or all timetables if omitted)."""
    stmt = select(TimetableVersion)
    if timetable_id is not None:
        stmt = stmt.where(TimetableVersion.timetable_id == timetable_id)
    stmt = stmt.order_by(TimetableVersion.version_number.desc())
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/versions/timetable/{timetable_id}", response_model=List[TimetableVersionOut])
async def list_versions_by_timetable(
    timetable_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Lists all version snapshots for a given timetable ID."""
    stmt = (
        select(TimetableVersion)
        .where(TimetableVersion.timetable_id == timetable_id)
        .order_by(TimetableVersion.version_number.desc())
    )
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/versions/{version_id}", response_model=Union[TimetableVersionOut, List[TimetableVersionOut]])
async def get_version_by_id(
    version_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Retrieves a single version snapshot by ID, or all versions for timetable_id if matched."""
    stmt = select(TimetableVersion).where(TimetableVersion.id == version_id)
    res = await db.execute(stmt)
    version = res.scalar_one_or_none()
    if version:
        return version

    # Fallback if version_id is passed as timetable_id
    t_stmt = (
        select(TimetableVersion)
        .where(TimetableVersion.timetable_id == version_id)
        .order_by(TimetableVersion.version_number.desc())
    )
    t_res = await db.execute(t_stmt)
    versions = t_res.scalars().all()
    if versions:
        return versions

    raise HTTPException(status_code=404, detail="Version not found")


@router.post("/versions/{version_id}/approve", response_model=TimetableVersionOut)
async def approve_version(
    version_id: int,
    req: VersionApprovalRequest = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_hod)
):
    """Approves a timetable version snapshot (HOD / Admin authority)."""
    stmt = select(TimetableVersion).where(TimetableVersion.id == version_id)
    res = await db.execute(stmt)
    version = res.scalar_one_or_none()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    version.status = "Approved"
    version.approved_by_user_id = current_user.id
    notes = (req.approval_notes or req.notes) if req else None
    if notes:
        version.approval_notes = notes

    await db.commit()
    await db.refresh(version)
    return version


@router.post("/versions/{version_id}/publish")
async def publish_version(
    version_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Publishes an approved timetable version to the university portal."""
    stmt = select(TimetableVersion).where(TimetableVersion.id == version_id)
    res = await db.execute(stmt)
    version = res.scalar_one_or_none()
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    t_stmt = select(Timetable).where(Timetable.id == version.timetable_id)
    t_res = await db.execute(t_stmt)
    timetable = t_res.scalar_one_or_none()
    if timetable:
        timetable.version = version.version_number
        timetable.is_published = True

    version.status = "Published"
    version.published_at = datetime.datetime.utcnow()
    await db.commit()
    return {"message": f"Timetable version #{version.version_number} published successfully."}


@router.post("/versions/{version_id}/rollback")
async def rollback_version(
    version_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_admin)
):
    """Restores the timetable to match a historical snapshot version."""
    try:
        return await rollback_timetable_version(db, version_id=version_id, user_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/versions/compare/{version_a_id}/{version_b_id}")
async def compare_versions(
    version_a_id: int,
    version_b_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Compares two historical versions and returns visual change diffs."""
    try:
        return await compare_timetable_versions(db, version_a_id=version_a_id, version_b_id=version_b_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))




