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
    SectionSubject, AcademicCalendarEvent,
    Substitution, staff_subject_association
)
from backend.app.core.day_order import get_day_order_info, ist_now, ist_today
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

    today_dt = ist_today()
    today_str = today_dt.strftime("%Y-%m-%d")
    cal_res = await db.execute(select(AcademicCalendarEvent).where(AcademicCalendarEvent.type == "holiday"))
    db_holidays = [ev.date for ev in cal_res.scalars().all()]
    do_info = get_day_order_info(today_str, db_holidays)
    current_day_name = do_info.get("timetable_day") or "Monday"

    # Scan for next upcoming class day if today is a holiday / weekend
    next_class_day_info = None
    curr_scan = today_dt + timedelta(days=1)
    for _ in range(14):
        cand = get_day_order_info(curr_scan.strftime("%Y-%m-%d"), db_holidays)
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
        "day order follow" in q_lower or
        ("today" in q_lower and ("order" in q_lower or "timetable" in q_lower)) or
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
                f"- **Academic Sessions**: Periods 1 to 6 (08:15 AM – 12:30 PM with institutional break 10:30 AM – 11:00 AM)\n\n"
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

    # Intent 2: Next Class / Next Period / Current Schedule
    elif (
        "next class" in q_lower or "current class" in q_lower or
        "next period" in q_lower or "current period" in q_lower or "which period" in q_lower or
        "next lecture" in q_lower or "current lecture" in q_lower or
        "my schedule" in q_lower or "my class" in q_lower or "my timetable" in q_lower or
        "today schedule" in q_lower or "today's period" in q_lower or "today period" in q_lower
    ):
        tool_executed = "get_next_class"
        now_time = ist_now().time()

        if do_info.get("is_holiday") or not do_info.get("day_order"):
            reason = "Weekend" if do_info.get("is_weekend") else "Official Academic Holiday"
            nxt_text = ""
            if next_class_day_info:
                nxt_text = f" The next instructional day is **{next_class_day_info['day_of_week_name']}, {next_class_day_info['date_str']}** (**Day Order {next_class_day_info['day_order']}** / {next_class_day_info['timetable_day']} schedule)."
            response_content = f"📅 Today ({today_str}) is a **{reason}**, so there are no periods scheduled today.{nxt_text}"
        elif user.role == "Student":
            stud_res = await db.execute(
                select(Student).where(Student.user_id == user.id).options(selectinload(Student.section))
            )
            student = stud_res.scalar_one_or_none()
            if student and student.section_id:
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
                    current_d = next((d for d in details if d.timeslot.start_time <= now_time <= d.timeslot.end_time), None)
                    next_d = next((d for d in details if d.timeslot.start_time > now_time), None)
                    lines = [f"📅 **{student.section.name}** — Today's Schedule ({current_day_name}, **DO-{do_info.get('day_order', 'I')}**):"]
                    if current_d:
                        ts = current_d.timeslot
                        lines.append(f"▶️ **Current Period (Period {ts.period_number}, {ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')})**: **{current_d.subject.name}** ({current_d.subject.code}) with *{current_d.staff.name}* in Room *{current_d.classroom.room_number if current_d.classroom else 'Online'}*")
                    if next_d:
                        ts = next_d.timeslot
                        lines.append(f"⏭️ **Next Period (Period {ts.period_number}, {ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')})**: **{next_d.subject.name}** ({next_d.subject.code}) with *{next_d.staff.name}* in Room *{next_d.classroom.room_number if next_d.classroom else 'Online'}*")
                    elif not current_d:
                        lines.append("✅ All scheduled periods for today have concluded.")
                    lines.append("\n**Full Day Lineup:**")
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
                    current_d = next((d for d in details if d.timeslot.start_time <= now_time <= d.timeslot.end_time), None)
                    next_d = next((d for d in details if d.timeslot.start_time > now_time), None)
                    lines = [f"Good day **{staff.name}**! Today is **{current_day_name}** (**DO-{do_info.get('day_order', 'I')}**):"]
                    if current_d:
                        ts = current_d.timeslot
                        sec = current_d.timetable.section if current_d.timetable else None
                        lines.append(f"▶️ **Current Period (Period {ts.period_number}, {ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')})**: **{sec.name if sec else 'Section'}** — *{current_d.subject.name}* in Room *{current_d.classroom.room_number if current_d.classroom else 'Online'}*")
                    if next_d:
                        ts = next_d.timeslot
                        sec = next_d.timetable.section if next_d.timetable else None
                        lines.append(f"⏭️ **Next Period (Period {ts.period_number}, {ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')})**: **{sec.name if sec else 'Section'}** — *{next_d.subject.name}* in Room *{next_d.classroom.room_number if next_d.classroom else 'Online'}*")
                    elif not current_d:
                        lines.append("✅ All your scheduled lectures for today have concluded.")
                    lines.append("\n**Your Today Lineup:**")
                    for d in details:
                        ts = d.timeslot
                        sec = d.timetable.section if d.timetable else None
                        lines.append(f"- **Period {ts.period_number}** ({ts.start_time.strftime('%H:%M')} - {ts.end_time.strftime('%H:%M')}): **{sec.name if sec else 'Section'}** — *{d.subject.name}* in Room *{d.classroom.room_number if d.classroom else 'Online'}*")
                    response_content = "\n".join(lines)
                else:
                    response_content = f"You have **no lectures scheduled** today on {current_day_name} (**DO-{do_info.get('day_order', 'I')}**). You have free periods available for research and office hours."
            else:
                response_content = "Staff profile not linked to this login account."
        else:
            ts_res = await db.execute(
                select(TimeSlot).where(TimeSlot.day_of_week == current_day_name).order_by(TimeSlot.period_number)
            )
            day_slots = ts_res.scalars().all()
            current_ts = next((t for t in day_slots if t.start_time <= now_time <= t.end_time), None)
            next_ts = next((t for t in day_slots if t.start_time > now_time and t.slot_type != "Break"), None)
            lines = [f"📅 **Today's Institutional Bell Schedule ({current_day_name}, DO-{do_info.get('day_order', 'I')})**:"]
            if current_ts:
                lines.append(f"▶️ **Current Slot**: **Period {current_ts.period_number}** ({current_ts.slot_type}, {current_ts.start_time.strftime('%H:%M')} - {current_ts.end_time.strftime('%H:%M')})")
            if next_ts:
                active_cnt = (await db.execute(
                    select(TimetableDetail)
                    .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
                    .where(Timetable.is_active == True, TimetableDetail.timeslot_id == next_ts.id)
                )).scalars().all()
                lines.append(f"⏭️ **Next Regular Period**: **Period {next_ts.period_number}** ({next_ts.start_time.strftime('%H:%M')} - {next_ts.end_time.strftime('%H:%M')}) — **{len(active_cnt)} section(s)** scheduled.")
            elif not current_ts:
                lines.append("✅ All academic periods for today have concluded.")
            lines.append("\nAs Administrator, you can view individual section or faculty schedules in **Timetable Editor** or **Live Campus Map**.")
            response_content = "\n".join(lines)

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
            lines = [f"📌 **Available Classrooms on {current_day_name} ({len(vacant_rooms)} vacant):**"]
            for r in vacant_rooms:
                bldg = r.building.replace('block', 'Block') if r.building else 'FSH Block'
                lines.append(f"- **Room {r.room_number}** — {bldg} · {fmt_fl(r.floor)} · Capacity: {r.capacity}")
            response_content = "\n".join(lines)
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
            lines = [f"📌 **Free Faculty Members on {current_day_name} (Period 1):**"]
            for s in free_staff:
                lines.append(f"- **{s.name}**")
            response_content = "\n".join(lines)
        else:
            response_content = f"All active faculty are engaged in teaching lectures on {current_day_name}."

    # Intent 5: Why did timetable generation fail / Conflict Diagnostics
    elif "why did" in q_lower or "fail" in q_lower or "conflict" in q_lower or "diagnostics" in q_lower or "infeasible" in q_lower:
        tool_executed = "explain_conflicts"
        if user.role in ["Admin", "SuperAdmin", "AcademicAdmin", "HOD"]:
            diagnostics = await explain_timetable_conflicts(db, semester=1)
            if diagnostics:
                lines = [f"⚠️ **Timetable Conflict & Room Diagnostics ({len(diagnostics)} bottlenecks detected):**"]
                for idx, d in enumerate(diagnostics[:3], 1):
                    lines.append(f"\n**{idx}. [{d['severity']}] {d['category']}**:")
                    lines.append(f"- *Issue*: {d['explanation']}")
                    if d.get("suggested_actions"):
                        lines.append(f"- *Recommended Action*: {d['suggested_actions'][0]}")
                response_content = "\n".join(lines)
            else:
                response_content = "✅ **Timetable & Room Status:**\n- All hard constraints are satisfied.\n- No faculty overlaps, homeroom mismatches, or room shortages detected."
        else:
            response_content = "📌 **Timetable Conflict Diagnostics:**\n- Detailed conflict and solver diagnostics are restricted to **Administrators** and **HODs**."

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
            lines = ["📌 **Faculty Workload Distribution (Top 5):**"]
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

    # Intent 8: Academic Calendar & Upcoming Holidays/Events
    elif "calendar" in q_lower or "holiday" in q_lower or "upcoming event" in q_lower or "events" in q_lower:
        tool_executed = "get_academic_calendar"
        cal_events_res = await db.execute(
            select(AcademicCalendarEvent)
            .where(AcademicCalendarEvent.date >= today_str)
            .order_by(AcademicCalendarEvent.date)
            .limit(8)
        )
        events = cal_events_res.scalars().all()
        if events:
            lines = [f"📅 **Upcoming Academic Calendar Events (from {today_str}):**"]
            for ev in events:
                lines.append(f"- **{ev.date}** [{ev.type.upper()}]: **{ev.title}**")
            response_content = "\n".join(lines)
        else:
            response_content = f"📅 **Academic Calendar:**\n- No upcoming events or holidays recorded from {today_str}."

    # Intent 9: Examination Schedule (Academic Calendar)
    elif "exam" in q_lower or "examination" in q_lower or "hall ticket" in q_lower:
        tool_executed = "get_examination_schedule"
        cal_exams_res = await db.execute(
            select(AcademicCalendarEvent)
            .where(AcademicCalendarEvent.type == "exam", AcademicCalendarEvent.date >= today_str)
            .order_by(AcademicCalendarEvent.date)
            .limit(6)
        )
        cal_exams = cal_exams_res.scalars().all()
        if cal_exams:
            lines = ["📌 **Scheduled Examination Dates (Academic Calendar):**"]
            for ev in cal_exams:
                lines.append(f"- **{ev.date}**: **{ev.title}**")
            response_content = "\n".join(lines)
        else:
            response_content = "📌 **Examination Schedule:**\n- No upcoming examination dates are currently scheduled on the Academic Calendar."

    # Intent 10: Substitution & Coverage Status
    elif "substitute" in q_lower or "substitution" in q_lower or "leave" in q_lower:
        tool_executed = "get_substitutions"
        if user.role in ["Admin", "SuperAdmin", "AcademicAdmin", "HOD", "Staff"]:
            sub_res = await db.execute(
                select(Substitution)
                .where(Substitution.date == today_str)
                .limit(10)
            )
            subs = sub_res.scalars().all()
            if subs:
                lines = [f"📌 **Active Substitutions for Today ({today_str}):**"]
                for sb in subs:
                    lines.append(f"- Slot #{sb.timeslot_id}: Staff #{sb.original_staff_id} covered by **Staff #{sb.substitute_staff_id}**")
                response_content = "\n".join(lines)
            else:
                response_content = f"✅ **Substitutions ({today_str}):**\n- No faculty substitutions recorded for today."
        else:
            response_content = "📌 **Substitution Details:**\n- Faculty substitution management is restricted to **Administrators**, **HODs**, and **Staff**."

    # Fallback response
    else:
        tool_executed = "general_knowledge"
        response_content = (
            f"📅 **SRM AI Academic Assistant — Available Questions:**\n"
            f"- **Today which day order follows?**\n"
            f"- **What is the next period?**\n"
            f"- **Which classrooms are available right now?**\n"
            f"- **Show free faculty members right now**\n"
            f"- **Are there any timetable conflicts or room shortages?**\n"
            f"- **Summarize faculty workload distribution**"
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
