import json
from collections import defaultdict
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.models import (
    AIAssistantConversation, AIAssistantMessage, User, Staff, Student,
    Section, Subject, Classroom, TimeSlot, Timetable, TimetableDetail,
    SectionSubject, staff_subject_association
)
from backend.app.core.day_order import get_day_order_info
from backend.app.services.scheduling_service import explain_timetable_conflicts
from backend.app.services.attendance_service import get_student_attendance_summary

async def process_ai_assistant_query(
    db: AsyncSession,
    user: User,
    conversation_id: Optional[int],
    query_text: str
) -> Dict[str, Any]:
    """
    Locally executable, deterministic, and explainable AI Academic Assistant.
    Executes role-authorized database tools without running arbitrary SQL or code.
    """
    # 1. Fetch or create conversation
    if conversation_id:
        conv_res = await db.execute(
            select(AIAssistantConversation)
            .where(AIAssistantConversation.id == conversation_id, AIAssistantConversation.user_id == user.id)
        )
        conversation = conv_res.scalar_one_or_none()
    else:
        conversation = None

    if not conversation:
        title_snippet = query_text.strip()[:40] + ("..." if len(query_text) > 40 else "")
        conversation = AIAssistantConversation(
            user_id=user.id,
            title=title_snippet,
            created_at=datetime.utcnow()
        )
        db.add(conversation)
        await db.flush()

    # Record User Message
    user_msg = AIAssistantMessage(
        conversation_id=conversation.id,
        sender="user",
        content=query_text,
        created_at=datetime.utcnow()
    )
    db.add(user_msg)

    # 2. Intent Classifier & Authorized Tool Dispatcher
    q_lower = query_text.lower().strip()
    tool_executed = None
    response_content = ""

    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")
    do_info = get_day_order_info(today_str)
    current_day_name = do_info.get("timetable_day") or "Monday"

    # Scan for next upcoming class day if today is a holiday / weekend
    next_class_day_info = None
    curr_scan = today_dt + timedelta(days=1)
    for _ in range(14):
        cand = get_day_order_info(curr_scan.strftime("%Y-%m-%d"))
        if cand.get("is_class_day") and cand.get("day_order"):
            next_class_day_info = cand
            break
        curr_scan += timedelta(days=1)

    is_day_order_query = (
        "day order" in q_lower or "day-order" in q_lower or "dayorder" in q_lower or
        "timetable day" in q_lower or "timetable-day" in q_lower or
        "do i" in q_lower or "do-i" in q_lower or "do ii" in q_lower or "do-ii" in q_lower or
        "do iii" in q_lower or "do-iii" in q_lower or "do iv" in q_lower or "do-iv" in q_lower or
        "do v" in q_lower or "do-v" in q_lower or
        "what day is today" in q_lower or "which day order" in q_lower or "order of today" in q_lower or
        ("today" in q_lower and ("order" in q_lower or "timetable" in q_lower or "day" in q_lower)) or
        ("what is" in q_lower and "day" in q_lower and ("order" in q_lower or "timetable" in q_lower))
    )

    # Intent 1: Day Order & Timetable Day
    if is_day_order_query:
        tool_executed = "get_day_order"
        do_val = do_info.get("day_order")
        is_hol = do_info.get("is_holiday")
        is_weekend = do_info.get("is_weekend")
        day_of_week = do_info.get("day_of_week_name")

        mapping_table = (
            "📌 **SRM Day Order to Timetable Day Reference**:\n"
            "- **Day Order I (DO-I)** ➔ **Monday** Timetable\n"
            "- **Day Order II (DO-II)** ➔ **Tuesday** Timetable\n"
            "- **Day Order III (DO-III)** ➔ **Wednesday** Timetable\n"
            "- **Day Order IV (DO-IV)** ➔ **Thursday** Timetable\n"
            "- **Day Order V (DO-V)** ➔ **Friday** Timetable"
        )

        if not is_hol and do_val:
            response_content = (
                f"📅 **Today's Academic Schedule ({day_of_week}, {today_str})**:\n"
                f"- **Current Day Order**: **Day Order {do_val}** (`DO-{do_val}`)\n"
                f"- **Timetable Day**: **{current_day_name}** schedule\n"
                f"- **Academic Sessions**: Periods 1 to 6 (08:30 AM – 03:45 PM with institutional break between Periods 3 and 4)\n\n"
                f"{mapping_table}"
            )
        else:
            reason = "Weekend" if is_weekend else "Official Academic Holiday"
            next_line = ""
            if next_class_day_info:
                nxt_date = next_class_day_info['date_str']
                nxt_day = next_class_day_info['day_of_week_name']
                nxt_do = next_class_day_info['day_order']
                nxt_tt = next_class_day_info['timetable_day']
                next_line = (
                    f"\n\n⏭️ **Next Upcoming Class Day**:\n"
                    f"- **Date**: **{nxt_day}, {nxt_date}**\n"
                    f"- **Day Order**: **Day Order {nxt_do}** (`DO-{nxt_do}`)\n"
                    f"- **Timetable Day**: Follows the **{nxt_tt}** schedule (Periods 1 to 6)"
                )
            response_content = (
                f"📅 **Today's Status ({day_of_week}, {today_str})**:\n"
                f"- **Academic Status**: **{reason}** (No instructional classes scheduled today).\n"
                f"- **Today's Day Order**: **None** (Day orders only cycle on instructional working days).\n"
                f"- **Today's Timetable Day**: **None** (Non-instructional day)."
                f"{next_line}\n\n"
                f"{mapping_table}"
            )

    # Intent 2: Next Class / Current Schedule
    elif "next class" in q_lower or "current class" in q_lower or "my schedule" in q_lower or "my class" in q_lower:
        tool_executed = "get_next_class"
        if user.role == "Student":
            stud_res = await db.execute(
                select(Student).where(Student.user_id == user.id).options(selectinload(Student.section))
            )
            student = stud_res.scalar_one_or_none()
            if student and student.section_id:
                # Find current day timetable entries
                stmt = (
                    select(TimetableDetail)
                    .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
                    .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
                    .where(
                        Timetable.section_id == student.section_id,
                        Timetable.is_active == True,
                        TimeSlot.day_of_week == current_day_name
                    )
                    .order_by(TimeSlot.period_number)
                    .options(selectinload(TimetableDetail.subject), selectinload(TimetableDetail.staff), selectinload(TimetableDetail.classroom), selectinload(TimetableDetail.timeslot))
                )
                details = (await db.execute(stmt)).scalars().all()
                if details:
                    lines = [f"Here is your upcoming class lineup for Section **{student.section.name}** today ({current_day_name}, DO-{do_info.get('day_order', 'I')}):"]
                    for d in details:
                        ts = d.timeslot
                        lines.append(f"- **Period {ts.period_number}** ({ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')}): **{d.subject.name}** ({d.subject.code}) by *{d.staff.name}* in Room *{d.classroom.room_number if d.classroom else 'Online'}*")
                    response_content = "\n".join(lines)
                else:
                    response_content = f"No active classes scheduled for Section {student.section.name} on {current_day_name}."
            else:
                response_content = "You are not currently enrolled in an active section. Please contact Academic Records."
        elif user.role in ["Staff", "HOD"]:
            stf_res = await db.execute(select(Staff).where(Staff.user_id == user.id))
            staff = stf_res.scalar_one_or_none()
            if staff:
                stmt = (
                    select(TimetableDetail)
                    .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
                    .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
                    .where(
                        TimetableDetail.staff_id == staff.id,
                        Timetable.is_active == True,
                        TimeSlot.day_of_week == current_day_name
                    )
                    .order_by(TimeSlot.period_number)
                    .options(selectinload(TimetableDetail.subject), selectinload(TimetableDetail.timetable).selectinload(Timetable.section), selectinload(TimetableDetail.classroom), selectinload(TimetableDetail.timeslot))
                )
                details = (await db.execute(stmt)).scalars().all()
                if details:
                    lines = [f"Good day **{staff.name}**! Here are your scheduled lectures for today ({current_day_name}):"]
                    for d in details:
                        ts = d.timeslot
                        sec = d.timetable.section if d.timetable else None
                        lines.append(f"- **Period {ts.period_number}** ({ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')}): **{sec.name if sec else 'Section'}** — *{d.subject.name}* in Room *{d.classroom.room_number if d.classroom else 'Online'}*")
                    response_content = "\n".join(lines)
                else:
                    response_content = f"You have **no lectures scheduled** today on {current_day_name}. You have free periods available for research and office hours."
            else:
                response_content = "Staff profile not linked to this login account."
        else:
            response_content = "As Administrator, you can view section and faculty schedules directly in the **Timetable Editor** or **Reports** tabs."

    # Intent 3: Available / Free Classrooms
    elif (("classroom" in q_lower or "room" in q_lower) and ("available" in q_lower or "free" in q_lower or "empty" in q_lower or "vacant" in q_lower)):
        tool_executed = "get_available_classrooms"
        # Find busy classrooms on current day period 1
        busy_rooms_res = await db.execute(
            select(TimetableDetail.classroom_id)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
            .where(
                Timetable.is_active == True,
                TimeSlot.day_of_week == current_day_name,
                TimeSlot.period_number == 1,
                TimetableDetail.classroom_id.isnot(None)
            )
        )
        busy_room_ids = set(busy_rooms_res.scalars().all())

        vacant_rooms_res = await db.execute(
            select(Classroom).where(
                Classroom.is_available == True,
                ~Classroom.id.in_(busy_room_ids) if busy_room_ids else True
            ).limit(10)
        )
        vacant_rooms = vacant_rooms_res.scalars().all()
        if vacant_rooms:
            def fmt_fl(fl):
                return "Ground Floor" if fl == 0 else f"{fl}{'st' if fl == 1 else 'nd' if fl == 2 else 'rd' if fl == 3 else 'th'} Floor"
            rooms_str = ", ".join([f"**{r.room_number}** ({r.building.replace('block', 'Block') if r.building else 'FSH Block'} · {fmt_fl(r.floor)} · Cap: {r.capacity})" for r in vacant_rooms])
            response_content = f"Currently on **{current_day_name}**, the following **{len(vacant_rooms)} classrooms** are vacant and available for study or bookings:\n\n{rooms_str}."
        else:
            response_content = f"All standard classrooms are occupied during current scheduled periods on {current_day_name}."

    # Intent 4: Free Faculty
    elif ("who is free" in q_lower or (("faculty" in q_lower or "teacher" in q_lower or "staff" in q_lower) and ("free" in q_lower or "available" in q_lower))):
        tool_executed = "get_free_faculty"
        busy_staff_res = await db.execute(
            select(TimetableDetail.staff_id)
            .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
            .join(TimeSlot, TimetableDetail.timeslot_id == TimeSlot.id)
            .where(
                Timetable.is_active == True,
                TimeSlot.day_of_week == current_day_name,
                TimeSlot.period_number == 1
            )
        )
        busy_staff_ids = set(busy_staff_res.scalars().all())

        free_staff_res = await db.execute(
            select(Staff).where(
                Staff.status == "Active",
                ~Staff.id.in_(busy_staff_ids) if busy_staff_ids else True
            ).limit(8)
        )
        free_staff = free_staff_res.scalars().all()
        if free_staff:
            staff_str = ", ".join([f"**{s.name}**" for s in free_staff])
            response_content = f"The following faculty members have no scheduled lectures on **{current_day_name} Period 1** and are available:\n\n{staff_str}."
        else:
            response_content = f"All active faculty are engaged in teaching lectures on {current_day_name}."

    # Intent 5: Why did timetable generation fail / Conflict Diagnostics
    elif "why did" in q_lower or "fail" in q_lower or "conflict" in q_lower or "diagnostics" in q_lower or "infeasible" in q_lower:
        tool_executed = "explain_conflicts"
        if user.role in ["Admin", "SuperAdmin", "AcademicAdmin", "HOD"]:
            diagnostics = await explain_timetable_conflicts(db, semester=1)
            if diagnostics:
                lines = [f"I analyzed the scheduling constraints and detected **{len(diagnostics)} potential bottlenecks**:"]
                for idx, d in enumerate(diagnostics[:3], 1):
                    lines.append(f"\n**{idx}. [{d['severity']}] {d['category']}**:")
                    lines.append(f"- *Issue*: {d['explanation']}")
                    if d.get("suggested_actions"):
                        lines.append(f"- *Recommended Action*: {d['suggested_actions'][0]}")
                response_content = "\n".join(lines)
            else:
                response_content = "All hard constraints are satisfied! No faculty overlaps, homeroom mismatches, or room contention detected."
        else:
            response_content = "Detailed conflict diagnostics and solver infeasibility analysis are restricted to Administrators and HODs."

    # Intent 6: Faculty Workload Summary
    elif "workload" in q_lower or "highest workload" in q_lower or "teaching hours" in q_lower:
        tool_executed = "get_workload_summary"
        stmt = (
            select(Staff.name, Subject.credits)
            .join(SectionSubject, Staff.id == SectionSubject.assigned_staff_id)
            .join(Subject, SectionSubject.subject_id == Subject.id)
        )
        res = await db.execute(stmt)
        load_map = defaultdict(int)
        for staff_name, credits in res.fetchall():
            load_map[staff_name] += credits

        sorted_loads = sorted(load_map.items(), key=lambda x: x[1], reverse=True)[:5]
        if sorted_loads:
            lines = ["Here are the top faculty members by weekly scheduled teaching load:"]
            for name, hrs in sorted_loads:
                lines.append(f"- **{name}**: **{hrs}** weekly periods")
            response_content = "\n".join(lines)
        else:
            response_content = "No faculty workload records found in active course allocations."

    # Intent 7: Student Attendance Summary
    elif "attendance" in q_lower or "shortage" in q_lower or "am i safe" in q_lower:
        tool_executed = "get_attendance_status"
        if user.role == "Student":
            stud_res = await db.execute(select(Student).where(Student.user_id == user.id))
            student = stud_res.scalar_one_or_none()
            if student:
                summary = await get_student_attendance_summary(db, student.id)
                pct = summary["overall_percentage"]
                warning = summary["shortage_warning"]
                response_content = f"Your overall attendance is **{pct}%** across {summary['total_sessions']} class sessions.\n\n"
                if warning:
                    response_content += f"⚠️ **Alert**: {warning}"
                else:
                    response_content += "✅ You meet the 75% minimum academic attendance threshold."
            else:
                response_content = "Student record not linked."
        else:
            response_content = "Attendance percentage queries are available for students. As Faculty / Admin, view section attendance under **Resource Registry**."

    # Fallback response
    else:
        tool_executed = "general_knowledge"
        response_content = (
            f"Hello! I am your **SRM AI Academic Assistant**. You can ask me:\n"
            f"- *'What is today's Day Order?'*\n"
            f"- *'What is my next class?'*\n"
            f"- *'Which classrooms are available?'*\n"
            f"- *'Which faculty are free now?'*\n"
            f"- *'Why did timetable generation fail?'*\n"
            f"- *'Which faculty have the highest workload?'*\n"
            f"- *'Check my attendance summary.'*"
        )

    # Record Assistant Message
    assistant_msg = AIAssistantMessage(
        conversation_id=conversation.id,
        sender="assistant",
        content=response_content,
        tool_calls=json.dumps({"tool": tool_executed, "timestamp": str(datetime.utcnow())}) if tool_executed else None,
        created_at=datetime.utcnow()
    )
    db.add(assistant_msg)
    conversation.updated_at = datetime.utcnow()
    await db.commit()

    return {
        "conversation_id": conversation.id,
        "message_id": assistant_msg.id,
        "sender": "assistant",
        "content": response_content,
        "reply": response_content,
        "tool_executed": tool_executed,
        "tool_called": tool_executed
    }
