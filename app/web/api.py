from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import DEFAULT_SERVER_URL
from app.db import Database
from app.services.grading import grade_from_hits, grade_to_rank, parse_time_seconds
from app.services.sync_client import SyncClient, SyncError, normalize_server_url
from app.web.serializers import (
    distance_dict,
    exercise_dict,
    grading_dict,
    group_dict,
    norm_time_dict,
    remark_dict,
    session_dict,
    session_type_dict,
    student_dict,
    target_dict,
    user_dict,
    weapon_dict,
)

router = APIRouter(prefix="/api")


def get_db() -> Database:
    from app.web.server import get_database

    return get_database()


def owner():
    return get_db().local_owner()


def sync_client() -> SyncClient:
    return SyncClient(get_db())


# ── models ───────────────────────────────────────────────


class GroupIn(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""


class StudentIn(BaseModel):
    full_name: str = Field(min_length=1)
    personal_number: str = ""
    group_id: Optional[int] = None
    rank: str = ""
    course: str = ""
    specialty: str = ""
    phone: str = ""
    notes: str = ""


class SessionIn(BaseModel):
    student_id: int
    session_date: str
    score: float = 0
    distance: Optional[str] = None
    weapon: Optional[str] = None
    shots_count: Optional[int] = None
    note: str = ""
    exercise: str = ""
    grade: str = ""
    hits: Optional[float] = None
    norm_score: Optional[float] = None
    passed: Optional[int] = None
    conditions: str = ""
    teachers: str = ""
    semester: str = ""
    session_time: str = ""
    journal_grade: Optional[float] = None
    session_type: str = ""
    target: str = ""
    norm_time: str = ""
    grading_criterion_id: Optional[int] = None


class GroupSessionRow(BaseModel):
    student_id: int
    score: float = 0
    hits: Optional[float] = None
    grade: str = ""
    passed: Optional[int] = None
    note: str = ""
    session_time: str = ""


class GroupSessionIn(BaseModel):
    session_date: str
    rows: list[GroupSessionRow]
    distance: str = ""
    weapon: str = ""
    exercise: str = ""
    session_type: str = ""
    target: str = ""
    norm_time: str = ""
    norm_score: Optional[float] = None
    teachers: str = ""
    semester: str = ""
    conditions: str = ""
    grading_criterion_id: Optional[int] = None


class RemarkIn(BaseModel):
    text: str = Field(min_length=1)
    session_id: Optional[int] = None
    author_name: str = ""


class CatalogIn(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""


class GradingIn(BaseModel):
    name: str = Field(min_length=1)
    shots_required: int = 1
    excellent_min: float
    good_min: float
    satisfactory_min: float
    description: str = ""


class OnlineConfigIn(BaseModel):
    server_url: str
    http_proxy: str = ""


class AccessKeyIn(BaseModel):
    access_key: str = Field(min_length=1)


class LoginIn(BaseModel):
    login: str = Field(min_length=1)
    access_key: str = Field(min_length=1)


# ── health / status ───────────────────────────────────────


@router.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "shooting-assistent-web"}


@router.get("/status")
def status() -> dict[str, Any]:
    db = get_db()
    sync = sync_client()
    user = owner()
    groups = db.list_groups_for_user(user)
    summary = db.group_summary(user)
    return {
        "app": "Помощник огневой кафедры",
        "online_enabled": sync.online_enabled,
        "server_url": sync.server_url,
        "license_hint": db.get_setting("license_hint") or "",
        "sync_revision": int(db.get_setting("sync_revision", "0") or 0),
        "pending_request_code": db.get_setting("pending_request_code") or "",
        "pending_device_auth": db.get_setting("pending_device_auth") == "1",
        "pending_sync": db.get_setting("pending_sync") == "1",
        "device_id": sync.device_id,
        "device_label": sync.device_label,
        "user": user_dict(user),
        "groups_count": len(groups),
        "summary": summary,
    }


# ── groups ────────────────────────────────────────────────


@router.get("/groups")
def list_groups() -> dict[str, Any]:
    items = [group_dict(g) for g in get_db().list_groups_for_user(owner())]
    return {"items": items}


@router.post("/groups")
def create_group(body: GroupIn) -> dict[str, Any]:
    try:
        g = get_db().create_group(body.name.strip(), body.description.strip(), owner().id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return group_dict(g)


@router.delete("/groups/{group_id}")
def delete_group(group_id: int) -> dict[str, Any]:
    try:
        get_db().delete_group(group_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.get("/groups/{group_id}/summary")
def group_summary(group_id: int) -> dict[str, Any]:
    return get_db().group_summary(owner(), group_id)


@router.get("/groups/{group_id}/charts")
def group_charts(group_id: int) -> dict[str, Any]:
    db = get_db()
    students = db.list_students_for_user(owner(), group_id)
    sessions = db.list_sessions_for_group(group_id)
    by_student: dict[int, list[dict[str, Any]]] = {s.id: [] for s in students}
    for row in sessions:
        by_student.setdefault(row.student_id, []).append(
            {
                "date": row.session_date,
                "score": row.score,
                "hits": row.hits,
                "grade": row.grade,
                "grade_rank": grade_to_rank(row.grade or ""),
                "time_seconds": parse_time_seconds(row.session_time or ""),
            }
        )
    return {
        "students": [student_dict(s) for s in students],
        "timeline": db.list_group_session_timeline(group_id),
        "series": [
            {
                "student_id": s.id,
                "full_name": s.full_name,
                "points": by_student.get(s.id, []),
            }
            for s in students
        ],
    }


# ── students ──────────────────────────────────────────────


@router.get("/students")
def list_students(
    group_id: Optional[int] = None,
    search: str = Query(""),
) -> dict[str, Any]:
    items = [
        student_dict(s)
        for s in get_db().list_students_for_user(owner(), group_id, search)
    ]
    return {"items": items}


@router.post("/students")
def create_student(body: StudentIn) -> dict[str, Any]:
    s = get_db().create_student(
        body.full_name,
        body.personal_number,
        body.group_id,
        owner().id,
        body.rank,
        body.course,
        body.specialty,
        body.phone,
        body.notes,
    )
    return student_dict(s)


@router.get("/students/{student_id}")
def get_student(student_id: int) -> dict[str, Any]:
    s = get_db().get_student(student_id)
    if not s:
        raise HTTPException(404, "Ученик не найден")
    db = get_db()
    sessions = [session_dict(x) for x in db.list_sessions(student_id)]
    remarks = [remark_dict(x) for x in db.list_remarks(student_id)]
    return {
        "student": student_dict(s),
        "sessions": sessions,
        "remarks": remarks,
        "chart": _student_chart(sessions),
    }


@router.patch("/students/{student_id}")
def update_student(student_id: int, body: StudentIn) -> dict[str, Any]:
    if not get_db().get_student(student_id):
        raise HTTPException(404, "Ученик не найден")
    get_db().update_student(
        student_id,
        body.full_name,
        body.personal_number,
        body.group_id,
        body.rank,
        body.course,
        body.specialty,
        body.phone,
        body.notes,
    )
    s = get_db().get_student(student_id)
    return student_dict(s)  # type: ignore[arg-type]


@router.delete("/students/{student_id}")
def delete_student(student_id: int) -> dict[str, Any]:
    if not get_db().get_student(student_id):
        raise HTTPException(404, "Ученик не найден")
    get_db().delete_student(student_id)
    return {"ok": True}


def _student_chart(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(sessions, key=lambda x: x.get("session_date") or "")
    return {
        "labels": [s["session_date"] for s in ordered],
        "scores": [s["score"] for s in ordered],
        "hits": [s.get("hits") for s in ordered],
        "grades": [grade_to_rank(s.get("grade") or "") for s in ordered],
        "times": [parse_time_seconds(s.get("session_time") or "") for s in ordered],
    }


# ── sessions ──────────────────────────────────────────────


@router.get("/students/{student_id}/sessions")
def list_sessions(student_id: int) -> dict[str, Any]:
    return {"items": [session_dict(s) for s in get_db().list_sessions(student_id)]}


@router.post("/sessions")
def create_session(body: SessionIn) -> dict[str, Any]:
    db = get_db()
    if not db.get_student(body.student_id):
        raise HTTPException(404, "Ученик не найден")
    grade = body.grade
    if not grade and body.hits is not None and body.grading_criterion_id:
        criteria = {c.id: c for c in db.list_grading_criteria()}
        grade = grade_from_hits(body.hits, criteria.get(body.grading_criterion_id))
    row = db.add_session(
        student_id=body.student_id,
        session_date=body.session_date,
        score=body.score,
        created_by=owner().id,
        distance=body.distance,
        weapon=body.weapon,
        shots_count=body.shots_count,
        note=body.note,
        exercise=body.exercise,
        grade=grade,
        hits=body.hits,
        norm_score=body.norm_score,
        passed=body.passed,
        conditions=body.conditions,
        teachers=body.teachers,
        semester=body.semester,
        session_time=body.session_time,
        journal_grade=body.journal_grade,
        session_type=body.session_type,
        target=body.target,
        norm_time=body.norm_time,
    )
    return session_dict(row)


@router.post("/groups/{group_id}/sessions")
def create_group_sessions(group_id: int, body: GroupSessionIn) -> dict[str, Any]:
    db = get_db()
    criteria = {c.id: c for c in db.list_grading_criteria()}
    criterion = criteria.get(body.grading_criterion_id) if body.grading_criterion_id else None
    created = []
    for row in body.rows:
        grade = row.grade
        if not grade and row.hits is not None and criterion:
            grade = grade_from_hits(row.hits, criterion)
        created.append(
            session_dict(
                db.add_session(
                    student_id=row.student_id,
                    session_date=body.session_date,
                    score=row.score,
                    created_by=owner().id,
                    distance=body.distance or None,
                    weapon=body.weapon or None,
                    note=row.note,
                    exercise=body.exercise,
                    grade=grade,
                    hits=row.hits,
                    norm_score=body.norm_score,
                    passed=row.passed,
                    conditions=body.conditions,
                    teachers=body.teachers,
                    semester=body.semester,
                    session_time=row.session_time,
                    session_type=body.session_type,
                    target=body.target,
                    norm_time=body.norm_time,
                )
            )
        )
    return {"created": len(created), "items": created}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: int) -> dict[str, Any]:
    get_db().delete_session(session_id)
    return {"ok": True}


# ── remarks ───────────────────────────────────────────────


@router.post("/students/{student_id}/remarks")
def add_remark(student_id: int, body: RemarkIn) -> dict[str, Any]:
    if not get_db().get_student(student_id):
        raise HTTPException(404, "Ученик не найден")
    r = get_db().add_remark(
        student_id=student_id,
        text=body.text,
        created_by=owner().id,
        session_id=body.session_id,
    )
    return remark_dict(r)


# ── catalogs ──────────────────────────────────────────────


@router.get("/catalogs")
def catalogs() -> dict[str, Any]:
    db = get_db()
    return {
        "weapons": [weapon_dict(x) for x in db.list_weapons()],
        "exercises": [exercise_dict(x) for x in db.list_exercises()],
        "targets": [target_dict(x) for x in db.list_targets()],
        "distances": [distance_dict(x) for x in db.list_distances()],
        "norm_times": [norm_time_dict(x) for x in db.list_norm_times()],
        "session_types": [session_type_dict(x) for x in db.list_session_types()],
        "grading_criteria": [grading_dict(x) for x in db.list_grading_criteria()],
    }


@router.post("/catalogs/weapons")
def add_weapon(body: CatalogIn) -> dict[str, Any]:
    return weapon_dict(get_db().add_weapon(body.name, owner().id, body.description))


@router.delete("/catalogs/weapons/{item_id}")
def del_weapon(item_id: int) -> dict[str, Any]:
    get_db().delete_weapon(item_id)
    return {"ok": True}


@router.post("/catalogs/exercises")
def add_exercise(body: CatalogIn) -> dict[str, Any]:
    return exercise_dict(get_db().add_exercise(body.name, owner().id, body.description))


@router.delete("/catalogs/exercises/{item_id}")
def del_exercise(item_id: int) -> dict[str, Any]:
    get_db().delete_exercise(item_id)
    return {"ok": True}


@router.post("/catalogs/targets")
def add_target(body: CatalogIn) -> dict[str, Any]:
    return target_dict(get_db().add_target(body.name, owner().id, body.description))


@router.delete("/catalogs/targets/{item_id}")
def del_target(item_id: int) -> dict[str, Any]:
    get_db().delete_target(item_id)
    return {"ok": True}


@router.post("/catalogs/distances")
def add_distance(body: CatalogIn) -> dict[str, Any]:
    return distance_dict(get_db().add_distance(body.name, owner().id, body.description))


@router.delete("/catalogs/distances/{item_id}")
def del_distance(item_id: int) -> dict[str, Any]:
    get_db().delete_distance(item_id)
    return {"ok": True}


@router.post("/catalogs/norm-times")
def add_norm_time(body: CatalogIn) -> dict[str, Any]:
    return norm_time_dict(get_db().add_norm_time(body.name, owner().id, body.description))


@router.delete("/catalogs/norm-times/{item_id}")
def del_norm_time(item_id: int) -> dict[str, Any]:
    get_db().delete_norm_time(item_id)
    return {"ok": True}


@router.post("/catalogs/session-types")
def add_session_type(body: CatalogIn) -> dict[str, Any]:
    return session_type_dict(
        get_db().add_session_type(body.name, owner().id, body.description)
    )


@router.delete("/catalogs/session-types/{item_id}")
def del_session_type(item_id: int) -> dict[str, Any]:
    get_db().delete_session_type(item_id)
    return {"ok": True}


@router.post("/catalogs/grading")
def add_grading(body: GradingIn) -> dict[str, Any]:
    return grading_dict(
        get_db().add_grading_criterion(
            body.name,
            owner().id,
            body.shots_required,
            body.excellent_min,
            body.good_min,
            body.satisfactory_min,
            body.description,
        )
    )


@router.delete("/catalogs/grading/{item_id}")
def del_grading(item_id: int) -> dict[str, Any]:
    get_db().delete_grading_criterion(item_id)
    return {"ok": True}


# ── online / sync (те же ручки, что у десктопа → shootin-service) ─


@router.post("/online/config")
def online_config(body: OnlineConfigIn) -> dict[str, Any]:
    db = get_db()
    try:
        url = normalize_server_url(body.server_url) or DEFAULT_SERVER_URL
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.set_setting("server_url", url)
    db.set_setting("http_proxy", body.http_proxy.strip())
    return {"server_url": url, "http_proxy": body.http_proxy.strip()}


@router.post("/online/request")
def online_request() -> dict[str, Any]:
    try:
        return sync_client().request_access()
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/online/status")
def online_poll() -> dict[str, Any]:
    sync = sync_client()
    try:
        if get_db().get_setting("pending_device_auth") == "1":
            return sync.poll_device_auth()
        if get_db().get_setting("pending_request_code"):
            return sync.poll_request_status()
        return {
            "status": "active" if sync.online_enabled else "idle",
            "online_enabled": sync.online_enabled,
        }
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/online/login")
def online_login(body: LoginIn) -> dict[str, Any]:
    try:
        return sync_client().login(body.login, body.access_key)
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/online/activate")
def online_activate(body: AccessKeyIn) -> dict[str, Any]:
    try:
        return sync_client().activate_key(body.access_key)
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/online/session")
def online_session() -> dict[str, Any]:
    try:
        return sync_client().probe_session()
    except SyncError as exc:
        return {"online": False, "checked": True, "detail": str(exc)}
    except Exception:
        return {"online": sync_client().online_enabled, "checked": False}


@router.post("/online/logout")
def online_logout() -> dict[str, Any]:
    try:
        return sync_client().logout_online()
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/sync/proposal")
def sync_proposal() -> dict[str, Any]:
    try:
        return sync_client().proposal_status()
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/sync/decline-admin")
def sync_decline_admin() -> dict[str, Any]:
    sync_client().db.set_setting("admin_hold", "1")
    return {
        "status": "declined_admin",
        "message": (
            "Данные, включая взвод, остаются на этом компьютере. "
            "Пока вы не примете изменение администратора, ваши правки на сервер не уйдут."
        ),
    }


@router.post("/sync/accept-admin")
def sync_accept_admin() -> dict[str, Any]:
    try:
        return sync_client().accept_admin_changes()
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/sync")
def sync_now() -> dict[str, Any]:
    try:
        return sync_client().sync_now()
    except SyncError as exc:
        raise HTTPException(exc.status or 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc
