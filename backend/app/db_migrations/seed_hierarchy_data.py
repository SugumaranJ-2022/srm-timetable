"""
Phase 2 Academic Hierarchy Data Seeding Script
Populates:
- Faculty: Faculty of Science and Humanities (FSH)
- Departments: Department of Computer Applications (CA), Department of Computer Science (CS)
- Programs: 6 academic programs (MCA_CA, MCA_GENAI, BCA_CA, BCA_GENAI, MSC_CS, MSC_AIDS)
- Sections: Migrates & renames existing 16 sections, creates 6 new sections (total 22 sections)
- Classrooms: Adds 804, 805 so all 22 sections have homerooms
- Subjects: Creates M.Sc - AIDS curriculum (MSCAIDS-ML..VAC) and assigns MSC subjects to CS dept
- Staff: Sets home departments and competencies
- SectionSubjects: Maps all 22 sections to appropriate subjects and faculty
- Students: Creates student login accounts for sections 17-22
Idempotent and safe: preserves existing timetable details, accounts, and history.
"""
import sqlite3
import datetime
from backend.app.core.security import get_password_hash

DB_PATH = "timetable.db"

def seed_academic_hierarchy():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    print(">>> Starting Phase 2: Academic Hierarchy Data Seeding...")

    # 1. Faculty of Science and Humanities
    cur.execute("SELECT id FROM faculties WHERE code = 'FSH'")
    row = cur.fetchone()
    if not row:
        cur.execute("""
            INSERT INTO faculties (name, code, description, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "Faculty of Science and Humanities",
            "FSH",
            "Faculty of Science and Humanities at SRM Institute of Science and Technology",
            1,
            now_iso,
            now_iso
        ))
        faculty_id = cur.lastrowid
        print(f"  [✓] Created Faculty: Faculty of Science and Humanities (ID: {faculty_id})")
    else:
        faculty_id = row[0]
        cur.execute("UPDATE faculties SET name = ? WHERE id = ?", ("Faculty of Science and Humanities", faculty_id))
        print(f"  [✓] Faculty of Science and Humanities verified (ID: {faculty_id})")

    # 2. Departments
    # Department 1: Department of Computer Applications
    cur.execute("SELECT id FROM departments WHERE id = 1")
    if cur.fetchone():
        cur.execute("""
            UPDATE departments 
            SET name = 'Department of Computer Applications', code = 'CA', faculty_id = ?, 
                description = 'Department of Computer Applications offering MCA and BCA programs',
                hod_staff_id = 1, is_active = 1, updated_at = ?
            WHERE id = 1
        """, (faculty_id, now_iso))
        dept_ca_id = 1
        print("  [✓] Updated Department 1: Department of Computer Applications (CA)")
    else:
        cur.execute("""
            INSERT INTO departments (id, name, code, faculty_id, description, hod_staff_id, is_active, created_at, updated_at)
            VALUES (1, 'Department of Computer Applications', 'CA', ?, 'Department of Computer Applications offering MCA and BCA programs', 1, 1, ?, ?)
        """, (faculty_id, now_iso, now_iso))
        dept_ca_id = 1
        print("  [✓] Inserted Department 1: Department of Computer Applications (CA)")

    # Department 2: Department of Computer Science
    cur.execute("SELECT id FROM departments WHERE code = 'CS' OR name LIKE '%Computer Science%'")
    row_cs = cur.fetchone()
    if row_cs:
        dept_cs_id = row_cs[0]
        cur.execute("""
            UPDATE departments 
            SET name = 'Department of Computer Science', code = 'CS', faculty_id = ?,
                description = 'Department of Computer Science offering M.Sc Computer Science and M.Sc AIDS programs',
                hod_staff_id = 3, is_active = 1, updated_at = ?
            WHERE id = ?
        """, (faculty_id, now_iso, dept_cs_id))
        print(f"  [✓] Updated Department 2: Department of Computer Science (CS, ID: {dept_cs_id})")
    else:
        cur.execute("""
            INSERT INTO departments (id, name, code, faculty_id, description, hod_staff_id, is_active, created_at, updated_at)
            VALUES (2, 'Department of Computer Science', 'CS', ?, 'Department of Computer Science offering M.Sc Computer Science and M.Sc AIDS programs', 3, 1, ?, ?)
        """, (faculty_id, now_iso, now_iso))
        dept_cs_id = 2
        print(f"  [✓] Inserted Department 2: Department of Computer Science (CS, ID: {dept_cs_id})")

    # 3. Academic Programs (6 Total)
    programs_data = [
        # (name, code, dept_id, degree_type, duration_semesters)
        ("MCA – Computer Application", "MCA_CA", dept_ca_id, "PG", 4),
        ("MCA – Computer Application with Gen AI", "MCA_GENAI", dept_ca_id, "PG", 4),
        ("BCA – Computer Application", "BCA_CA", dept_ca_id, "UG", 6),
        ("BCA – Computer Application with Gen AI", "BCA_GENAI", dept_ca_id, "UG", 6),
        ("M.Sc – Computer Science", "MSC_CS", dept_cs_id, "PG", 4),
        ("M.Sc – AIDS", "MSC_AIDS", dept_cs_id, "PG", 4)
    ]
    prog_id_map = {}
    for name, code, dept_id, deg, dur in programs_data:
        cur.execute("SELECT id FROM academic_programs WHERE code = ?", (code,))
        p_row = cur.fetchone()
        if p_row:
            p_id = p_row[0]
            cur.execute("""
                UPDATE academic_programs 
                SET name = ?, department_id = ?, degree_type = ?, duration_semesters = ?, is_active = 1, updated_at = ?
                WHERE id = ?
            """, (name, dept_id, deg, dur, now_iso, p_id))
        else:
            cur.execute("""
                INSERT INTO academic_programs (name, code, department_id, degree_type, duration_semesters, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """, (name, code, dept_id, deg, dur, now_iso, now_iso))
            p_id = cur.lastrowid
        prog_id_map[code] = p_id
        print(f"  [✓] Program verified: {name} [{code}] (ID: {p_id}, Dept: {dept_id})")

    # 4. Classrooms Expansion (ensure 804 and 805 exist for homerooms 21 and 22)
    cur.execute("SELECT id FROM classrooms WHERE room_number = '804'")
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO classrooms (room_number, building, floor, capacity, is_available)
            VALUES ('804', 'FSH block 1', 8, 60, 1)
        """)
        room_804_id = cur.lastrowid
        print(f"  [✓] Added Classroom 804 (FSH block 1, 8th Floor, Cap: 60, ID: {room_804_id})")
    else:
        cur.execute("SELECT id FROM classrooms WHERE room_number = '804'")
        room_804_id = cur.fetchone()[0]

    cur.execute("SELECT id FROM classrooms WHERE room_number = '805'")
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO classrooms (room_number, building, floor, capacity, is_available)
            VALUES ('805', 'FSH block 1', 8, 60, 1)
        """)
        room_805_id = cur.lastrowid
        print(f"  [✓] Added Classroom 805 (FSH block 1, 8th Floor, Cap: 60, ID: {room_805_id})")
    else:
        cur.execute("SELECT id FROM classrooms WHERE room_number = '805'")
        room_805_id = cur.fetchone()[0]

    # 5. Sections Migration (Map existing 16 sections, add 6 new sections -> 22 Total)
    sections_spec = [
        # (id, name, program_code, sem, strength, advisor_id, room_id)
        # Department 1: Computer Applications (16 sections)
        # Program 1: MCA_CA (7 sections)
        (1, "MCA CA – A", "MCA_CA", 1, 50, 1, 1),
        (2, "MCA CA – B", "MCA_CA", 1, 48, 2, 2),
        (3, "MCA CA – C", "MCA_CA", 1, 52, 3, 3),
        (4, "MCA CA – D", "MCA_CA", 1, 45, 4, 4),
        (5, "MCA CA – E", "MCA_CA", 1, 47, 5, 5),
        (17, "MCA CA – F", "MCA_CA", 1, 45, 17, 17), # Room 404
        (18, "MCA CA – G", "MCA_CA", 1, 46, 18, 18), # Room 405
        # Program 2: MCA_GENAI (3 sections)
        (6, "MCA GenAI – A", "MCA_GENAI", 1, 40, 6, 6),
        (7, "MCA GenAI – B", "MCA_GENAI", 1, 42, 7, 7),
        (8, "MCA GenAI – C", "MCA_GENAI", 1, 38, 8, 8),
        # Program 3: BCA_CA (3 sections)
        (11, "BCA CA – A", "BCA_CA", 1, 45, 11, 11),
        (12, "BCA CA – B", "BCA_CA", 1, 48, 12, 12),
        (13, "BCA CA – C", "BCA_CA", 1, 42, 13, 13),
        # Program 4: BCA_GENAI (3 sections)
        (14, "BCA GenAI – A", "BCA_GENAI", 1, 40, 14, 14),
        (15, "BCA GenAI – B", "BCA_GENAI", 1, 42, 15, 15),
        (16, "BCA GenAI – C", "BCA_GENAI", 1, 38, 16, 16),

        # Department 2: Computer Science (6 sections)
        # Program 5: MSC_CS (3 sections)
        (9, "M.Sc CS – A", "MSC_CS", 1, 45, 9, 9),
        (10, "M.Sc CS – B", "MSC_CS", 1, 48, 10, 10),
        (19, "M.Sc CS – C", "MSC_CS", 1, 44, 19, 19), # Room 406
        # Program 6: MSC_AIDS (3 sections)
        (20, "M.Sc AIDS – A", "MSC_AIDS", 1, 40, 20, 20), # Room 407
        (21, "M.Sc AIDS – B", "MSC_AIDS", 1, 42, 21, room_804_id), # Room 804
        (22, "M.Sc AIDS – C", "MSC_AIDS", 1, 38, 22, room_805_id), # Room 805
    ]

    for sec_id, sec_name, prog_code, sem, strength, adv_id, room_id in sections_spec:
        p_id = prog_id_map[prog_code]
        cur.execute("SELECT id FROM sections WHERE id = ?", (sec_id,))
        if cur.fetchone():
            cur.execute("""
                UPDATE sections
                SET name = ?, program = ?, program_id = ?, semester = ?, strength = ?, class_advisor_id = ?, classroom_id = ?
                WHERE id = ?
            """, (sec_name, prog_code, p_id, sem, strength, adv_id, room_id, sec_id))
            print(f"  [✓] Updated Section {sec_id}: {sec_name} -> Program {prog_code} (Room {room_id})")
        else:
            cur.execute("""
                INSERT INTO sections (id, name, program, program_id, semester, strength, class_advisor_id, classroom_id, project_days, enable_zero_free_periods, enable_daily_coverage, enable_project_cadence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Monday,Wednesday,Friday', 1, 1, 1)
            """, (sec_id, sec_name, prog_code, p_id, sem, strength, adv_id, room_id))
            print(f"  [✓] Created Section {sec_id}: {sec_name} -> Program {prog_code} (Room {room_id})")

    # 6. Subjects Update & M.Sc - AIDS Curriculum Creation
    # Move existing MSC subjects 13-18 to Department 2 (CS)
    cur.execute("UPDATE subjects SET department_id = ? WHERE id BETWEEN 13 AND 18", (dept_cs_id,))
    print("  [✓] Assigned M.Sc Computer Science subjects (IDs 13-18) to Department of Computer Science (Dept 2)")

    # New Curriculum for M.Sc - AIDS under Department 2
    aids_subjects = [
        # (id, code, name, credits, sem, dept_id, is_project)
        (31, "MSCAIDS-ML", "Machine Learning & Pattern Recognition", 5, 1, dept_cs_id, 0),
        (32, "MSCAIDS-DL", "Deep Learning & Neural Networks", 5, 1, dept_cs_id, 0),
        (33, "MSCAIDS-NLP", "Natural Language Processing & GenAI", 5, 1, dept_cs_id, 0),
        (34, "MSCAIDS-BD", "Big Data Analytics & Distributed AI", 5, 1, dept_cs_id, 0),
        (35, "MSCAIDS-PRJ", "AI & Data Science Capstone Project", 3, 1, dept_cs_id, 1),
        (36, "MSCAIDS-VAC", "Value Added Course: Ethical AI & Governance", 2, 1, dept_cs_id, 0)
    ]
    for sub_id, code, name, credits, sem, dept_id, is_prj in aids_subjects:
        cur.execute("SELECT id FROM subjects WHERE id = ? OR code = ?", (sub_id, code))
        if cur.fetchone():
            cur.execute("""
                UPDATE subjects SET code = ?, name = ?, credits = ?, semester = ?, department_id = ?, is_project = ?
                WHERE id = ?
            """, (code, name, credits, sem, dept_id, is_prj, sub_id))
        else:
            cur.execute("""
                INSERT INTO subjects (id, code, name, credits, semester, department_id, is_project)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (sub_id, code, name, credits, sem, dept_id, is_prj))
        print(f"  [✓] Curriculum subject verified: {code} - {name} (Dept: {dept_id})")

    # 7. Staff Home Department Assignment & Competencies
    # Assign home departments: Staff 1-20 -> Dept 1 (CA); Staff 21-30 -> Dept 2 (CS)
    cur.execute("UPDATE staff SET home_department_id = 1 WHERE id <= 20")
    cur.execute("UPDATE staff SET home_department_id = 2 WHERE id > 20")
    print("  [✓] Assigned Staff Home Departments: Staff 1-20 -> Dept 1 (CA), Staff 21-30 -> Dept 2 (CS)")

    # Ensure cross-department staff competency mappings for subjects 31-36
    # Staff 21-30 are competent in AI/DS subjects (31-36)
    for staff_id in range(21, 31):
        for sub_id in range(31, 37):
            cur.execute("""
                INSERT OR IGNORE INTO staff_subject (staff_id, subject_id)
                VALUES (?, ?)
            """, (staff_id, sub_id))
    # Also allow senior faculty from Dept 1 (Staff 1, 3, 4, 6) to teach in Dept 2
    for staff_id in [1, 3, 4, 6]:
        for sub_id in range(31, 37):
            cur.execute("INSERT OR IGNORE INTO staff_subject (staff_id, subject_id) VALUES (?, ?)", (staff_id, sub_id))
    print("  [✓] Configured cross-department staff subject competencies")

    # 8. SectionSubject Assignments for Sections 17 - 22 (Balanced across available faculty)
    sec_subject_rules = [
        # Section 17 (MCA CA – F) -> MCA subjects (1..6)
        (17, [(1, 7), (2, 8), (3, 9), (4, 10), (5, 11), (6, 12)]),
        # Section 18 (MCA CA – G) -> MCA subjects (1..6)
        (18, [(1, 12), (2, 7), (3, 8), (4, 9), (5, 10), (6, 11)]),
        # Section 19 (M.Sc CS – C) -> MSC CS subjects (13..18)
        (19, [(13, 17), (14, 18), (15, 13), (16, 14), (17, 15), (18, 16)]),
        # Section 20 (M.Sc AIDS – A) -> MSCAIDS subjects (31..36)
        (20, [(31, 13), (32, 21), (33, 25), (34, 27), (35, 14), (36, 22)]),
        # Section 21 (M.Sc AIDS – B) -> MSCAIDS subjects (31..36)
        (21, [(31, 22), (32, 26), (33, 28), (34, 15), (35, 23), (36, 16)]),
        # Section 22 (M.Sc AIDS – C) -> MSCAIDS subjects (31..36)
        (22, [(31, 23), (32, 29), (33, 30), (34, 16), (35, 24), (36, 17)])
    ]

    for s_id, sub_staff_pairs in sec_subject_rules:
        for sub_id, stf_id in sub_staff_pairs:
            cur.execute("""
                INSERT OR REPLACE INTO section_subjects (section_id, subject_id, assigned_staff_id)
                VALUES (?, ?, ?)
            """, (s_id, sub_id, stf_id))
    print("  [✓] Assigned subjects and faculty to Sections 17-22")

    # 9. Student Accounts for Sections 17 - 22
    student_specs = [
        (17, "student.mcacaf@college.edu", "REG20260017", "MCA CA – F"),
        (18, "student.mcacag@college.edu", "REG20260018", "MCA CA – G"),
        (19, "student.msccsc@college.edu", "REG20260019", "M.Sc CS – C"),
        (20, "student.mscaidsa@college.edu", "REG20260020", "M.Sc AIDS – A"),
        (21, "student.mscaidsb@college.edu", "REG20260021", "M.Sc AIDS – B"),
        (22, "student.mscaidsc@college.edu", "REG20260022", "M.Sc AIDS – C")
    ]
    pwd_hash = get_password_hash("Student123!")

    for sec_id, email, reg_no, sec_name in student_specs:
        cur.execute("SELECT id FROM users WHERE email = ?", (email,))
        u_row = cur.fetchone()
        if not u_row:
            cur.execute("""
                INSERT INTO users (email, password_hash, role, is_active, created_at)
                VALUES (?, ?, 'Student', 1, ?)
            """, (email, pwd_hash, now_iso))
            u_id = cur.lastrowid
        else:
            u_id = u_row[0]

        cur.execute("SELECT id FROM students WHERE register_number = ?", (reg_no,))
        if not cur.fetchone():
            cur.execute("SELECT program_id FROM sections WHERE id = ?", (sec_id,))
            p_id = cur.fetchone()[0]
            cur.execute("""
                INSERT INTO students (user_id, register_number, section_id, program_id, semester, academic_year)
                VALUES (?, ?, ?, ?, 1, '2026-2027')
            """, (u_id, reg_no, sec_id, p_id))
            print(f"  [✓] Created student account: {email} ({reg_no}) for {sec_name}")

    conn.commit()
    conn.close()
    print(">>> Phase 2: Academic Hierarchy Data Seeding Completed Successfully!")

if __name__ == "__main__":
    seed_academic_hierarchy()
