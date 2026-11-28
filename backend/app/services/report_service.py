import io
from datetime import datetime
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from backend.app.models.models import (
    Timetable, TimetableDetail, Section, Subject, Staff, Classroom, TimeSlot, SectionSubject
)

def build_pdf_styles():
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=16,
        leading=20,
        alignment=1, # Center
        textColor=colors.HexColor('#0f172a'),
        fontName='Helvetica-Bold'
    )
    sub_title_style = ParagraphStyle(
        'SubTitle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        alignment=1,
        textColor=colors.HexColor('#475569'),
        fontName='Helvetica'
    )
    cell_bold = ParagraphStyle(
        'CellBold',
        parent=styles['Normal'],
        fontSize=8,
        leading=10,
        alignment=1,
        textColor=colors.HexColor('#0f172a'),
        fontName='Helvetica-Bold'
    )
    cell_normal = ParagraphStyle(
        'CellNormal',
        parent=styles['Normal'],
        fontSize=7,
        leading=9,
        alignment=1,
        textColor=colors.HexColor('#334155'),
        fontName='Helvetica'
    )
    return title_style, sub_title_style, cell_bold, cell_normal


async def generate_section_timetable_pdf(
    db: AsyncSession,
    section_id: int
) -> bytes:
    """Generates an official institutional section timetable in PDF format."""
    sec_stmt = select(Section).where(Section.id == section_id)
    sec_res = await db.execute(sec_stmt)
    section = sec_res.scalar_one_or_none()
    if not section:
        raise ValueError(f"Section #{section_id} not found.")

    tt_stmt = (
        select(Timetable)
        .where(Timetable.section_id == section_id, Timetable.is_active == True)
        .options(
            selectinload(Timetable.details).selectinload(TimetableDetail.subject),
            selectinload(Timetable.details).selectinload(TimetableDetail.staff),
            selectinload(Timetable.details).selectinload(TimetableDetail.classroom),
            selectinload(Timetable.details).selectinload(TimetableDetail.timeslot)
        )
    )
    tt_res = await db.execute(tt_stmt)
    timetable = tt_res.scalars().first()
    if not timetable:
        raise ValueError(f"No active timetable found for Section {section.name}.")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    title_style, sub_title_style, cell_bold, cell_normal = build_pdf_styles()

    story = []
    story.append(Paragraph("SRM INSTITUTE OF SCIENCE & TECHNOLOGY", title_style))
    story.append(Paragraph(f"Faculty of Science & Humanities — Department of Computer Applications", sub_title_style))
    story.append(Paragraph(f"<b>Academic Timetable — Section: {section.name} (Sem {section.semester}) | Academic Year: 2026-27</b>", sub_title_style))
    story.append(Spacer(1, 14))

    # Grid construction
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    periods = [1, 2, 3, 4, 5, 6]
    headers = [
        "Day / Period",
        "P1\n08:15-09:00",
        "P2\n09:00-09:45",
        "P3\n09:45-10:30",
        "BREAK\n10:30-11:00",
        "P4 (5)\n11:00-11:45",
        "P5 (6)\n11:45-12:30"
    ]

    # Map details by (day, period_number)
    grid_map = {}
    for d in timetable.details:
        ts = d.timeslot
        if ts:
            grid_map[(ts.day_of_week, ts.period_number)] = d

    table_data = [headers]
    for d in days:
        row = [d]
        for p in periods:
            if p == 4:
                row.append("INSTITUTIONAL\nBREAK")
            else:
                detail = grid_map.get((d, p))
                if detail:
                    sub_code = detail.subject.code if detail.subject else "SUB"
                    staff_name = detail.staff.name.replace("Dr. ", "").replace("Mr. ", "").replace("Ms. ", "") if detail.staff else ""
                    room = detail.classroom.room_number if detail.classroom else "Online"
                    row.append(f"{sub_code}\n{staff_name}\n({room})")
                else:
                    row.append("—")
        table_data.append(row)

    col_widths = [80, 105, 105, 105, 80, 105, 105]
    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (4, 1), (4, -1), colors.HexColor('#f1f5f9')),  # Break column tint
        ('TEXTCOLOR', (4, 1), (4, -1), colors.HexColor('#64748b')),
        ('FONTSIZE', (0, 1), (-1, -1), 7),
    ]))

    story.append(t)
    story.append(Spacer(1, 16))
    story.append(Paragraph(f"<i>Generated on {datetime.now().strftime('%d %B %Y, %I:%M %p')} by SRM AI Timetable Management System. Verified by Academic Office.</i>", sub_title_style))

    doc.build(story)
    return buffer.getvalue()


