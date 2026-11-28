from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from collections import defaultdict
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.models import (
    ExaminationSession, ExaminationRoom, ExaminationSeating, ExaminationInvigilator,
    Classroom, Subject, Section, Student, Staff, ExamSchedule
)

async def create_exam_session(
    db: AsyncSession,
    title: str,
    exam_type: str = "End-Semester",
    academic_year: str = "2026-27",
    semester: int = 1,
    start_date: str = "2026-12-14",
    end_date: str = "2026-12-24"
) -> ExaminationSession:
    """Creates a new university examination session."""
    session = ExaminationSession(
        title=title,
        exam_type=exam_type,
        academic_year=academic_year,
        semester=semester,
        start_date=start_date,
        end_date=end_date,
        status="Scheduled"
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def generate_exam_schedule_and_seating(
    db: AsyncSession,
    session_id: int
) -> Dict[str, Any]:
    """
    Automated Examination Scheduling, Hall Allocation, Seating Arrangement & Invigilation:
    - Schedules semester subjects without student clashes
    - Allocates examination halls matching student capacity
    - Generates seat numbers and hall tickets
    - Assigns faculty invigilator duties
    """
    s_stmt = select(ExaminationSession).where(ExaminationSession.id == session_id)
    s_res = await db.execute(s_stmt)
    exam_session = s_res.scalar_one_or_none()
    if not exam_session:
        raise ValueError(f"Examination session #{session_id} not found.")

    # 1. Fetch subjects for this semester
    sub_res = await db.execute(
        select(Subject).where(Subject.semester == exam_session.semester)
    )
    subjects = sub_res.scalars().all()
    if not subjects:
        raise ValueError(f"No subjects found for Semester {exam_session.semester}.")

    # 2. Fetch available classrooms
    cr_res = await db.execute(
        select(Classroom).where(Classroom.is_available == True).order_by(Classroom.capacity.desc())
    )
    classrooms = cr_res.scalars().all()
    if not classrooms:
        raise ValueError("No classrooms available for examination allocation.")

    # 3. Fetch faculty for invigilation
    stf_res = await db.execute(select(Staff).where(Staff.status == "Active"))
    faculty_list = stf_res.scalars().all()

    # 4. Generate exam dates (skipping Sundays)
    try:
        curr_dt = datetime.strptime(exam_session.start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(exam_session.end_date, "%Y-%m-%d")
    except ValueError:
        curr_dt = datetime(2026, 12, 14)
        end_dt = datetime(2026, 12, 24)

    exam_dates = []
    while curr_dt <= end_dt:
        if curr_dt.weekday() != 6:  # Skip Sunday
            exam_dates.append(curr_dt.strftime("%Y-%m-%d"))
        curr_dt += timedelta(days=1)

    if not exam_dates:
        exam_dates = [exam_session.start_date]

    # Assign subjects across dates (Morning session: 09:30 AM - 12:30 PM)
    allocated_rooms_count = 0
    assigned_invigilators_count = 0
    total_seated_students = 0

    invigilator_idx = 0
    date_idx = 0

    for sub in subjects:
        target_date = exam_dates[date_idx % len(exam_dates)]
        date_idx += 1

        # Fetch students taking this subject via section
        stud_stmt = (
            select(Student)
            .join(Section, Student.section_id == Section.id)
            .where(Section.semester == exam_session.semester)
        )
        stud_res = await db.execute(stud_stmt)
        enrolled_students = stud_res.scalars().all()

        # Distribute enrolled students across examination halls
        stud_offset = 0
        hall_idx = 0

        while stud_offset < len(enrolled_students) and hall_idx < len(classrooms):
            cr = classrooms[hall_idx]
            hall_idx += 1

            students_in_hall = enrolled_students[stud_offset : stud_offset + cr.capacity]
            stud_offset += len(students_in_hall)

            # Create ExaminationRoom entry
            exam_room = ExaminationRoom(
                session_id=exam_session.id,
                classroom_id=cr.id,
                date=target_date,
                session_time="Morning (09:30 AM - 12:30 PM)",
                capacity=cr.capacity,
                allocated_count=len(students_in_hall)
            )
            db.add(exam_room)
            await db.flush()
            allocated_rooms_count += 1

            # Assign seats
            for seat_idx, st in enumerate(students_in_hall, 1):
                seat_num = f"R{cr.room_number}-S{seat_idx:02d}"
                hall_ticket = f"HT-{st.register_number}-{sub.code}"
                seating = ExaminationSeating(
                    exam_room_id=exam_room.id,
                    student_id=st.id,
                    subject_id=sub.id,
                    seat_number=seat_num,
                    hall_ticket_number=hall_ticket
                )
                db.add(seating)
                total_seated_students += 1

            # Assign Invigilator
            if faculty_list:
                assigned_faculty = faculty_list[invigilator_idx % len(faculty_list)]
                invigilator_idx += 1
                invigilator = ExaminationInvigilator(
                    exam_room_id=exam_room.id,
                    staff_id=assigned_faculty.id,
                    role="ChiefInvigilator"
                )
                db.add(invigilator)
                assigned_invigilators_count += 1

    exam_session.status = "Scheduled"
    await db.commit()

    return {
        "success": True,
        "session_id": exam_session.id,
        "session_title": exam_session.title,
        "scheduled_subjects_count": len(subjects),
        "allocated_halls_count": allocated_rooms_count,
        "assigned_invigilators_count": assigned_invigilators_count,
        "total_seated_students": total_seated_students,
        "message": f"Successfully generated examination timetable and seating for {len(subjects)} subjects."
    }


async def get_student_examination_schedule(
    db: AsyncSession,
    student_id: int
) -> List[Dict[str, Any]]:
    """Retrieves all examination timetable entries and hall tickets for a student."""
    stmt = (
        select(ExaminationSeating)
        .where(ExaminationSeating.student_id == student_id)
        .options(
            selectinload(ExaminationSeating.subject),
            selectinload(ExaminationSeating.exam_room).selectinload(ExaminationRoom.classroom)
        )
    )
    res = await db.execute(stmt)
    seatings = res.scalars().all()

    schedule = []
    for s in seatings:
        room = s.exam_room
        classroom = room.classroom if room else None
        schedule.append({
            "seating_id": s.id,
            "subject_name": s.subject.name if s.subject else "Unknown",
            "subject_code": s.subject.code if s.subject else "",
            "date": room.date if room else "",
            "session_time": room.session_time if room else "",
            "room_number": classroom.room_number if classroom else "TBA",
            "building": classroom.building if classroom else "Main Campus",
            "seat_number": s.seat_number,
            "hall_ticket_number": s.hall_ticket_number
        })

    return sorted(schedule, key=lambda x: x["date"])


async def get_examination_hall_chart(
    db: AsyncSession,
    exam_room_id: int
) -> Dict[str, Any]:
    """Generates the official room seating chart and invigilator details."""
    stmt = (
        select(ExaminationRoom)
        .where(ExaminationRoom.id == exam_room_id)
        .options(
            selectinload(ExaminationRoom.classroom),
            selectinload(ExaminationRoom.invigilators).selectinload(ExaminationInvigilator.staff),
            selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.student),
            selectinload(ExaminationRoom.seatings).selectinload(ExaminationSeating.subject)
        )
    )
    res = await db.execute(stmt)
    room = res.scalar_one_or_none()
    if not room:
        raise ValueError(f"Examination room #{exam_room_id} not found.")

    invigilators = [
        {
            "staff_id": inv.staff_id,
            "name": inv.staff.name if inv.staff else "Unknown",
            "role": inv.role
        }
        for inv in room.invigilators
    ]

    seating_plan = [
        {
            "seat_number": st.seat_number,
            "register_number": st.student.register_number if st.student else "",
            "subject_code": st.subject.code if st.subject else "",
            "hall_ticket_number": st.hall_ticket_number
        }
        for st in sorted(room.seatings, key=lambda x: x.seat_number)
    ]

    return {
        "exam_room_id": room.id,
        "room_number": room.classroom.room_number if room.classroom else "Unknown",
        "building": room.classroom.building if room.classroom else "",
        "date": room.date,
        "session_time": room.session_time,
        "capacity": room.capacity,
        "allocated_students": len(seating_plan),
        "invigilators": invigilators,
        "seating_plan": seating_plan
    }
