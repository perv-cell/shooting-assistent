from __future__ import annotations

from dataclasses import asdict
from typing import Any

from app.db import (
    Distance,
    Exercise,
    GradingCriterion,
    Group,
    MediaItem,
    NormTime,
    Remark,
    SessionRow,
    SessionType,
    Student,
    Target,
    User,
    Weapon,
)


def user_dict(u: User) -> dict[str, Any]:
    return {
        "id": u.id,
        "uuid": u.uuid,
        "login": u.login,
        "full_name": u.full_name,
        "role": u.role,
        "online_enabled": u.online_enabled,
        "status": u.status,
    }


def group_dict(g: Group) -> dict[str, Any]:
    return asdict(g)


def student_dict(s: Student) -> dict[str, Any]:
    return asdict(s)


def session_dict(s: SessionRow) -> dict[str, Any]:
    return asdict(s)


def remark_dict(r: Remark) -> dict[str, Any]:
    return asdict(r)


def media_dict(m: MediaItem) -> dict[str, Any]:
    return asdict(m)


def weapon_dict(w: Weapon) -> dict[str, Any]:
    return asdict(w)


def exercise_dict(e: Exercise) -> dict[str, Any]:
    return asdict(e)


def target_dict(t: Target) -> dict[str, Any]:
    return asdict(t)


def distance_dict(d: Distance) -> dict[str, Any]:
    return asdict(d)


def norm_time_dict(n: NormTime) -> dict[str, Any]:
    return asdict(n)


def session_type_dict(t: SessionType) -> dict[str, Any]:
    return asdict(t)


def grading_dict(c: GradingCriterion) -> dict[str, Any]:
    return asdict(c)
