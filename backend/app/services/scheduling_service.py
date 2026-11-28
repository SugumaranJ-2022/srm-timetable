import json
from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.models import (
    Timetable, TimetableDetail, TimetableVersion, TimetableChangeLog,
    Section, Subject, Staff, Classroom, TimeSlot, SectionSubject,
    PreAllocatedSlot, staff_subject_association, User
)

async def explain_timetable_conflicts(
    db: AsyncSession,
    academic_year: str = "2026-27",
    semester: int = 1
) -> List[Dict[str, Any]]:
    """
    Explainable Scheduling Diagnostics:
    Inspects configuration, locked pre-allocated periods, room capacity,
    faculty competencies, and workload to explain why a timetable is infeasible
    or identify potential scheduling bottlenecks.
    """
    diagnostics = []

    # 1. Fetch relevant records
    sec_res = await db.execute(select(Section).where(Section.semester == semester))
    sections = sec_res.scalars().all()
    section_ids = [s.id for s in sections]

    cr_res = await db.execute(select(Classroom))
    classrooms = cr_res.scalars().all()
    classrooms_by_id = {c.id: c for c in classrooms}

    ts_res = await db.execute(select(TimeSlot))
    timeslots = ts_res.scalars().all()
    timeslots_by_id = {t.id: t for t in timeslots}

    pre_res = await db.execute(select(PreAllocatedSlot).where(PreAllocatedSlot.section_id.in_(section_ids)))
    pre_slots = pre_res.scalars().all()

    # 2. Check: Faculty Overlap in Pre-Allocated Locked Slots
    staff_slot_map = defaultdict(list)
    for ps in pre_slots:
        staff_slot_map[(ps.staff_id, ps.timeslot_id)].append(ps)

    for (stf_id, ts_id), ps_list in staff_slot_map.items():
        if len(ps_list) > 1:
            stf = (await db.execute(select(Staff).where(Staff.id == stf_id))).scalar_one_or_none()
            ts = timeslots_by_id.get(ts_id)
            sec_names = []
            for p in ps_list:
                s_obj = next((s for s in sections if s.id == p.section_id), None)
                if s_obj:
                    sec_names.append(s_obj.name)
            stf_name = stf.name if stf else f"Faculty #{stf_id}"
            ts_str = f"{ts.day_of_week} Period {ts.period_number}" if ts else f"Slot #{ts_id}"
            diagnostics.append({
                "category": "FacultyDoubleBooking",
                "severity": "CRITICAL",
                "affected_faculty": [stf_name],
                "affected_sections": sec_names,
                "affected_classrooms": [],
                "affected_timeslots": [ts_str],
                "explanation": f"{stf_name} is pre-allocated simultaneously to {len(sec_names)} classes ({', '.join(sec_names)}) at {ts_str}.",
                "suggested_actions": [
                    f"Unlock or reschedule {stf_name}'s pre-allocation in one of the conflicting sections ({', '.join(sec_names)}).",
                    "Assign an alternative qualified faculty member to one of the conflicting slots."
                ]
            })

    # 3. Check: Room Contention in Pre-Allocated Locked Slots
    room_slot_map = defaultdict(list)
    for ps in pre_slots:
        if ps.classroom_id:
            room_slot_map[(ps.classroom_id, ps.timeslot_id)].append(ps)

    for (r_id, ts_id), ps_list in room_slot_map.items():
        if len(ps_list) > 1:
            room = classrooms_by_id.get(r_id)
            ts = timeslots_by_id.get(ts_id)
            sec_names = [next((s.name for s in sections if s.id == p.section_id), f"Sec #{p.section_id}") for p in ps_list]
            r_num = room.room_number if room else f"Room #{r_id}"
            ts_str = f"{ts.day_of_week} Period {ts.period_number}" if ts else f"Slot #{ts_id}"
            diagnostics.append({
                "category": "RoomContention",
                "severity": "CRITICAL",
                "affected_faculty": [],
                "affected_sections": sec_names,
                "affected_classrooms": [r_num],
                "affected_timeslots": [ts_str],
                "explanation": f"Classroom {r_num} is locked to hold multiple sections ({', '.join(sec_names)}) concurrently at {ts_str}.",
                "suggested_actions": [
                    f"Change the room allocation for one of the sections to an available alternative.",
                    f"Reschedule one section's session to a different period."
                ]
            })

    # 4. Check: Homeroom Capacity vs Section Strength
    for s in sections:
        if s.classroom_id:
            room = classrooms_by_id.get(s.classroom_id)
            if not room:
                diagnostics.append({
                    "category": "InvalidClassroom",
                    "severity": "CRITICAL",
                    "affected_faculty": [],
                    "affected_sections": [s.name],
                    "affected_classrooms": [f"ID {s.classroom_id}"],
                    "affected_timeslots": [],
                    "explanation": f"Section {s.name} is mapped to a classroom (ID {s.classroom_id}) that does not exist in active registry.",
                    "suggested_actions": ["Reassign Section homeroom to an existing classroom."]
                })
            elif s.strength > room.capacity:
                diagnostics.append({
                    "category": "CapacityDeficit",
                    "severity": "CRITICAL",
                    "affected_faculty": [],
                    "affected_sections": [s.name],
                    "affected_classrooms": [room.room_number],
                    "affected_timeslots": [],
                    "explanation": f"Section {s.name} strength ({s.strength} students) exceeds homeroom {room.room_number} capacity ({room.capacity} seats).",
                    "suggested_actions": [
                        f"Reassign Section {s.name} to a larger lecture hall with capacity >= {s.strength}.",
                        f"Split section strength or adjust student enrollment."
                    ]
                })

    # 5. Check: Weekly Period Over-Allocation
    for s in sections:
        sec_pre = [ps for ps in pre_slots if ps.section_id == s.id]
        if len(sec_pre) > 25:
            diagnostics.append({
                "category": "PeriodQuotaOverflow",
                "severity": "CRITICAL",
                "affected_faculty": [],
                "affected_sections": [s.name],
                "affected_classrooms": [],
                "affected_timeslots": [],
                "explanation": f"Section {s.name} has {len(sec_pre)} locked pre-allocated slots, which exceeds the university weekly maximum of 25 teaching periods.",
                "suggested_actions": ["Remove redundant pre-allocated slots to fit within 25 weekly periods."]
            })

    # 6. Check: Faculty Workload Imbalance
    ss_res = await db.execute(select(SectionSubject).where(SectionSubject.section_id.in_(section_ids)))
    section_subjects = ss_res.scalars().all()

    sub_ids = list({ss.subject_id for ss in section_subjects})
    sub_models = (await db.execute(select(Subject).where(Subject.id.in_(sub_ids)))).scalars().all()
    sub_map = {sub.id: sub for sub in sub_models}

    faculty_loads = defaultdict(int)
    for ss in section_subjects:
        sub = sub_map.get(ss.subject_id)
        if sub:
            faculty_loads[ss.assigned_staff_id] += sub.credits

    for stf_id, total_credits in faculty_loads.items():
        if total_credits > 20:
            stf = (await db.execute(select(Staff).where(Staff.id == stf_id))).scalar_one_or_none()
            stf_name = stf.name if stf else f"Staff #{stf_id}"
            diagnostics.append({
                "category": "ExcessiveWorkload",
                "severity": "WARNING",
                "affected_faculty": [stf_name],
                "affected_sections": [],
                "affected_classrooms": [],
                "affected_timeslots": [],
                "explanation": f"{stf_name} has a scheduled weekly load of {total_credits} credit hours across assigned sections (guideline limit is 18-20 hrs).",
                "suggested_actions": [
                    f"Distribute some sections of courses taught by {stf_name} to other qualified faculty members.",
                    "Review department teaching workload balancing."
                ]
            })

    return diagnostics


async def create_version_snapshot(
    db: AsyncSession,
    timetable_id: int,
    user_id: Optional[int] = None,
    status: str = "Draft",
    approval_notes: Optional[str] = None
) -> TimetableVersion:
    """Creates an immutable version snapshot of the current timetable entries."""
    stmt = (
        select(Timetable)
        .where(Timetable.id == timetable_id)
        .options(selectinload(Timetable.details))
    )
    t_res = await db.execute(stmt)
    timetable = t_res.scalar_one_or_none()
    if not timetable:
        raise ValueError(f"Timetable #{timetable_id} not found.")

    # Find highest existing version number for this timetable
    v_res = await db.execute(
        select(TimetableVersion.version_number)
        .where(TimetableVersion.timetable_id == timetable_id)
        .order_by(TimetableVersion.version_number.desc())
    )
    highest_v = v_res.scalars().first() or 0
    next_v = highest_v + 1

    # Serialize timetable details snapshot
    details_data = []
    for d in timetable.details:
        details_data.append({
            "timeslot_id": d.timeslot_id,
            "subject_id": d.subject_id,
            "staff_id": d.staff_id,
            "classroom_id": d.classroom_id,
            "is_manual": getattr(d, "is_manual", False)
        })

    version_record = TimetableVersion(
        timetable_id=timetable_id,
        version_number=next_v,
        status=status,
        created_by_user_id=user_id,
        approved_by_user_id=user_id if status == "Approved" else None,
        approval_notes=approval_notes,
        snapshot_data=json.dumps(details_data),
        created_at=datetime.utcnow(),
        published_at=datetime.utcnow() if status == "Published" else None
    )
    db.add(version_record)
    timetable.version = next_v
    if status == "Published":
        timetable.is_published = True

    await db.commit()
    await db.refresh(version_record)
    return version_record