async def generate_faculty_timetable_pdf(
    db: AsyncSession,
    staff_id: int
) -> bytes:
    """Generates an official personal teaching schedule PDF for a faculty member."""
    stf_stmt = select(Staff).where(Staff.id == staff_id)
    stf_res = await db.execute(stf_stmt)
    staff = stf_res.scalar_one_or_none()
    if not staff:
        raise ValueError(f"Faculty #{staff_id} not found.")

    details_stmt = (
        select(TimetableDetail)
        .join(Timetable, TimetableDetail.timetable_id == Timetable.id)
        .where(TimetableDetail.staff_id == staff_id, Timetable.is_active == True)
        .options(
            selectinload(TimetableDetail.subject),
            selectinload(TimetableDetail.classroom),
            selectinload(TimetableDetail.timeslot),
            selectinload(TimetableDetail.timetable).selectinload(Timetable.section)
        )
    )
    details = (await db.execute(details_stmt)).scalars().all()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    title_style, sub_title_style, cell_bold, cell_normal = build_pdf_styles()

    story = []
    story.append(Paragraph("SRM INSTITUTE OF SCIENCE & TECHNOLOGY", title_style))
    story.append(Paragraph(f"Faculty Teaching Schedule — Department of Computer Applications", sub_title_style))
    story.append(Paragraph(f"<b>Faculty Member: {staff.name} | Total Assigned Load: {len(details)} Teaching Hours/Week</b>", sub_title_style))
    story.append(Spacer(1, 14))

    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    periods = [1, 2, 3, 4, 5, 6]
    headers = [
        "Day / Period",
        "P1\n08:15-09:00",
        "P2\n09:00-09:45",
        "P3\n09:45-10:30",
        "BREAK\n10:30-11:00",
        "P4 (5)\n11:00-11:45",
        "P5 (6)\n11:45-12:30"
    ]

    grid_map = {}
    for d in details:
        ts = d.timeslot
        if ts:
            grid_map[(ts.day_of_week, ts.period_number)] = d

    table_data = [headers]
    for d in days:
        row = [d]
        for p in periods:
            if p == 4:
                row.append("INSTITUTIONAL\nBREAK")
            else:
                detail = grid_map.get((d, p))
                if detail:
                    sub_code = detail.subject.code if detail.subject else "SUB"
                    sec_name = detail.timetable.section.name if (detail.timetable and detail.timetable.section) else "SEC"
                    room = detail.classroom.room_number if detail.classroom else "Online"
                    row.append(f"{sec_name}\n{sub_code}\n({room})")
                else:
                    row.append("FREE")
        table_data.append(row)

    col_widths = [80, 105, 105, 105, 80, 105, 105]
    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0284c7')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (4, 1), (4, -1), colors.HexColor('#f1f5f9')),
        ('FONTSIZE', (0, 1), (-1, -1), 7),
    ]))

    story.append(t)
    story.append(Spacer(1, 16))
    story.append(Paragraph(f"<i>Personal teaching timetable for {staff.name}. Generated on {datetime.now().strftime('%d %B %Y')}.</i>", sub_title_style))

    doc.build(story)
    return buffer.getvalue()


async def generate_master_timetable_excel(
    db: AsyncSession,
    academic_year: str = "2026-27",
    semester: int = 1
) -> bytes:
    """Generates a complete multi-sheet Excel master timetable using openpyxl."""
    wb = openpyxl.Workbook()
    ws_sections = wb.active
    ws_sections.title = "Master Sections Timetable"

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # Sheet 1: Master Sections
    headers = ["Section", "Day", "Period 1 (08:15-09:00)", "Period 2 (09:00-09:45)", "Period 3 (09:45-10:30)", "Break (10:30-11:00)", "Period 4 (11:00-11:45)", "Period 5 (11:45-12:30)"]
    ws_sections.append(headers)
    for col_num in range(1, len(headers) + 1):
        cell = ws_sections.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align

    # Fetch sections and details
    sec_stmt = select(Section).where(Section.semester == semester).order_by(Section.name)
    sections = (await db.execute(sec_stmt)).scalars().all()

    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    for sec in sections:
        tt_stmt = (
            select(Timetable)
            .where(Timetable.section_id == sec.id, Timetable.is_active == True)
            .options(
                selectinload(Timetable.details).selectinload(TimetableDetail.subject),
                selectinload(Timetable.details).selectinload(TimetableDetail.staff),
                selectinload(Timetable.details).selectinload(TimetableDetail.classroom),
                selectinload(Timetable.details).selectinload(TimetableDetail.timeslot)
            )
        )
        tt = (await db.execute(tt_stmt)).scalars().first()
        grid = {}
        if tt:
            for d in tt.details:
                if d.timeslot:
                    grid[(d.timeslot.day_of_week, d.timeslot.period_number)] = d

        for d in days:
            row_data = [sec.name, d]
            for p in [1, 2, 3, 4, 5, 6]:
                if p == 4:
                    row_data.append("BREAK")
                else:
                    detail = grid.get((d, p))
                    if detail:
                        sub = detail.subject.code if detail.subject else "SUB"
                        stf = detail.staff.name if detail.staff else ""
                        rm = detail.classroom.room_number if detail.classroom else "Online"
                        row_data.append(f"{sub} ({stf}, {rm})")
                    else:
                        row_data.append("—")
            ws_sections.append(row_data)

    # Sheet 2: Faculty Workload Matrix
    ws_faculty = wb.create_sheet(title="Faculty Load Matrix")
    fac_headers = ["Faculty Name", "Phone", "Assigned Sections", "Assigned Subjects", "Total Weekly Teaching Hours"]
    ws_faculty.append(fac_headers)
    for col_num in range(1, len(fac_headers) + 1):
        cell = ws_faculty.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = PatternFill(start_color="0284C7", end_color="0284C7", fill_type="solid")
        cell.alignment = center_align

    stf_stmt = select(Staff).options(selectinload(Staff.assigned_section_subjects).selectinload(SectionSubject.subject), selectinload(Staff.assigned_section_subjects).selectinload(SectionSubject.section))
    staff_list = (await db.execute(stf_stmt)).scalars().all()

    for s in staff_list:
        sections_taught = list({ss.section.name for ss in s.assigned_section_subjects if ss.section})
        subjects_taught = list({ss.subject.code for ss in s.assigned_section_subjects if ss.subject})
        total_hours = sum(ss.subject.credits for ss in s.assigned_section_subjects if ss.subject)
        ws_faculty.append([
            s.name,
            s.phone or "N/A",
            ", ".join(sections_taught) if sections_taught else "None",
            ", ".join(subjects_taught) if subjects_taught else "None",
            total_hours
        ])

    # Auto-fit column widths
    for ws in [ws_sections, ws_faculty]:
        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
