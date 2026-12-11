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
    UniqueConstraint,
    func
)
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.database import Base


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
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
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
        server_default=func.now()
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now()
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
        server_default=func.now()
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
        server_default=func.now()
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
        server_default=func.now()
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
        server_default=func.now()
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now()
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
        server_default=func.now()
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now()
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
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    application = relationship("InternshipApplication")

    mentor = relationship("MentorProfile")

    assigned_by_user = relationship("User")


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

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    application = relationship("InternshipApplication")

    mentor = relationship("MentorProfile")