async def compare_timetable_versions(
    db: AsyncSession,
    version_a_id: int,
    version_b_id: int
) -> Dict[str, Any]:
    """Computes differences between two timetable versions."""
    va_res = await db.execute(select(TimetableVersion).where(TimetableVersion.id == version_a_id))
    va = va_res.scalar_one_or_none()
    vb_res = await db.execute(select(TimetableVersion).where(TimetableVersion.id == version_b_id))
    vb = vb_res.scalar_one_or_none()

    if not va or not vb:
        raise ValueError("One or both version snapshots could not be found.")

    data_a = {item["timeslot_id"]: item for item in json.loads(va.snapshot_data or "[]")}
    data_b = {item["timeslot_id"]: item for item in json.loads(vb.snapshot_data or "[]")}

    ts_res = await db.execute(select(TimeSlot))
    timeslots = {t.id: t for t in ts_res.scalars().all()}

    sub_res = await db.execute(select(Subject))
    subjects = {s.id: s.name for s in sub_res.scalars().all()}

    stf_res = await db.execute(select(Staff))
    staff_map = {s.id: s.name for s in stf_res.scalars().all()}

    cr_res = await db.execute(select(Classroom))
    rooms = {c.id: c.room_number for c in cr_res.scalars().all()}

    changes = []
    all_slot_ids = set(data_a.keys()) | set(data_b.keys())

    for slot_id in sorted(all_slot_ids):
        item_a = data_a.get(slot_id)
        item_b = data_b.get(slot_id)
        ts = timeslots.get(slot_id)
        ts_label = f"{ts.day_of_week} P{ts.period_number}" if ts else f"Slot #{slot_id}"

        if item_a and not item_b:
            changes.append({
                "timeslot_id": slot_id,
                "timeslot": ts_label,
                "change_type": "REMOVED",
                "old": {
                    "subject": subjects.get(item_a["subject_id"], "Unknown"),
                    "faculty": staff_map.get(item_a["staff_id"], "Unknown"),
                    "room": rooms.get(item_a["classroom_id"], "Online")
                },
                "new": None
            })
        elif item_b and not item_a:
            changes.append({
                "timeslot_id": slot_id,
                "timeslot": ts_label,
                "change_type": "ADDED",
                "old": None,
                "new": {
                    "subject": subjects.get(item_b["subject_id"], "Unknown"),
                    "faculty": staff_map.get(item_b["staff_id"], "Unknown"),
                    "room": rooms.get(item_b["classroom_id"], "Online")
                }
            })
        elif item_a and item_b and (item_a != item_b):
            changes.append({
                "timeslot_id": slot_id,
                "timeslot": ts_label,
                "change_type": "MODIFIED",
                "old": {
                    "subject": subjects.get(item_a["subject_id"], "Unknown"),
                    "faculty": staff_map.get(item_a["staff_id"], "Unknown"),
                    "room": rooms.get(item_a["classroom_id"], "Online")
                },
                "new": {
                    "subject": subjects.get(item_b["subject_id"], "Unknown"),
                    "faculty": staff_map.get(item_b["staff_id"], "Unknown"),
                    "room": rooms.get(item_b["classroom_id"], "Online")
                }
            })

    return {
        "version_a": {"id": va.id, "version_number": va.version_number, "status": va.status, "created_at": str(va.created_at)},
        "version_b": {"id": vb.id, "version_number": vb.version_number, "status": vb.status, "created_at": str(vb.created_at)},
        "total_changes": len(changes),
        "changes": changes
    }


