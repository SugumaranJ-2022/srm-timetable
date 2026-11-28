from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, time
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user, get_current_staff, get_current_admin
from backend.app.models.models import RoomReservation, Classroom, TimeSlot, TimetableDetail, Timetable

router = APIRouter(prefix="/reservations", tags=["reservations"])

class ReservationCreateRequest(BaseModel):
    classroom_id: int
    date: str = Field(..., description="YYYY-MM-DD")
    start_time: str = Field(..., description="HH:MM:SS")
    end_time: str = Field(..., description="HH:MM:SS")
    purpose: str
    event_type: str = "Academic"  # Maintenance, Seminar, Workshop, Exam, Academic
    timeslot_id: Optional[int] = None

@router.post("")
async def create_room_reservation(
    req: ReservationCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Reserves a classroom or lab, checking for overlap against existing bookings."""
    # Verify classroom exists and is available
    cr_res = await db.execute(select(Classroom).where(Classroom.id == req.classroom_id))
    cr = cr_res.scalar_one_or_none()
    if not cr:
        raise HTTPException(status_code=404, detail="Classroom not found.")

    # Parse start and end times
    try:
        st_parts = [int(p) for p in req.start_time.split(":")]
        et_parts = [int(p) for p in req.end_time.split(":")]
        st_obj = time(st_parts[0], st_parts[1], st_parts[2] if len(st_parts) > 2 else 0)
        et_obj = time(et_parts[0], et_parts[1], et_parts[2] if len(et_parts) > 2 else 0)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid time format. Please use HH:MM or HH:MM:SS.")

    # Check for overlapping active reservations on the same date
    overlap_res = await db.execute(
        select(RoomReservation)
        .where(
            RoomReservation.classroom_id == req.classroom_id,
            RoomReservation.date == req.date,
            RoomReservation.status == "Active"
        )
    )
    existing_reservations = overlap_res.scalars().all()
    for er in existing_reservations:
        if not (et_obj <= er.start_time or st_obj >= er.end_time):
            raise HTTPException(
                status_code=400,
                detail=f"Overlap Conflict: Room {cr.room_number} is already reserved for '{er.purpose}' between {er.start_time} and {er.end_time} on {req.date}."
            )

    reservation = RoomReservation(
        classroom_id=req.classroom_id,
        reserved_by_user_id=current_user.id,
        date=req.date,
        start_time=st_obj,
        end_time=et_obj,
        purpose=req.purpose,
        event_type=req.event_type,
        timeslot_id=req.timeslot_id,
        status="Active",
        created_at=datetime.utcnow()
    )
    db.add(reservation)
    await db.commit()
    await db.refresh(reservation)

    return {
        "success": True,
        "reservation_id": reservation.id,
        "room_number": cr.room_number,
        "date": reservation.date,
        "purpose": reservation.purpose,
        "message": f"Classroom {cr.room_number} reserved successfully."
    }


@router.get("")
async def list_room_reservations(
    date: Optional[str] = None,
    classroom_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Lists active room and laboratory reservations."""
    query = (
        select(RoomReservation)
        .where(RoomReservation.status == "Active")
        .order_by(RoomReservation.date, RoomReservation.start_time)
        .options(selectinload(RoomReservation.classroom), selectinload(RoomReservation.reserved_by))
    )
    if date:
        query = query.where(RoomReservation.date == date)
    if classroom_id:
        query = query.where(RoomReservation.classroom_id == classroom_id)

    res = await db.execute(query)
    reservations = res.scalars().all()
    return [
        {
            "id": r.id,
            "classroom_id": r.classroom_id,
            "room_number": r.classroom.room_number if r.classroom else "Unknown",
            "building": r.classroom.building if r.classroom else "",
            "date": r.date,
            "start_time": str(r.start_time),
            "end_time": str(r.end_time),
            "purpose": r.purpose,
            "event_type": r.event_type,
            "reserved_by": r.reserved_by.email if r.reserved_by else "System",
            "status": r.status
        }
        for r in reservations
    ]


@router.delete("/{reservation_id}")
async def cancel_room_reservation(
    reservation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_staff)
):
    """Cancels a room reservation."""
    res = await db.execute(select(RoomReservation).where(RoomReservation.id == reservation_id))
    rev = res.scalar_one_or_none()
    if not rev:
        raise HTTPException(status_code=404, detail="Reservation not found.")

    rev.status = "Cancelled"
    await db.commit()
    return {"success": True, "message": f"Reservation #{reservation_id} has been cancelled."}
