from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models import Attendance, LeaveRequest

def calculate_application_attendance_progress(
    db: Session,
    application,
    today: date
):
    unavailable = {
        "attendance_progress_available": False,
        "attendance_not_started": False,
        "attendance_expected_hours": 0,
        "attendance_fulfilled_hours": 0,
        "attendance_completion_percentage": 0,
        "late_days": 0
    }

    if not application.internship or not application.internship.start_date:
        return unavailable

    start_date = application.internship.start_date

    if start_date > today:
        return {
            **unavailable,
            "attendance_not_started": True
        }

    attendance_records = db.query(Attendance).filter(
        Attendance.application_id == application.id,
        Attendance.attendance_date >= start_date,
        Attendance.attendance_date <= today
    ).all()

    approved_leaves = db.query(LeaveRequest).filter(
        LeaveRequest.application_id == application.id,
        LeaveRequest.leave_date >= start_date,
        LeaveRequest.leave_date <= today,
        LeaveRequest.status == "approved"
    ).all()

    attendance_by_date = {
        record.attendance_date: record
        for record in attendance_records
    }

    leaves_by_date = {}

    for leave in approved_leaves:
        leaves_by_date.setdefault(
            leave.leave_date,
            []
        ).append(leave.duration)

    expected_hours = 0.0
    fulfilled_hours = 0.0
    late_days = 0
    current_date = start_date

    while current_date <= today:
        if current_date.weekday() < 5:
            leave_durations = leaves_by_date.get(current_date, [])

            if "full_day" in leave_durations:
                current_date += timedelta(days=1)
                continue

            daily_expected_hours = (
                4.5
                if any(
                    duration in {"first_half", "second_half"}
                    for duration in leave_durations
                )
                else 8.0
            )

            expected_hours += daily_expected_hours
            attendance = attendance_by_date.get(current_date)

            if attendance:
                if attendance.status == "late":
                    late_days += 1

                if attendance.check_in and attendance.check_out:
                    elapsed_seconds = (
                        attendance.check_out - attendance.check_in
                    ).total_seconds()

                    break_seconds = 0

                    if attendance.break_start:
                        if not attendance.break_end:
                            elapsed_seconds = 0
                        else:
                            break_seconds = max(
                                0,
                                (
                                    attendance.break_end
                                    - attendance.break_start
                                ).total_seconds()
                            )

                    actual_hours = max(
                        0,
                        elapsed_seconds - break_seconds
                    ) / 3600

                    fulfilled_hours += min(
                        actual_hours,
                        daily_expected_hours
                    )

        current_date += timedelta(days=1)

    percentage = (
        round(min(fulfilled_hours / expected_hours * 100, 100))
        if expected_hours
        else 0
    )

    return {
        "attendance_progress_available": True,
        "attendance_expected_hours": round(expected_hours, 2),
        "attendance_fulfilled_hours": round(fulfilled_hours, 2),
        "attendance_completion_percentage": percentage,
        "late_days": late_days
    }
