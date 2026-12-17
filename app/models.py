from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.database import Base
from app.services.time_service import get_utc_now


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('student', 'company', 'mentor', 'admin')",
            name="check_user_role"
        ),
        Index("ix_users_role_active", "role", "is_active"),
    )

    id = Column(Integer, primary_key=True, index=True)

    full_name = Column(String(150), nullable=False)

    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )

    password_hash = Column(String(255), nullable=False)

    role = Column(String(20), nullable=False, default="student")

    is_active = Column(Boolean, default=True, nullable=False)

    is_verified = Column(Boolean, default=False, nullable=False)

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    student_profile = relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )

    company_profile = relationship(
        "CompanyProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )

    mentor_profile = relationship(
        "MentorProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    phone = Column(String(20))

    college = Column(String(200))

    degree = Column(String(100))

    specialization = Column(String(150))

    graduation_year = Column(Integer)

    cgpa = Column(Numeric(4, 2))

    location = Column(String(150))

    skills = Column(JSON)

    projects = Column(JSON)

    certifications = Column(JSON)

    experience = Column(Text)

    linkedin_url = Column(String(500))

    github_url = Column(String(500))

    portfolio_url = Column(String(500))

    created_at = Column(
        DateTime,
        default=get_utc_now
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now
    )

    user = relationship(
        "User",
        back_populates="student_profile"
    )

    resumes = relationship(
        "Resume",
        back_populates="student",
        cascade="all, delete-orphan"
    )

    applications = relationship(
        "InternshipApplication",
        back_populates="student",
        cascade="all, delete-orphan"
    )


class CompanyProfile(Base):
    __tablename__ = "company_profiles"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    company_name = Column(String(200), nullable=False)

    industry = Column(String(150))

    description = Column(Text)

    website = Column(String(500))

    location = Column(String(200))

    company_size = Column(String(50))

    contact_phone = Column(String(20))

    is_approved = Column(Boolean, default=False, nullable=False)

    created_at = Column(
        DateTime,
        default=get_utc_now
    )

    user = relationship(
        "User",
        back_populates="company_profile"
    )

    internships = relationship(
        "Internship",
        back_populates="company"
    )

    mentors = relationship(
        "MentorProfile",
        back_populates="company"
    )


class MentorProfile(Base):
    __tablename__ = "mentor_profiles"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    company_id = Column(
        Integer,
        ForeignKey("company_profiles.id", ondelete="SET NULL")
    )

    designation = Column(String(150))

    specialization = Column(String(200))

    years_of_experience = Column(Integer, default=0)

    bio = Column(Text)

    created_at = Column(
        DateTime,
        default=get_utc_now
    )

    user = relationship(
        "User",
        back_populates="mentor_profile"
    )

    company = relationship(
        "CompanyProfile",
        back_populates="mentors"
    )


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    file_name = Column(String(255), nullable=False)

    file_path = Column(String(500), nullable=False)

    file_type = Column(String(20), nullable=False)

    file_size = Column(Integer, nullable=False)

    extracted_text = Column(Text)

    ats_score = Column(Numeric(5, 2))

    analysis_result = Column(JSON)

    is_primary = Column(Boolean, default=False, nullable=False)

    uploaded_at = Column(
        DateTime,
        default=get_utc_now
    )

    student = relationship(
        "StudentProfile",
        back_populates="resumes"
    )


class Internship(Base):
    __tablename__ = "internships"

    __table_args__ = (
        CheckConstraint(
            "duration_months IS NULL OR duration_months > 0",
            name="check_internship_duration"
        ),
        Index(
            "ix_internships_status_deadline",
            "status",
            "application_deadline"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    company_id = Column(
        Integer,
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    title = Column(String(200), nullable=False)

    description = Column(Text, nullable=False)

    requirements = Column(Text)

    required_skills = Column(JSON)

    location = Column(String(200))

    internship_type = Column(String(50))

    duration_months = Column(Integer)

    stipend = Column(Numeric(10, 2), default=0)

    openings = Column(Integer, default=1)

    application_deadline = Column(Date)

    start_date = Column(Date)

    status = Column(
        String(20),
        default="open",
        nullable=False
    )

    created_at = Column(
        DateTime,
        default=get_utc_now
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now
    )

    company = relationship(
        "CompanyProfile",
        back_populates="internships"
    )

    applications = relationship(
        "InternshipApplication",
        back_populates="internship",
        cascade="all, delete-orphan"
    )


class InternshipApplication(Base):
    __tablename__ = "internship_applications"

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "internship_id",
            name="uq_student_internship_application"
        ),
        CheckConstraint(
            "status IN ('applied', 'under_review', 'shortlisted', "
            "'selected', 'rejected', 'withdrawn')",
            name="check_application_status"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    internship_id = Column(
        Integer,
        ForeignKey("internships.id", ondelete="CASCADE"),
        nullable=False
    )

    resume_id = Column(
        Integer,
        ForeignKey("resumes.id", ondelete="SET NULL")
    )

    cover_letter = Column(Text)

    skill_match_score = Column(Numeric(5, 2))

    status = Column(
        String(30),
        default="applied",
        nullable=False
    )

    applied_at = Column(
        DateTime,
        default=get_utc_now
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now
    )

    student = relationship(
        "StudentProfile",
        back_populates="applications"
    )

    internship = relationship(
        "Internship",
        back_populates="applications"
    )

    resume = relationship("Resume")


class MentorAssignment(Base):
    __tablename__ = "mentor_assignments"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            name="uq_mentor_assignment_application"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_profiles.id", ondelete="RESTRICT"),
        nullable=False
    )

    assigned_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    assigned_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

    mentor = relationship("MentorProfile")

    assigned_by_user = relationship("User")


class PerformanceEvaluation(Base):
    __tablename__ = "performance_evaluations"

    __table_args__ = (
        CheckConstraint(
            "task_quality BETWEEN 1 AND 10",
            name="check_evaluation_task_quality"
        ),
        CheckConstraint(
            "communication BETWEEN 1 AND 10",
            name="check_evaluation_communication"
        ),
        CheckConstraint(
            "punctuality BETWEEN 1 AND 10",
            name="check_evaluation_punctuality"
        ),
        CheckConstraint(
            "technical_skills BETWEEN 1 AND 10",
            name="check_evaluation_technical_skills"
        ),
        Index("ix_performance_evaluations_application_id", "application_id"),
        Index("ix_performance_evaluations_mentor_id", "mentor_id")
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_profiles.id", ondelete="RESTRICT"),
        nullable=False
    )

    task_quality = Column(Integer, nullable=False)
    communication = Column(Integer, nullable=False)
    punctuality = Column(Integer, nullable=False)
    technical_skills = Column(Integer, nullable=False)

    overall_score = Column(Numeric(4, 2), nullable=False)
    performance_percentage = Column(Numeric(5, 2), nullable=False)

    strengths = Column(Text, nullable=True)
    improvement_areas = Column(Text, nullable=True)
    overall_feedback = Column(Text, nullable=False)

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")
    mentor = relationship("MentorProfile")
class Task(Base):
    __tablename__ = "tasks"

    __table_args__ = (
        CheckConstraint(
            "priority IN ('low', 'medium', 'high')",
            name="check_task_priority"
        ),
        CheckConstraint(
            "status IN ('assigned', 'in_progress', 'submitted', 'completed')",
            name="check_task_status"
        ),
        Index("ix_tasks_mentor_due_date", "mentor_id", "due_date"),
        Index("ix_tasks_application_status", "application_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_profiles.id", ondelete="RESTRICT"),
        nullable=False
    )

    title = Column(String(200), nullable=False)

    description = Column(Text, nullable=False)

    priority = Column(
        String(20),
        default="medium",
        nullable=False
    )

    due_date = Column(Date, nullable=False)

    status = Column(
        String(30),
        default="assigned",
        nullable=False
    )

    submission_text = Column(
        Text,
        nullable=True
    )

    submission_file_name = Column(
        String(255),
        nullable=True
    )

    submission_file_path = Column(
        String(500),
        nullable=True
    )

    submission_file_size = Column(
        Integer,
        nullable=True
    )

    submitted_at = Column(
        DateTime,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

    mentor = relationship("MentorProfile")


class Attendance(Base):
    __tablename__ = "attendance"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "attendance_date",
            name="uq_attendance_application_date"
        ),
        CheckConstraint(
            "status IN ('present', 'absent', 'late', 'half_day')",
            name="check_attendance_status"
        ),
        Index(
            "ix_attendance_application_date",
            "application_id",
            "attendance_date"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    attendance_date = Column(Date, nullable=False)

    check_in = Column(DateTime, nullable=True)

    break_start = Column(DateTime, nullable=True)

    break_end = Column(DateTime, nullable=True)

    check_out = Column(DateTime, nullable=True)

    working_hours = Column(
        Numeric(6, 2),
        default=0,
        nullable=False
    )

    status = Column(
        String(20),
        default="present",
        nullable=False
    )

    remarks = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")


class DailyWorkReport(Base):
    __tablename__ = "daily_work_reports"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "report_date",
            name="uq_daily_report_application_date"
        ),
        CheckConstraint(
            "status IN ('submitted', 'reviewed', 'needs_revision')",
            name="check_daily_report_status"
        ),
        Index(
            "ix_daily_reports_application_date",
            "application_id",
            "report_date"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    report_date = Column(Date, nullable=False)

    work_summary = Column(Text, nullable=False)

    tasks_completed = Column(Text, nullable=False)

    challenges = Column(Text, nullable=True)

    next_day_plan = Column(Text, nullable=True)

    status = Column(
        String(30),
        default="submitted",
        nullable=False
    )

    mentor_feedback = Column(Text, nullable=True)

    submitted_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    reviewed_at = Column(DateTime, nullable=True)

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    __table_args__ = (
        CheckConstraint(
            "duration IN ('full_day', 'first_half', 'second_half')",
            name="check_leave_duration"
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="check_leave_status"
        ),
        Index(
            "ix_leave_requests_application_date",
            "application_id",
            "leave_date"
        ),
        Index(
            "ix_leave_requests_status_date",
            "status",
            "leave_date"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    leave_date = Column(Date, nullable=False)

    duration = Column(String(20), nullable=False)

    reason = Column(Text, nullable=False)

    status = Column(
        String(20),
        default="pending",
        nullable=False
    )

    reviewed_by = Column(
        Integer,
        ForeignKey("mentor_profiles.id", ondelete="SET NULL"),
        nullable=True
    )

    review_remarks = Column(Text, nullable=True)

    reviewed_at = Column(DateTime, nullable=True)

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

    reviewer = relationship(
        "MentorProfile",
        foreign_keys=[reviewed_by]
    )


class WeeklyWorkReport(Base):
    __tablename__ = "weekly_work_reports"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "week_start_date",
            name="uq_weekly_report_application_week"
        ),
        CheckConstraint(
            "week_end_date > week_start_date",
            name="check_weekly_report_date_range"
        ),
        CheckConstraint(
            "status IN ('submitted', 'reviewed', 'needs_revision')",
            name="check_weekly_report_status"
        ),
        Index(
            "ix_weekly_reports_application_week",
            "application_id",
            "week_start_date"
        ),
        Index(
            "ix_weekly_reports_status",
            "status"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    week_start_date = Column(Date, nullable=False)

    week_end_date = Column(Date, nullable=False)

    work_summary = Column(Text, nullable=False)

    achievements = Column(Text, nullable=False)

    challenges = Column(Text, nullable=True)

    next_week_plan = Column(Text, nullable=True)

    status = Column(
        String(30),
        default="submitted",
        nullable=False
    )

    mentor_feedback = Column(Text, nullable=True)

    submitted_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    reviewed_at = Column(DateTime, nullable=True)

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")


class InternshipMilestone(Base):
    __tablename__ = "internship_milestones"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed')",
            name="check_milestone_status"
        ),
        Index(
            "ix_milestones_application_status",
            "application_id",
            "status"
        ),
        Index(
            "ix_milestones_mentor_target_date",
            "mentor_id",
            "target_date"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        nullable=False
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_profiles.id", ondelete="RESTRICT"),
        nullable=False
    )

    title = Column(String(200), nullable=False)

    description = Column(Text, nullable=True)

    target_date = Column(Date, nullable=False)

    status = Column(
        String(30),
        default="pending",
        nullable=False
    )

    completed_at = Column(DateTime, nullable=True)

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

    mentor = relationship("MentorProfile")


class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    __table_args__ = (
        Index(
            "ix_chat_conversations_updated_at",
            "updated_at"
        ),
        CheckConstraint(
            "conversation_type IN ('group', 'direct')",
            name="check_chat_conversation_type"
        ),
        CheckConstraint(
            "(conversation_type = 'group' AND application_id IS NOT NULL AND direct_pair_key IS NULL) OR "
            "(conversation_type = 'direct' AND application_id IS NULL AND direct_pair_key IS NOT NULL)",
            name="check_chat_conversation_reference"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    conversation_type = Column(
        String(10),
        default="group",
        nullable=False
    )

    application_id = Column(
        Integer,
        ForeignKey("internship_applications.id", ondelete="CASCADE"),
        unique=True,
        nullable=True
    )

    direct_pair_key = Column(
        String(50),
        unique=True,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        default=get_utc_now,
        onupdate=get_utc_now,
        nullable=False
    )

    application = relationship("InternshipApplication")

    participants = relationship(
        "ChatParticipant",
        back_populates="conversation",
        cascade="all, delete-orphan"
    )

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.sent_at"
    )


class ChatParticipant(Base):
    __tablename__ = "chat_participants"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "user_id",
            name="uq_chat_participant_conversation_user"
        ),
        Index("ix_chat_participants_user", "user_id"),
    )

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    joined_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    conversation = relationship(
        "ChatConversation",
        back_populates="participants"
    )

    user = relationship("User")

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    __table_args__ = (
        Index(
            "ix_chat_messages_conversation_sent",
            "conversation_id",
            "sent_at"
        ),
        Index(
            "ix_chat_messages_sender",
            "sender_user_id"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False
    )

    sender_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    content = Column(Text, nullable=False)

    sent_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    is_read = Column(
        Boolean,
        default=False,
        nullable=False
    )

    read_at = Column(DateTime, nullable=True)

    conversation = relationship(
        "ChatConversation",
        back_populates="messages"
    )

    sender = relationship("User")

class Notification(Base):
    __tablename__ = "notifications"

    __table_args__ = (
        Index(
            "ix_notifications_user_created",
            "user_id",
            "created_at"
        ),
        Index(
            "ix_notifications_user_unread",
            "user_id",
            "is_read"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    title = Column(String(180), nullable=False)

    message = Column(Text, nullable=False)

    notification_type = Column(
        String(50),
        nullable=False
    )

    action_url = Column(String(500), nullable=True)

    is_read = Column(
        Boolean,
        default=False,
        nullable=False
    )

    created_at = Column(
        DateTime,
        default=get_utc_now,
        nullable=False
    )

    read_at = Column(DateTime, nullable=True)

    user = relationship("User")
