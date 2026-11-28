import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Table, Enum, Time, UniqueConstraint, Text
from sqlalchemy.orm import relationship
from backend.app.core.database import Base

# Many-to-Many helper for Staff and Subjects (competency pools)
staff_subject_association = Table(
    "staff_subject",
    Base.metadata,
    Column("staff_id", Integer, ForeignKey("staff.id", ondelete="CASCADE"), primary_key=True),
    Column("subject_id", Integer, ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True)
)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="Student")  # Admin, Staff, Student
    is_active = Column(Boolean, default=True)
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String(100), nullable=True)
    mfa_recovery_codes = Column(String(1000), nullable=True)  # JSON-encoded array of recovery codes
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    staff_profile = relationship("Staff", back_populates="user", uselist=False, cascade="all, delete-orphan")
    student_profile = relationship("Student", back_populates="user", uselist=False, cascade="all, delete-orphan")
    reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")
    otp_verifications = relationship("OTPVerification", back_populates="user", cascade="all, delete-orphan")


class Faculty(Base):
    __tablename__ = "faculties"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)  # e.g., "Faculty of Science and Humanities"
    code = Column(String(20), unique=True, nullable=False)   # e.g., "FSH"
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    departments = relationship("Department", back_populates="faculty", cascade="all, delete-orphan")


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    faculty_id = Column(Integer, ForeignKey("faculties.id", ondelete="CASCADE"), nullable=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=True)
    description = Column(Text, nullable=True)
    hod_staff_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    faculty = relationship("Faculty", back_populates="departments")
    hod_staff = relationship("Staff", foreign_keys=[hod_staff_id])
    academic_programs = relationship("AcademicProgram", back_populates="department", cascade="all, delete-orphan")
    subjects = relationship("Subject", back_populates="department", cascade="all, delete")
    staff_members = relationship("Staff", foreign_keys="Staff.home_department_id", back_populates="home_department")


class AcademicProgram(Base):
    __tablename__ = "academic_programs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, nullable=False)  # e.g., "MCA_CA", "MCA_GENAI", "BCA_CA", "BCA_GENAI", "MSC_CS", "MSC_AIDS"
    degree_type = Column(String(20), default="PG")          # "PG", "UG"
    duration_semesters = Column(Integer, default=4)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    department = relationship("Department", back_populates="academic_programs")
    sections = relationship("Section", back_populates="academic_program", cascade="all, delete-orphan")


class Staff(Base):
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    home_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(100), nullable=False)
    designation = Column(String(100), default="Assistant Professor")
    max_weekly_hours = Column(Integer, default=20)
    phone = Column(String(15), nullable=True)
    status = Column(String(50), default="Active")  # Active, Inactive
    profile_photo_url = Column(String(500), nullable=True)

    # Relationships
    user = relationship("User", back_populates="staff_profile")
    home_department = relationship("Department", foreign_keys=[home_department_id], back_populates="staff_members")
    subjects = relationship("Subject", secondary=staff_subject_association, back_populates="staff_members")
    advised_sections = relationship("Section", back_populates="class_advisor")
    assigned_section_subjects = relationship("SectionSubject", back_populates="assigned_staff")
    timetable_details = relationship("TimetableDetail", back_populates="staff")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    register_number = Column(String(50), unique=True, index=True, nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="SET NULL"), nullable=True)
    program_id = Column(Integer, ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True)
    semester = Column(Integer, nullable=False)
    academic_year = Column(String(20), default="2026-2027")

    # Relationships
    user = relationship("User", back_populates="student_profile")
    section = relationship("Section", back_populates="students")
    academic_program = relationship("AcademicProgram")