async def rollback_timetable_version(
    db: AsyncSession,
    version_id: int,
    user_id: Optional[int] = None
) -> Dict[str, Any]:
    """Rolls back the active timetable entries to match a historical version snapshot."""
    v_res = await db.execute(select(TimetableVersion).where(TimetableVersion.id == version_id))
    version_rec = v_res.scalar_one_or_none()
    if not version_rec:
        raise ValueError(f"Version #{version_id} not found.")

    stmt = (
        select(Timetable)
        .where(Timetable.id == version_rec.timetable_id)
        .options(selectinload(Timetable.details))
    )
    t_res = await db.execute(stmt)
    timetable = t_res.scalar_one_or_none()
    if not timetable:
        raise ValueError("Parent timetable not found.")

    snapshot_items = json.loads(version_rec.snapshot_data or "[]")
    if not snapshot_items:
        raise ValueError("Snapshot data is empty, cannot rollback.")

    # Remove existing details
    for d in timetable.details:
        await db.delete(d)
    await db.flush()

    # Recreate details from snapshot
    restored_count = 0
    for item in snapshot_items:
        new_detail = TimetableDetail(
            timetable_id=timetable.id,
            timeslot_id=item["timeslot_id"],
            subject_id=item["subject_id"],
            staff_id=item["staff_id"],
            classroom_id=item.get("classroom_id"),
            is_manual=item.get("is_manual", False)
        )
        db.add(new_detail)
        restored_count += 1

    # Record change log
    log = TimetableChangeLog(
        timetable_id=timetable.id,
        timeslot_id=snapshot_items[0]["timeslot_id"] if snapshot_items else 1,
        changed_by_user_id=user_id,
        change_type="ROLLBACK",
        reason=f"Rolled back to version {version_rec.version_number}",
        timestamp=datetime.utcnow()
    )
    db.add(log)

    timetable.version = version_rec.version_number
    await db.commit()

    return {
        "success": True,
        "message": f"Successfully rolled back Timetable #{timetable.id} to version {version_rec.version_number}.",
        "restored_entries": restored_count,
        "version_number": version_rec.version_number
    }


