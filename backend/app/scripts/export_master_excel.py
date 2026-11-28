import sqlite3
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import shutil
import os

db_path = 'timetable.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

wb = openpyxl.Workbook()
# Remove default sheet
wb.remove(wb.active)

# Color styles
HEADER_FILL = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid") # Deep Indigo
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
ROW_FONT = Font(name="Calibri", size=10)
THIN_BORDER = Border(
    left=Side(style='thin', color='E2E8F0'),
    right=Side(style='thin', color='E2E8F0'),
    top=Side(style='thin', color='E2E8F0'),
    bottom=Side(style='thin', color='E2E8F0')
)
ALT_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

def style_sheet(ws, title):
    ws.title = title
    ws.views.sheetView[0].showGridLines = True
    
    # Header styling
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    
    # Row styling
    for row_idx in range(2, ws.max_row + 1):
        is_even = (row_idx % 2 == 0)
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = ROW_FONT
            cell.border = THIN_BORDER
            if is_even:
                cell.fill = ALT_FILL
            # Align numbers center, strings left
            if isinstance(cell.value, (int, float)):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
    
    # Adjust column widths
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)
    
    ws.freeze_panes = "A2"

# 1. Sheet: Faculties
ws_fac = wb.create_sheet(title="Faculties")
ws_fac.append(["id", "name", "code", "description", "is_active"])
facs = c.execute("SELECT id, name, code, description, is_active FROM faculties ORDER BY id").fetchall()
for r in facs:
    ws_fac.append(list(r))
style_sheet(ws_fac, "Faculties")

# 2. Sheet: Departments
ws_dept = wb.create_sheet(title="Departments")
ws_dept.append(["id", "faculty_id", "name", "code", "description", "hod_staff_id", "is_active"])
depts = c.execute("SELECT id, faculty_id, name, code, description, hod_staff_id, is_active FROM departments WHERE faculty_id IS NOT NULL ORDER BY id").fetchall()
for r in depts:
    ws_dept.append(list(r))
style_sheet(ws_dept, "Departments")

# 3. Sheet: Academic Programs
ws_prog = wb.create_sheet(title="Academic Programs")
ws_prog.append(["id", "department_id", "name", "code", "degree_type", "duration_semesters", "is_active"])
progs = c.execute("SELECT id, department_id, name, code, degree_type, duration_semesters, is_active FROM academic_programs ORDER BY id").fetchall()
for r in progs:
    ws_prog.append(list(r))
style_sheet(ws_prog, "Academic Programs")

# 4. Sheet: Classrooms
ws_rooms = wb.create_sheet(title="Classrooms")
ws_rooms.append(["id", "room_number", "building", "floor", "capacity", "is_available"])
rooms = c.execute("SELECT id, room_number, building, floor, capacity, is_available FROM classrooms ORDER BY id").fetchall()
for r in rooms:
    ws_rooms.append(list(r))
style_sheet(ws_rooms, "Classrooms")

# 5. Sheet: Subjects
ws_subs = wb.create_sheet(title="Subjects")
ws_subs.append(["id", "code", "name", "credits", "semester", "department_id", "is_project"])
subs = c.execute("SELECT id, code, name, credits, semester, department_id, is_project FROM subjects ORDER BY id").fetchall()
for r in subs:
    ws_subs.append(list(r))
style_sheet(ws_subs, "Subjects")

# 6. Sheet: Time Slots
ws_slots = wb.create_sheet(title="Time Slots")
ws_slots.append(["id", "day_of_week", "period_number", "start_time", "end_time", "slot_type"])
slots = c.execute("SELECT id, day_of_week, period_number, start_time, end_time, slot_type FROM timeslots ORDER BY id").fetchall()
for r in slots:
    ws_slots.append(list(r))
style_sheet(ws_slots, "Time Slots")

# 7. Sheet: Staff
ws_staff = wb.create_sheet(title="Staff")
ws_staff.append(["id", "user_id", "email", "name", "phone", "designation", "home_department_id", "status", "max_weekly_hours", "assigned_classes_and_rooms"])
staff_rows = c.execute("""
    SELECT s.id, s.user_id, u.email, s.name, s.phone, s.designation, s.home_department_id, s.status, s.max_weekly_hours
    FROM staff s
    LEFT JOIN users u ON s.user_id = u.id
    ORDER BY s.id
""").fetchall()

for sr in staff_rows:
    sid = sr[0]
    # Build assigned classes and rooms string
    assignments = c.execute("""
        SELECT DISTINCT sec.name, cr.room_number
        FROM section_subjects ss
        JOIN sections sec ON ss.section_id = sec.id
        LEFT JOIN classrooms cr ON sec.classroom_id = cr.id
        WHERE ss.assigned_staff_id = ?
        ORDER BY sec.name
    """, (sid,)).fetchall()
    assign_str = ", ".join([f"{a[0]} (Room {a[1]})" for a in assignments if a[1]])
    ws_staff.append(list(sr) + [assign_str])
style_sheet(ws_staff, "Staff")

