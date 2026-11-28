from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.auth import get_current_user
from backend.app.services.report_service import (
    generate_section_timetable_pdf,
    generate_faculty_timetable_pdf,
    generate_master_timetable_excel
)

router = APIRouter(prefix="/reports", tags=["reports"])

@router.get("/pdf/section/{section_id}")
@router.get("/section/{section_id}/pdf")
async def download_section_timetable_pdf(
    section_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generates and downloads a Section Academic Timetable PDF."""
    try:
        pdf_bytes = await generate_section_timetable_pdf(db=db, section_id=section_id)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=section_{section_id}_timetable.pdf"}
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/pdf/staff/{staff_id}")
@router.get("/faculty/{staff_id}/pdf")
async def download_faculty_timetable_pdf(
    staff_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generates and downloads a Faculty Teaching Schedule PDF."""
    try:
        pdf_bytes = await generate_faculty_timetable_pdf(db=db, staff_id=staff_id)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=faculty_{staff_id}_schedule.pdf"}
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/excel/master")
@router.get("/master/excel")
async def download_master_timetable_excel(
    academic_year: str = "2026-27",
    semester: int = 1,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generates and downloads the comprehensive university Master Timetable Excel workbook."""
    try:
        excel_bytes = await generate_master_timetable_excel(db=db, academic_year=academic_year, semester=semester)
        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=master_timetable_{academic_year}_sem{semester}.xlsx"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate Excel master report: {str(e)}")