async def repair_timetable_schedule(
    db: AsyncSession,
    timetable_id: int,
    unavailable_staff_ids: List[int],
    unavailable_room_ids: List[int],
    reason: str = "Faculty Leave / Room Maintenance",
    user_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Intelligent Timetable Repair:
    Preserves unaffected entries, identifies affected class sessions due to unavailable
    faculty or rooms, and finds valid replacement faculty (with subject competency and no clash)
    and replacement classrooms (with capacity >= section strength and no clash).
    Minimizes schedule disruption without violating hard constraints.
    """
    stmt = (
        select(Timetable)
        .where(Timetable.id == timetable_id)
        .options(selectinload(Timetable.details))
    )
    t_res = await db.execute(stmt)
    timetable = t_res.scalar_one_or_none()
    if not timetable:
        raise ValueError(f"Timetable #{timetable_id} not found.")

    sec_res = await db.execute(select(Section).where(Section.id == timetable.section_id))
    section = sec_res.scalar_one_or_none()

    # Create a pre-repair version snapshot first for audit & rollback safety
    await create_version_snapshot(db, timetable.id, user_id=user_id, status="Archived", approval_notes=f"Snapshot before repair: {reason}")

    # Fetch all other active details across other sections to prevent new clashes
    other_details_res = await db.execute(
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(Timetable.id != timetable_id, Timetable.is_active == True)
    )
    other_details = other_details_res.scalars().all()

    # Build busy sets per timeslot
    staff_busy_at_slot = defaultdict(set)
    room_busy_at_slot = defaultdict(set)
    for od in other_details:
        staff_busy_at_slot[od.timeslot_id].add(od.staff_id)
        if od.classroom_id:
            room_busy_at_slot[od.timeslot_id].add(od.classroom_id)

    # Fetch all classrooms
    cr_res = await db.execute(select(Classroom).where(Classroom.is_available == True))
    all_classrooms = cr_res.scalars().all()

    # Fetch all staff
    stf_res = await db.execute(select(Staff).where(Staff.status == "Active"))
    all_staff = stf_res.scalars().all()

    # Staff competencies mapping: subject_id -> list of qualified staff_ids
    comp_res = await db.execute(select(staff_subject_association))
    comp_map = defaultdict(list)
    for staff_id_val, sub_id_val in comp_res.fetchall():
        comp_map[sub_id_val].append(staff_id_val)

    repaired_changes = []
    unresolvable = []

    for detail in timetable.details:
        is_staff_affected = detail.staff_id in unavailable_staff_ids
        is_room_affected = detail.classroom_id is not None and detail.classroom_id in unavailable_room_ids

        if not (is_staff_affected or is_room_affected):
            continue  # Preserved unaffected entry!

        old_staff_id = detail.staff_id
        old_room_id = detail.classroom_id
        slot_id = detail.timeslot_id

        new_staff_id = old_staff_id
        new_room_id = old_room_id

        # 1. Repair Staff if affected
        if is_staff_affected:
            qualified_staff = comp_map.get(detail.subject_id, [])
            candidate_found = False
            for cand_id in qualified_staff:
                if cand_id in unavailable_staff_ids:
                    continue
                # Must not be busy teaching another section in this slot
                if cand_id in staff_busy_at_slot[slot_id]:
                    continue
                # Must not be teaching in another detail of the same section in this slot
                if any(d.staff_id == cand_id and d.timeslot_id == slot_id and d.id != detail.id for d in timetable.details):
                    continue

                new_staff_id = cand_id
                candidate_found = True
                break

            if not candidate_found:
                unresolvable.append({
                    "timeslot_id": slot_id,
                    "reason": f"No qualified substitute faculty available for subject #{detail.subject_id} without timetable clash."
                })
                continue

        # 2. Repair Room if affected
        if is_room_affected:
            candidate_room_found = False
            for cr in all_classrooms:
                if cr.id in unavailable_room_ids:
                    continue
                if cr.id in room_busy_at_slot[slot_id]:
                    continue
                if section and section.strength > cr.capacity:
                    continue
                # Match building if possible
                new_room_id = cr.id
                candidate_room_found = True
                break

            if not candidate_room_found:
                unresolvable.append({
                    "timeslot_id": slot_id,
                    "reason": f"No available classroom with sufficient capacity ({section.strength if section else 'required'}) found at this timeslot."
                })
                continue

        # Apply repair
        detail.staff_id = new_staff_id
        detail.classroom_id = new_room_id
        detail.is_manual = True

        # Log change
        change_log = TimetableChangeLog(
            timetable_id=timetable.id,
            timeslot_id=slot_id,
            changed_by_user_id=user_id,
            change_type="REPAIR",
            old_values=json.dumps({"staff_id": old_staff_id, "classroom_id": old_room_id}),
            new_values=json.dumps({"staff_id": new_staff_id, "classroom_id": new_room_id}),
            reason=reason,
            timestamp=datetime.utcnow()
        )
        db.add(change_log)

        repaired_changes.append({
            "timeslot_id": slot_id,
            "old_staff_id": old_staff_id,
            "new_staff_id": new_staff_id,
            "old_room_id": old_room_id,
            "new_room_id": new_room_id
        })

    # Save repaired snapshot
    new_version = await create_version_snapshot(
        db, timetable.id, user_id=user_id, status="UnderReview",
        approval_notes=f"Automated repair: {len(repaired_changes)} slots updated due to: {reason}"
    )

    await db.commit()

    return {
        "success": len(repaired_changes) > 0,
        "repaired_count": len(repaired_changes),
        "unresolvable_count": len(unresolvable),
        "changes": repaired_changes,
        "unresolvable": unresolvable,
        "new_version_number": new_version.version_number,
        "new_version_id": new_version.id
    }
