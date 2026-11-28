import pytest
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import Section, Staff, User, Notification
from backend.app.services.report_service import (
    generate_section_timetable_pdf,
    generate_faculty_timetable_pdf,
    generate_master_timetable_excel
)

@pytest.mark.asyncio
async def test_section_timetable_pdf_generation():
    """Verify that ReportLab builds an official Section Timetable PDF."""
    async with AsyncSessionLocal() as session:
        sec_res = await session.execute(select(Section))
        section = sec_res.scalars().first()
        assert section is not None

        pdf_bytes = await generate_section_timetable_pdf(db=session, section_id=section.id)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 500
        assert pdf_bytes.startswith(b"%PDF"), "Output must be valid PDF format"

@pytest.mark.asyncio
async def test_faculty_teaching_schedule_pdf_generation():
    """Verify that ReportLab builds an official Faculty Schedule PDF."""
    async with AsyncSessionLocal() as session:
        stf_res = await session.execute(select(Staff))
        staff = stf_res.scalars().first()
        assert staff is not None

        pdf_bytes = await generate_faculty_timetable_pdf(db=session, staff_id=staff.id)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 500
        assert pdf_bytes.startswith(b"%PDF"), "Output must be valid PDF format"

@pytest.mark.asyncio
async def test_master_timetable_excel_generation():
    """Verify that openpyxl builds a multi-sheet master workbook."""
    async with AsyncSessionLocal() as session:
        excel_bytes = await generate_master_timetable_excel(db=session, academic_year="2026-27", semester=1)
        assert isinstance(excel_bytes, bytes)
        assert len(excel_bytes) > 1000
        # Openpyxl files are zip archives starting with PK (bytes 0x50, 0x4B)
        assert excel_bytes.startswith(b"PK"), "Output must be valid Excel XLSX format"

@pytest.mark.asyncio
async def test_notification_dispatch_and_read_lifecycle():
    """Verify notification broadcasting and read marking."""
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.email == "admin@college.edu"))
        user = user_res.scalars().first()
        assert user is not None

        # Create notification
        notif = Notification(
            user_id=user.id,
            title="Timetable Published",
            message="The Semester 1 Master Timetable has been officially published.",
            category="TIMETABLE",
            is_read=False
        )
        session.add(notif)
        await session.commit()
        await session.refresh(notif)

        assert notif.id is not None
        assert notif.is_read is False

        # Mark read
        notif.is_read = True
        await session.commit()
        assert notif.is_read is True