class Section(Base):
    __tablename__ = "sections"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    program_id = Column(Integer, ForeignKey("academic_programs.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(50), unique=True, nullable=False)  # e.g., "MCA CA – A"
    program = Column(String(50), nullable=False)  # MCA_CA, MCA_GENAI, MSC_CS, etc.
    semester = Column(Integer, nullable=False)
    strength = Column(Integer, nullable=False)
    class_advisor_id = Column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True)
    project_days = Column(String(100), default="Monday,Wednesday,Friday")
    enable_zero_free_periods = Column(Boolean, default=True)
    enable_daily_coverage = Column(Boolean, default=True)
    enable_project_cadence = Column(Boolean, default=True)

    # Relationships
    academic_program = relationship("AcademicProgram", back_populates="sections")
    class_advisor = relationship("Staff", back_populates="advised_sections")
    classroom = relationship("Classroom")
    students = relationship("Student", back_populates="section")
    section_subjects = relationship("SectionSubject", back_populates="section", cascade="all, delete-orphan")
    timetables = relationship("Timetable", back_populates="section", cascade="all, delete-orphan")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    code = Column(String(20), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    credits = Column(Integer, nullable=False)
    semester = Column(Integer, nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    is_project = Column(Boolean, default=False)

    # Relationships
    department = relationship("Department", back_populates="subjects")
    staff_members = relationship("Staff", secondary=staff_subject_association, back_populates="subjects")
    section_subjects = relationship("SectionSubject", back_populates="subject", cascade="all, delete-orphan")
    timetable_details = relationship("TimetableDetail", back_populates="subject")


class SectionSubject(Base):
    __tablename__ = "section_subjects"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    assigned_staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (UniqueConstraint("section_id", "subject_id", name="uq_section_subject"),)

    # Relationships
    section = relationship("Section", back_populates="section_subjects")
    subject = relationship("Subject", back_populates="section_subjects")
    assigned_staff = relationship("Staff", back_populates="assigned_section_subjects")


class Classroom(Base):
    __tablename__ = "classrooms"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    room_number = Column(String(20), unique=True, nullable=False)
    building = Column(String(50), nullable=False)
    floor = Column(Integer, nullable=False)
    capacity = Column(Integer, nullable=False)
    is_available = Column(Boolean, default=True)

    # Relationships
    timetable_details = relationship("TimetableDetail", back_populates="classroom")


class TimeSlot(Base):
    __tablename__ = "timeslots"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    day_of_week = Column(String(20), nullable=False)  # Monday, Tuesday, ...
    period_number = Column(Integer, nullable=False)    # 1 to 6
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    slot_type = Column(String(20), default="Regular")  # Regular, Break, Online

    __table_args__ = (UniqueConstraint("day_of_week", "period_number", name="uq_day_period"),)

    # Relationships
    timetable_details = relationship("TimetableDetail", back_populates="timeslot")


class Timetable(Base):
    __tablename__ = "timetables"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    academic_year = Column(String(20), nullable=False)
    semester = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    is_published = Column(Boolean, default=False)
    version = Column(Integer, default=1)

    # Relationships
    section = relationship("Section", back_populates="timetables")
    details = relationship("TimetableDetail", back_populates="timetable", cascade="all, delete-orphan")


class TimetableDetail(Base):
    __tablename__ = "timetable_details"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timetable_id = Column(Integer, ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False)
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True)  # Nullable for Online
    is_manual = Column(Boolean, default=False)

    # Relationships
    timetable = relationship("Timetable", back_populates="details")
    timeslot = relationship("TimeSlot", back_populates="timetable_details")
    subject = relationship("Subject", back_populates="timetable_details")
    staff = relationship("Staff", back_populates="timetable_details")
    classroom = relationship("Classroom", back_populates="timetable_details")


class PreAllocatedSlot(Base):
    __tablename__ = "pre_allocated_slots"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")
    timeslot = relationship("TimeSlot")
    classroom = relationship("Classroom")


class AcademicCalendarEvent(Base):
    __tablename__ = "academic_calendar"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date = Column(String(50), nullable=False)
    title = Column(String(250), nullable=False)
    type = Column(String(50), nullable=False)  # holiday, exam, event, announcement
    description = Column(String(1000), nullable=True)


class Substitution(Base):
    __tablename__ = "substitutions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date = Column(String(50), nullable=False)  # YYYY-MM-DD
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    original_staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    substitute_staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    timetable_detail_id = Column(Integer, ForeignKey("timetable_details.id", ondelete="CASCADE"), nullable=False)

    # Relationships
    timeslot = relationship("TimeSlot")
    original_staff = relationship("Staff", foreign_keys=[original_staff_id])
    substitute_staff = relationship("Staff", foreign_keys=[substitute_staff_id])
    timetable_detail = relationship("TimetableDetail")


class Broadcast(Base):
    __tablename__ = "broadcasts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    message = Column(String(1000), nullable=False)
    priority = Column(String(20), default="Normal")  # High, Normal, Urgent
    target_role = Column(String(50), default="All")  # All, Staff, Student
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class ExamSchedule(Base):
    __tablename__ = "exam_schedules"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exam_type = Column(String(50), nullable=False)  # Mid-Term, End-Semester
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    exam_date = Column(String(50), nullable=False)
    session_time = Column(String(50), nullable=False)  # Morning (09:30 - 12:30), Afternoon (01:30 - 04:30)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True)

    subject = relationship("Subject")
    section = relationship("Section")
    classroom = relationship("Classroom")


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, index=True)
    event_type = Column(String(100), nullable=False, index=True)  # LOGIN_SUCCESS, LOGIN_FAILURE, BRUTE_FORCE_BLOCKED, etc.
    severity = Column(String(20), default="INFO", index=True)     # INFO, WARNING, HIGH, CRITICAL
    ip_address = Column(String(100), nullable=True)
    user_agent = Column(String(500), nullable=True)
    email = Column(String(255), nullable=True, index=True)
    user_id = Column(Integer, nullable=True)
    details = Column(String(1000), nullable=True)
    acknowledged = Column(Boolean, default=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    token_hash = Column(String(255), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="reset_tokens")


class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    destination = Column(String(255), nullable=False, index=True)  # email or phone
    purpose = Column(String(50), nullable=False)                  # LOGIN_MFA, PASSWORD_RESET, PHONE_VERIFY
    code_hash = Column(String(255), nullable=False)
    attempts = Column(Integer, default=0)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="otp_verifications")


# ==============================================================================
# ENHANCED ROLE-BASED ACCESS CONTROL (RBAC) CONSTANTS
# ==============================================================================

class UserRole:
    SUPER_ADMIN = "SuperAdmin"
    ACADEMIC_ADMIN = "AcademicAdmin"
    ADMIN = "Admin"  # Backward-compatible alias for Admin accounts
    HOD = "HOD"
    STAFF = "Staff"
    STUDENT = "Student"
    EXAM_COORDINATOR = "ExamCoordinator"

    ALL_ADMINS = [SUPER_ADMIN, ACADEMIC_ADMIN, ADMIN]
    ALL_FACULTY = [STAFF, HOD]
    ALL_ROLES = [SUPER_ADMIN, ACADEMIC_ADMIN, ADMIN, HOD, STAFF, STUDENT, EXAM_COORDINATOR]


# ==============================================================================
# TIMETABLE VERSION CONTROL & AUDITING
# ==============================================================================

class TimetableVersion(Base):
    __tablename__ = "timetable_versions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timetable_id = Column(Integer, ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    status = Column(String(30), default="Draft", index=True)  # Draft, UnderReview, Approved, Published, Archived
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approval_notes = Column(Text, nullable=True)
    snapshot_data = Column(Text, nullable=True)  # Complete JSON representation of timetable entries
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    published_at = Column(DateTime, nullable=True)

    # Relationships
    timetable = relationship("Timetable")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_user_id])