# 8. Sheet: Staff Competency
ws_comp = wb.create_sheet(title="Staff Competency")
ws_comp.append(["staff_id", "staff_name", "subject_id", "subject_code", "subject_name"])
comps = c.execute("""
    SELECT sc.staff_id, st.name, sc.subject_id, sub.code, sub.name
    FROM staff_subject sc
    JOIN staff st ON sc.staff_id = st.id
    JOIN subjects sub ON sc.subject_id = sub.id
    ORDER BY sc.staff_id, sc.subject_id
""").fetchall()
for r in comps:
    ws_comp.append(list(r))
style_sheet(ws_comp, "Staff Competency")

# 9. Sheet: Sections
ws_secs = wb.create_sheet(title="Sections")
ws_secs.append(["id", "name", "program", "program_id", "semester", "strength", "class_advisor_id", "class_advisor_name", "classroom_id", "room_number", "building", "floor", "project_days", "enable_zero_free_periods", "enable_daily_coverage", "enable_project_cadence"])
secs = c.execute("""
    SELECT s.id, s.name, s.program, s.program_id, s.semester, s.strength, 
           s.class_advisor_id, st.name, s.classroom_id, cr.room_number, cr.building, cr.floor,
           s.project_days, s.enable_zero_free_periods, s.enable_daily_coverage, s.enable_project_cadence
    FROM sections s
    LEFT JOIN staff st ON s.class_advisor_id = st.id
    LEFT JOIN classrooms cr ON s.classroom_id = cr.id
    ORDER BY s.id
""").fetchall()
for r in secs:
    ws_secs.append(list(r))
style_sheet(ws_secs, "Sections")

# 10. Sheet: Section Subjects
ws_sec_subs = wb.create_sheet(title="Section Subjects")
ws_sec_subs.append(["id", "section_id", "section_name", "subject_id", "subject_code", "subject_name", "assigned_staff_id", "assigned_staff_name"])
sec_subs = c.execute("""
    SELECT ss.id, ss.section_id, sec.name, ss.subject_id, sub.code, sub.name, ss.assigned_staff_id, st.name
    FROM section_subjects ss
    JOIN sections sec ON ss.section_id = sec.id
    JOIN subjects sub ON ss.subject_id = sub.id
    JOIN staff st ON ss.assigned_staff_id = st.id
    ORDER BY ss.id
""").fetchall()
for r in sec_subs:
    ws_sec_subs.append(list(r))
style_sheet(ws_sec_subs, "Section Subjects")

# 11. Sheet: Students
ws_studs = wb.create_sheet(title="Students")
ws_studs.append(["id", "user_id", "email", "register_number", "section_id", "section_name", "semester", "academic_year"])
studs = c.execute("""
    SELECT st.id, st.user_id, u.email, st.register_number, st.section_id, sec.name, st.semester, st.academic_year
    FROM students st
    JOIN users u ON st.user_id = u.id
    JOIN sections sec ON st.section_id = sec.id
    ORDER BY st.id
""").fetchall()
for r in studs:
    ws_studs.append(list(r))
style_sheet(ws_studs, "Students")

# 12. Sheet: Academic Calendar
ws_cal = wb.create_sheet(title="Academic Calendar")
ws_cal.append(["id", "date", "title", "type", "description"])
cal_rows = c.execute("""
    SELECT id, date, title, type, description
    FROM academic_calendar
    ORDER BY date
""").fetchall()
for r in cal_rows:
    ws_cal.append(list(r))
style_sheet(ws_cal, "Academic Calendar")

# 13. Sheet: Master Timetable Matrix
ws_matrix = wb.create_sheet(title="Master Timetable Matrix")
ws_matrix.append(["id", "section_id", "section_name", "program", "day_of_week", "period_number", "start_time", "end_time", "subject_code", "subject_name", "staff_name", "room_number", "building", "floor"])
matrix_rows = c.execute("""
    SELECT td.id, sec.id, sec.name, ap.name, ts.day_of_week, ts.period_number, ts.start_time, ts.end_time,
           sub.code, sub.name, st.name, cr.room_number, cr.building, cr.floor
    FROM timetable_details td
    JOIN timetables t ON td.timetable_id = t.id
    JOIN sections sec ON t.section_id = sec.id
    JOIN academic_programs ap ON sec.program_id = ap.id
    JOIN timeslots ts ON td.timeslot_id = ts.id
    JOIN subjects sub ON td.subject_id = sub.id
    JOIN staff st ON td.staff_id = st.id
    JOIN classrooms cr ON td.classroom_id = cr.id
    WHERE t.is_active = 1
    ORDER BY sec.id, ts.id
""").fetchall()
for r in matrix_rows:
    ws_matrix.append(list(r))
style_sheet(ws_matrix, "Master Timetable Matrix")

conn.close()

# Save to project workspace
out_local = "timetable_data.xlsx"
wb.save(out_local)
print(f"Saved master Excel to {out_local} ({os.path.getsize(out_local)} bytes)")

# Also copy to Desktop
desktop_target = r"C:\Users\Welcome\Desktop\timetable_data.xlsx"
try:
    shutil.copy2(out_local, desktop_target)
    print(f"Successfully copied to Desktop: {desktop_target} ({os.path.getsize(desktop_target)} bytes)")
except Exception as e:
    print(f"Error copying to Desktop: {e}")
