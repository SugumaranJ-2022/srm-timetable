from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.models import (
    ClassSession, AttendanceRecord, AttendanceCorrection, Student,
    Section, Subject, Staff, User
)

async def create_or_get_class_session(
    db: AsyncSession,
    section_id: int,
    subject_id: int,
    staff_id: int,
    date: str,
    timeslot_id: int,
    topic_taught: Optional[str] = None,
    timetable_detail_id: Optional[int] = None
) -> ClassSession:
    """Gets an existing class session or initializes a new one for attendance marking."""
    stmt = (
        select(ClassSession)
        .where(
            ClassSession.section_id == section_id,
            ClassSession.subject_id == subject_id,
            ClassSession.date == date,
            ClassSession.timeslot_id == timeslot_id
        )
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()
    if session:
        if topic_taught:
            session.topic_taught = topic_taught
            await db.commit()
        return session

    session = ClassSession(
        section_id=section_id,
        subject_id=subject_id,
        staff_id=staff_id,
        date=date,
        timeslot_id=timeslot_id,
        topic_taught=topic_taught,
        timetable_detail_id=timetable_detail_id,
        status="Completed",
        conducted_at=datetime.utcnow()
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def mark_bulk_attendance(
    db: AsyncSession,
    session_id: int,
    records: List[Dict[str, Any]],
    marked_by_user_id: Optional[int] = None
) -> Dict[str, Any]:
    """Records or updates student attendance for a given class session."""
    sess_stmt = select(ClassSession).where(ClassSession.id == session_id)
    sess_res = await db.execute(sess_stmt)
    class_session = sess_res.scalar_one_or_none()
    if not class_session:
        raise ValueError(f"Class session #{session_id} not found.")

    marked_count = 0
    for rec in records:
        student_id = rec["student_id"]
        status_val = rec.get("status", "Present")
        remarks_val = rec.get("remarks")

        # Check if record already exists
        rec_stmt = select(AttendanceRecord).where(
            AttendanceRecord.session_id == session_id,
            AttendanceRecord.student_id == student_id
        )
        rec_res = await db.execute(rec_stmt)
        existing_rec = rec_res.scalar_one_or_none()

        if existing_rec:
            existing_rec.status = status_val
            existing_rec.remarks = remarks_val
            existing_rec.marked_by_user_id = marked_by_user_id
            existing_rec.marked_at = datetime.utcnow()
        else:
            new_rec = AttendanceRecord(
                session_id=session_id,
                student_id=student_id,
                status=status_val,
                remarks=remarks_val,
                marked_by_user_id=marked_by_user_id,
                marked_at=datetime.utcnow()
            )
            db.add(new_rec)
        marked_count += 1

    await db.commit()
    return {
        "success": True,
        "session_id": session_id,
        "records_processed": marked_count,
        "message": f"Successfully updated attendance for {marked_count} students."
    }


async def get_student_attendance_summary(
    db: AsyncSession,
    student_id: int
) -> Dict[str, Any]:
    """Calculates overall and course-wise attendance breakdown and shortage alerts."""
    stud_stmt = (
        select(Student)
        .where(Student.id == student_id)
        .options(selectinload(Student.user), selectinload(Student.section))
    )
    stud_res = await db.execute(stud_stmt)
    student = stud_res.scalar_one_or_none()
    if not student:
        raise ValueError(f"Student #{student_id} not found.")

    # Fetch all attendance records for this student
    records_stmt = (
        select(AttendanceRecord)
        .where(AttendanceRecord.student_id == student_id)
        .options(selectinload(AttendanceRecord.session))
    )
    rec_res = await db.execute(records_stmt)
    all_records = rec_res.scalars().all()

    total_sessions = len(all_records)
    attended_sessions = sum(1 for r in all_records if r.status in ["Present", "OnDuty"])
    overall_percentage = round((attended_sessions / max(1, total_sessions)) * 100, 1) if total_sessions > 0 else 100.0

    # Group by subject
    subjects_stmt = select(Subject)
    sub_res = await db.execute(subjects_stmt)
    subjects_map = {s.id: s for s in sub_res.scalars().all()}

    subject_counts = defaultdict(lambda: {"attended": 0, "total": 0})
    for r in all_records:
        sub_id = r.session.subject_id
        subject_counts[sub_id]["total"] += 1
        if r.status in ["Present", "OnDuty"]:
            subject_counts[sub_id]["attended"] += 1

    breakdown = []
    for sub_id, counts in subject_counts.items():
        sub = subjects_map.get(sub_id)
        sub_tot = counts["total"]
        sub_att = counts["attended"]
        pct = round((sub_att / max(1, sub_tot)) * 100, 1)
        breakdown.append({
            "subject_id": sub_id,
            "subject_name": sub.name if sub else f"Subject #{sub_id}",
            "subject_code": sub.code if sub else "",
            "attended": sub_att,
            "total": sub_tot,
            "percentage": pct,
            "is_shortage": pct < 75.0
        })

    return {
        "student_id": student.id,
        "register_number": student.register_number,
        "email": student.user.email if student.user else "",
        "section_name": student.section.name if student.section else "Unknown",
        "total_sessions": total_sessions,
        "attended_sessions": attended_sessions,
        "overall_percentage": overall_percentage,
        "is_shortage": overall_percentage < 75.0,
        "shortage_warning": "Warning: Attendance is below 75% requirement. You may be ineligible for semester examinations." if overall_percentage < 75.0 else None,
        "subject_breakdown": breakdown
    }


async def get_section_attendance_report(
    db: AsyncSession,
    section_id: int
) -> Dict[str, Any]:
    """Generates a comprehensive section attendance summary for HOD & Administrators."""
    sec_stmt = (
        select(Section)
        .where(Section.id == section_id)
        .options(selectinload(Section.students).selectinload(Student.user))
    )
    sec_res = await db.execute(sec_stmt)
    section = sec_res.scalar_one_or_none()
    if not section:
        raise ValueError(f"Section #{section_id} not found.")

    student_summaries = []
    shortage_students = []
    total_pct_sum = 0.0

    for stud in section.students:
        summary = await get_student_attendance_summary(db, stud.id)
        student_summaries.append(summary)
        total_pct_sum += summary["overall_percentage"]
        if summary["is_shortage"]:
            shortage_students.append({
                "student_id": stud.id,
                "register_number": stud.register_number,
                "email": stud.user.email if stud.user else "",
                "overall_percentage": summary["overall_percentage"]
            })

    class_average = round(total_pct_sum / max(1, len(section.students)), 1) if section.students else 100.0

    return {
        "section_id": section.id,
        "section_name": section.name,
        "program": section.program,
        "total_students": len(section.students),
        "class_average_percentage": class_average,
        "shortage_count": len(shortage_students),
        "shortage_students": shortage_students,
        "students": student_summaries
    }


async def submit_attendance_correction_request(
    db: AsyncSession,
    student_id: int,
    record_id: int,
    requested_status: str,
    reason: str
) -> AttendanceCorrection:
    """Submits a formal student request to correct an erroneous attendance mark."""
    rec_stmt = select(AttendanceRecord).where(AttendanceRecord.id == record_id, AttendanceRecord.student_id == student_id)
    rec_res = await db.execute(rec_stmt)
    record = rec_res.scalar_one_or_none()
    if not record:
        raise ValueError("Attendance record not found or does not belong to this student.")

    correction = AttendanceCorrection(
        record_id=record_id,
        requested_by_student_id=student_id,
        previous_status=record.status,
        requested_status=requested_status,
        reason=reason,
        status="Pending",
        created_at=datetime.utcnow()
    )
    db.add(correction)
    await db.commit()
    await db.refresh(correction)
    return correction


async def review_attendance_correction(
    db: AsyncSession,
    correction_id: int,
    reviewer_user_id: int,
    status_decision: str,  # Approved or Rejected
    review_comment: Optional[str] = None
) -> AttendanceCorrection:
    """Reviews and updates an attendance correction request (Faculty / HOD action)."""
    stmt = (
        select(AttendanceCorrection)
        .where(AttendanceCorrection.id == correction_id)
        .options(selectinload(AttendanceCorrection.record))
    )
    res = await db.execute(stmt)
    correction = res.scalar_one_or_none()
    if not correction:
        raise ValueError(f"Correction request #{correction_id} not found.")

    correction.status = status_decision
    correction.reviewed_by_user_id = reviewer_user_id
    correction.review_comment = review_comment
    correction.updated_at = datetime.utcnow()

    # If approved, update underlying record
    if status_decision == "Approved":
        correction.record.status = correction.requested_status
        correction.record.remarks = f"Corrected via Request #{correction_id}: {review_comment or 'Approved'}"

    await db.commit()
    await db.refresh(correction)
    return correction