class TimetableChangeLog(Base):
    __tablename__ = "timetable_change_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timetable_id = Column(Integer, ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False, index=True)
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    changed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    change_type = Column(String(50), nullable=False)  # OVERRIDE, REPAIR, SWAP, LOCK, UNLOCK
    old_values = Column(Text, nullable=True)  # JSON string
    new_values = Column(Text, nullable=True)  # JSON string
    reason = Column(String(500), nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, index=True)

    # Relationships
    timetable = relationship("Timetable")
    timeslot = relationship("TimeSlot")
    changed_by = relationship("User")


# ==============================================================================
# STUDENT ATTENDANCE MANAGEMENT
# ==============================================================================

class ClassSession(Base):
    __tablename__ = "class_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timetable_detail_id = Column(Integer, ForeignKey("timetable_details.id", ondelete="SET NULL"), nullable=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(30), default="Completed")  # Scheduled, Completed, Cancelled, Substituted
    topic_taught = Column(String(255), nullable=True)
    conducted_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")
    timeslot = relationship("TimeSlot")
    attendance_records = relationship("AttendanceRecord", back_populates="session", cascade="all, delete-orphan")


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), default="Present")  # Present, Absent, Late, OnDuty
    remarks = Column(String(255), nullable=True)
    marked_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    marked_at = Column(DateTime, default=datetime.datetime.utcnow)

    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_session_student_attendance"),)

    # Relationships
    session = relationship("ClassSession", back_populates="attendance_records")
    student = relationship("Student")


