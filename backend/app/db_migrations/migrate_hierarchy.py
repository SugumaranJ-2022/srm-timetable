"""
Migration Script: Academic Hierarchy Upgrade
Creates faculties, academic_programs, and alters departments, sections, staff, students.
Idempotent and safe: preserves all existing data and tables.
"""
import sqlite3
import datetime
import os

DB_PATH = "timetable.db"

def run_migration():
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Database {DB_PATH} not found.")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    print(">>> Starting Phase 1 Schema Migration on timetable.db...")
    now_iso = datetime.datetime.utcnow().isoformat()

    # 1. Create faculties table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(100) NOT NULL UNIQUE,
            code VARCHAR(20) NOT NULL UNIQUE,
            description TEXT,
            is_active BOOLEAN DEFAULT 1,
            created_at DATETIME,
            updated_at DATETIME
        );
    """)
    print("  [✓] Table 'faculties' verified/created.")

    # 2. Check and add columns to departments table
    cur.execute("PRAGMA table_info(departments)")
    dept_cols = [c[1] for c in cur.fetchall()]
    dept_additions = [
        ("faculty_id", "INTEGER REFERENCES faculties(id) ON DELETE CASCADE"),
        ("code", "VARCHAR(20)"),
        ("description", "TEXT"),
        ("hod_staff_id", "INTEGER REFERENCES staff(id) ON DELETE SET NULL"),
        ("is_active", "BOOLEAN DEFAULT 1"),
        ("created_at", f"DATETIME DEFAULT '{now_iso}'"),
        ("updated_at", f"DATETIME DEFAULT '{now_iso}'")
    ]
    for col_name, col_def in dept_additions:
        if col_name not in dept_cols:
            cur.execute(f"ALTER TABLE departments ADD COLUMN {col_name} {col_def};")
            print(f"  [✓] Added column '{col_name}' to 'departments'.")

    # 3. Create academic_programs table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS academic_programs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
            name VARCHAR(100) NOT NULL,
            code VARCHAR(50) NOT NULL UNIQUE,
            degree_type VARCHAR(20) DEFAULT 'PG',
            duration_semesters INTEGER DEFAULT 4,
            is_active BOOLEAN DEFAULT 1,
            created_at DATETIME,
            updated_at DATETIME
        );
    """)
    print("  [✓] Table 'academic_programs' verified/created.")

    # 4. Check and add columns to sections table
    cur.execute("PRAGMA table_info(sections)")
    sec_cols = [c[1] for c in cur.fetchall()]
    if "program_id" not in sec_cols:
        cur.execute("ALTER TABLE sections ADD COLUMN program_id INTEGER REFERENCES academic_programs(id) ON DELETE SET NULL;")
        print("  [✓] Added column 'program_id' to 'sections'.")

    # 5. Check and add columns to staff table
    cur.execute("PRAGMA table_info(staff)")
    staff_cols = [c[1] for c in cur.fetchall()]
    staff_additions = [
        ("home_department_id", "INTEGER REFERENCES departments(id) ON DELETE SET NULL"),
        ("designation", "VARCHAR(100) DEFAULT 'Assistant Professor'"),
        ("max_weekly_hours", "INTEGER DEFAULT 20")
    ]
    for col_name, col_def in staff_additions:
        if col_name not in staff_cols:
            cur.execute(f"ALTER TABLE staff ADD COLUMN {col_name} {col_def};")
            print(f"  [✓] Added column '{col_name}' to 'staff'.")

    # 6. Check and add columns to students table
    cur.execute("PRAGMA table_info(students)")
    student_cols = [c[1] for c in cur.fetchall()]
    student_additions = [
        ("program_id", "INTEGER REFERENCES academic_programs(id) ON DELETE SET NULL"),
        ("academic_year", "VARCHAR(20) DEFAULT '2026-2027'")
    ]
    for col_name, col_def in student_additions:
        if col_name not in student_cols:
            cur.execute(f"ALTER TABLE students ADD COLUMN {col_name} {col_def};")
            print(f"  [✓] Added column '{col_name}' to 'students'.")

    conn.commit()
    conn.close()
    print(">>> Phase 1 Schema Migration completed successfully with zero data loss!")

if __name__ == "__main__":
    run_migration()
