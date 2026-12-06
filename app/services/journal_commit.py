from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.db import Database, User
from app.services.journal_import import JournalParseResult, StudentResult


@dataclass
class JournalImportStats:
    students_created: int = 0
    students_existing: int = 0
    sessions_created: int = 0
    sessions_skipped: int = 0
    group_id: Optional[int] = None
    group_name: str = ""


def _exercise_label(result: StudentResult) -> str:
    parts = [p for p in (result.exercise_code, result.description) if p]
    return " — ".join(parts)[:240]


def commit_journal_import(
    db: Database,
    user: User,
    parsed: JournalParseResult,
    group_name: str,
    skip_duplicates: bool = True,
    include_roster_only: bool = True,
) -> JournalImportStats:
    """Записывает разобранный журнал в локальную БД."""
    stats = JournalImportStats()
    name = (group_name or parsed.platoon_hint or "Взвод").strip()
    stats.group_name = name

    groups = {g.name.lower(): g for g in db.list_groups_for_user(user)}
    existing = groups.get(name.lower())
    if existing:
        group_id = existing.id
    else:
        created = db.create_group(name, f"Импорт из {parsed.path.name}", user.id)
        group_id = created.id
    stats.group_id = group_id

    # Курсанты из результатов + состав с Лист1
    names = {r.student_name for r in parsed.results}
    if include_roster_only:
        names.update(parsed.roster)

    student_ids: dict[str, int] = {}
    for full_name in sorted(names, key=lambda s: s.casefold()):
        student = db.find_student_by_name(full_name, group_id)
        if not student:
            student = db.find_student_by_name(full_name)
        if student:
            stats.students_existing += 1
            if student.group_id is None:
                db.update_student(
                    student.id,
                    full_name=student.full_name,
                    personal_number=student.personal_number,
                    group_id=group_id,
                    rank=student.rank,
                    course=student.course,
                    specialty=student.specialty,
                    phone=student.phone,
                    notes=student.notes,
                )
        else:
            student = db.create_student(full_name, "", group_id, user.id)
            stats.students_created += 1
        student_ids[full_name.casefold()] = student.id

    for result in parsed.results:
        sid = student_ids.get(result.student_name.casefold())
        if sid is None:
            continue
        exercise = _exercise_label(result)
        if skip_duplicates:
            found = db.find_session(
                sid, result.lesson_date, exercise=exercise, semester=result.semester
            )
            if found:
                stats.sessions_skipped += 1
                continue

        grade_text = ""
        if result.journal_grade is not None:
            grade_text = str(result.journal_grade).rstrip("0").rstrip(".")
            if grade_text.endswith("."):
                grade_text = grade_text[:-1]

        note_parts = []
        if result.lesson_time:
            note_parts.append(f"время {result.lesson_time}")
        if result.sheet:
            note_parts.append(f"лист {result.sheet}")

        db.add_session(
            student_id=sid,
            session_date=result.lesson_date,
            score=float(result.score if result.score is not None else 0.0),
            created_by=user.id,
            shots_count=result.ammo,
            note="; ".join(note_parts),
            raw_meta={
                "source": "journal_xlsx",
                "sheet": result.sheet,
                "attempts": result.attempts,
                "raw_cells": {
                    k: (v.isoformat() if hasattr(v, "isoformat") else v)
                    for k, v in result.raw_cells.items()
                },
                "exercise_code": result.exercise_code,
                "description": result.description,
            },
            exercise=exercise,
            grade=grade_text,
            teachers=result.teachers,
            semester=result.semester,
            session_time=result.lesson_time,
            journal_grade=result.journal_grade,
        )
        stats.sessions_created += 1

    return stats