class AttendanceCorrection(Base):
    __tablename__ = "attendance_corrections"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    record_id = Column(Integer, ForeignKey("attendance_records.id", ondelete="CASCADE"), nullable=False)
    requested_by_student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    previous_status = Column(String(20), nullable=False)
    requested_status = Column(String(20), nullable=False)
    reason = Column(String(500), nullable=False)
    status = Column(String(30), default="Pending")  # Pending, Approved, Rejected
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_comment = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    record = relationship("AttendanceRecord")
    student = relationship("Student")


# ==============================================================================
# FACULTY LEAVE & SUBSTITUTION WORKFLOW
# ==============================================================================

class FacultyLeaveRequest(Base):
    __tablename__ = "faculty_leave_requests"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(String(20), nullable=False)  # YYYY-MM-DD
    end_date = Column(String(20), nullable=False)    # YYYY-MM-DD
    leave_type = Column(String(50), default="Casual")  # Casual, Medical, OnDuty, Academic
    reason = Column(String(500), nullable=False)
    status = Column(String(30), default="Pending", index=True)  # Pending, Approved, Rejected, Cancelled
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_remarks = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    staff = relationship("Staff")
    reviewed_by = relationship("User")


# ==============================================================================
# CLASSROOM & LABORATORY RESERVATIONS
# ==============================================================================

class RoomReservation(Base):
    __tablename__ = "room_reservations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    reserved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    timeslot_id = Column(Integer, ForeignKey("timeslots.id", ondelete="SET NULL"), nullable=True)
    purpose = Column(String(255), nullable=False)
    event_type = Column(String(50), default="Academic")  # Maintenance, Seminar, Workshop, Exam, Academic
    status = Column(String(30), default="Active")        # Active, Cancelled
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    classroom = relationship("Classroom")
    timeslot = relationship("TimeSlot")
    reserved_by = relationship("User")


# ==============================================================================
# ADVANCED EXAMINATION MANAGEMENT
# ==============================================================================

class ExaminationSession(Base):
    __tablename__ = "examination_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(100), nullable=False)  # e.g., "End Semester Examination Nov 2026"
    exam_type = Column(String(50), default="End-Semester")  # Mid-Term, Model, End-Semester
    academic_year = Column(String(20), nullable=False)
    semester = Column(Integer, nullable=False)
    start_date = Column(String(20), nullable=False)
    end_date = Column(String(20), nullable=False)
    status = Column(String(30), default="Scheduled")  # Draft, Scheduled, InProgress, Completed

    # Relationships
    rooms = relationship("ExaminationRoom", back_populates="session", cascade="all, delete-orphan")


class ExaminationRoom(Base):
    __tablename__ = "examination_rooms"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("examination_sessions.id", ondelete="CASCADE"), nullable=False)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False)
    date = Column(String(20), nullable=False)
    session_time = Column(String(50), nullable=False)  # Morning (09:30 - 12:30), Afternoon (01:30 - 04:30)
    capacity = Column(Integer, nullable=False)
    allocated_count = Column(Integer, default=0)

    # Relationships
    session = relationship("ExaminationSession", back_populates="rooms")
    classroom = relationship("Classroom")
    seatings = relationship("ExaminationSeating", back_populates="exam_room", cascade="all, delete-orphan")
    invigilators = relationship("ExaminationInvigilator", back_populates="exam_room", cascade="all, delete-orphan")


class ExaminationSeating(Base):
    __tablename__ = "examination_seating"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exam_room_id = Column(Integer, ForeignKey("examination_rooms.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    seat_number = Column(String(20), nullable=False)  # e.g., "R1-S01"
    hall_ticket_number = Column(String(50), nullable=True)

    # Relationships
    exam_room = relationship("ExaminationRoom", back_populates="seatings")
    student = relationship("Student")
    subject = relationship("Subject")


class ExaminationInvigilator(Base):
    __tablename__ = "examination_invigilators"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exam_room_id = Column(Integer, ForeignKey("examination_rooms.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(50), default="Invigilator")  # ChiefInvigilator, Invigilator, ReliefInvigilator

    # Relationships
    exam_room = relationship("ExaminationRoom", back_populates="invigilators")
    staff = relationship("Staff")


# ==============================================================================
# SYLLABUS & ASSIGNMENT MANAGEMENT
# ==============================================================================

class SyllabusUnit(Base):
    __tablename__ = "syllabus_units"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    unit_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(String(1000), nullable=True)
    planned_hours = Column(Integer, default=6)

    # Relationships
    subject = relationship("Subject")


class SyllabusProgress(Base):
    __tablename__ = "syllabus_progress"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    unit_id = Column(Integer, ForeignKey("syllabus_units.id", ondelete="CASCADE"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    completed_hours = Column(Integer, default=0)
    status = Column(String(30), default="NotStarted")  # NotStarted, InProgress, Completed
    last_updated = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    unit = relationship("SyllabusUnit")
    section = relationship("Section")
    staff = relationship("Staff")


class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(String(2000), nullable=True)
    due_date = Column(DateTime, nullable=False)
    max_marks = Column(Integer, default=100)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")
    submissions = relationship("AssignmentSubmission", back_populates="assignment", cascade="all, delete-orphan")


class AssignmentSubmission(Base):
    __tablename__ = "assignment_submissions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    submitted_at = Column(DateTime, default=datetime.datetime.utcnow)
    content = Column(Text, nullable=True)
    attachment_url = Column(String(500), nullable=True)
    marks_obtained = Column(Integer, nullable=True)
    feedback = Column(String(1000), nullable=True)
    status = Column(String(30), default="Submitted")  # Submitted, Graded, Late

    __table_args__ = (UniqueConstraint("assignment_id", "student_id", name="uq_assignment_student"),)

    # Relationships
    assignment = relationship("Assignment", back_populates="submissions")
    student = relationship("Student")


# ==============================================================================
# NOTIFICATIONS & AI ASSISTANT CONVERSATIONS
# ==============================================================================

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    message = Column(String(1000), nullable=False)
    category = Column(String(50), default="TIMETABLE")  # TIMETABLE, ATTENDANCE, LEAVE, EXAM, ASSIGNMENT, SECURITY
    is_read = Column(Boolean, default=False)
    link = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    user = relationship("User")


class AIAssistantConversation(Base):
    __tablename__ = "ai_assistant_conversations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), default="New Academic Inquiry")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    user = relationship("User")
    messages = relationship("AIAssistantMessage", back_populates="conversation", cascade="all, delete-orphan")


class AIAssistantMessage(Base):
    __tablename__ = "ai_assistant_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("ai_assistant_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    sender = Column(String(20), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    tool_calls = Column(Text, nullable=True)  # Structured JSON of query results executed
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    conversation = relationship("AIAssistantConversation", back_populates="messages")



