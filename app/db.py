from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Iterator, Optional

from app.config import DB_PATH


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid() -> str:
    return str(uuid.uuid4())


def hash_password(password: str, salt: str = "ogneвая_v1") -> str:
    return sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


@dataclass
class User:
    id: int
    uuid: str
    login: str
    full_name: str
    role: str  # admin | teacher
    access_key: Optional[str]
    online_enabled: bool
    status: str  # active | pending | blocked


@dataclass
class Group:
    id: int
    uuid: str
    name: str
    description: str


@dataclass
class Student:
    id: int
    uuid: str
    full_name: str
    personal_number: str
    group_id: Optional[int]
    group_name: Optional[str]
    created_by: int
    rank: str = ""
    course: str = ""
    specialty: str = ""
    phone: str = ""
    notes: str = ""


@dataclass
class SessionRow:
    id: int
    uuid: str
    student_id: int
    session_date: str
    score: float
    distance: Optional[str]
    weapon: Optional[str]
    shots_count: Optional[int]
    note: str
    exercise: str = ""
    grade: str = ""
    hits: Optional[float] = None
    norm_score: Optional[float] = None
    passed: Optional[int] = None  # 1 сдал, 0 не сдал, None —
    conditions: str = ""
    teachers: str = ""
    semester: str = ""
    session_time: str = ""
    journal_grade: Optional[float] = None
    session_type: str = ""
    target: str = ""
    norm_time: str = ""


@dataclass
class Weapon:
    id: int
    uuid: str
    name: str
    description: str = ""


@dataclass
class SessionType:
    id: int
    uuid: str
    name: str
    description: str = ""


@dataclass
class Exercise:
    id: int
    uuid: str
    name: str
    description: str = ""


@dataclass
class Target:
    id: int
    uuid: str
    name: str
    description: str = ""
    photo_path: str = ""


@dataclass
class Distance:
    id: int
    uuid: str
    name: str
    description: str = ""


@dataclass
class NormTime:
    id: int
    uuid: str
    name: str
    description: str = ""


@dataclass
class GradingCriterion:
    id: int
    uuid: str
    name: str
    shots_required: int
    excellent_min: float
    good_min: float
    satisfactory_min: float
    description: str = ""


@dataclass
class Remark:
    id: int
    uuid: str
    student_id: int
    session_id: Optional[int]
    text: str
    author_name: str
    created_at: str


@dataclass
class MediaItem:
    id: int
    uuid: str
    remark_id: int
    kind: str  # photo | audio
    file_path: str
    original_name: str
    created_at: str


class Database:
    def __init__(self, path=DB_PATH) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    login TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'teacher')),
                    access_key TEXT,
                    online_enabled INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active'
                        CHECK(status IN ('active', 'pending', 'blocked')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS group_teachers (
                    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                    teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    PRIMARY KEY (group_id, teacher_id)
                );

                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    personal_number TEXT NOT NULL DEFAULT '',
                    group_id INTEGER REFERENCES groups(id) ON DELETE SET NULL,
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shooting_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                    session_date TEXT NOT NULL,
                    score REAL NOT NULL,
                    distance TEXT,
                    weapon TEXT,
                    shots_count INTEGER,
                    note TEXT NOT NULL DEFAULT '',
                    raw_meta TEXT NOT NULL DEFAULT '{}',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS remarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                    session_id INTEGER REFERENCES shooting_sessions(id) ON DELETE SET NULL,
                    text TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    remark_id INTEGER NOT NULL REFERENCES remarks(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL CHECK(kind IN ('photo', 'audio')),
                    file_path TEXT NOT NULL,
                    original_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS import_profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    mapping_json TEXT NOT NULL,
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS access_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending', 'approved', 'rejected')),
                    decided_by INTEGER REFERENCES users(id),
                    access_key TEXT,
                    created_at TEXT NOT NULL,
                    decided_at TEXT
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS weapons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS session_types (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS grading_criteria (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    shots_required INTEGER NOT NULL DEFAULT 4,
                    excellent_min REAL NOT NULL DEFAULT 4,
                    good_min REAL NOT NULL DEFAULT 3,
                    satisfactory_min REAL NOT NULL DEFAULT 2,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS exercises (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS targets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    photo_path TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS distances (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS norm_times (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._migrate_schema(conn)
            self._ensure_default_admin(conn)
            self._ensure_default_catalogs(conn)

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        """Добавляет новые колонки к уже существующей БД без потери данных."""
        student_cols = {
            "rank": "TEXT NOT NULL DEFAULT ''",
            "course": "TEXT NOT NULL DEFAULT ''",
            "specialty": "TEXT NOT NULL DEFAULT ''",
            "phone": "TEXT NOT NULL DEFAULT ''",
            "notes": "TEXT NOT NULL DEFAULT ''",
        }
        session_cols = {
            "exercise": "TEXT NOT NULL DEFAULT ''",
            "grade": "TEXT NOT NULL DEFAULT ''",
            "hits": "REAL",
            "norm_score": "REAL",
            "passed": "INTEGER",
            "conditions": "TEXT NOT NULL DEFAULT ''",
            "teachers": "TEXT NOT NULL DEFAULT ''",
            "semester": "TEXT NOT NULL DEFAULT ''",
            "session_time": "TEXT NOT NULL DEFAULT ''",
            "journal_grade": "REAL",
            "session_type": "TEXT NOT NULL DEFAULT ''",
            "target": "TEXT NOT NULL DEFAULT ''",
            "norm_time": "TEXT NOT NULL DEFAULT ''",
        }
        existing_students = {
            r[1] for r in conn.execute("PRAGMA table_info(students)").fetchall()
        }
        for name, decl in student_cols.items():
            if name not in existing_students:
                conn.execute(f"ALTER TABLE students ADD COLUMN {name} {decl}")
        existing_sessions = {
            r[1] for r in conn.execute("PRAGMA table_info(shooting_sessions)").fetchall()
        }
        for name, decl in session_cols.items():
            if name not in existing_sessions:
                conn.execute(f"ALTER TABLE shooting_sessions ADD COLUMN {name} {decl}")

    def _ensure_default_admin(self, conn: sqlite3.Connection) -> None:
        row = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
        if row:
            return
        now = _now()
        conn.execute(
            """
            INSERT INTO users (uuid, login, password_hash, full_name, role,
                               online_enabled, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'admin', 1, 'active', ?, ?)
            """,
            (_uid(), "admin", hash_password("admin"), "Администратор кафедры", now, now),
        )

    def _ensure_default_catalogs(self, conn: sqlite3.Connection) -> None:
        owner = conn.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1").fetchone()
        if not owner:
            return
        owner_id = int(owner["id"])
        now = _now()
        defaults = [
            ("Обычное занятие", "Тренировочное занятие без зачёта"),
            ("Зачёт", "Зачётное занятие"),
            ("Занятие с проверкой", "Занятие с проверкой знаний/навыков"),
        ]
        for name, desc in defaults:
            exists = conn.execute(
                "SELECT id FROM session_types WHERE lower(name) = lower(?)",
                (name,),
            ).fetchone()
            if exists:
                continue
            conn.execute(
                """
                INSERT INTO session_types
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name, desc, owner_id, now, now),
            )
        crit = conn.execute("SELECT id FROM grading_criteria LIMIT 1").fetchone()
        if not crit:
            conn.execute(
                """
                INSERT INTO grading_criteria
                    (uuid, name, shots_required, excellent_min, good_min,
                     satisfactory_min, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _uid(),
                    "4 из 4",
                    4,
                    4,
                    3,
                    2,
                    "Попал 4 из 4 — отлично; 3 — хорошо; 2 — удовл.",
                    owner_id,
                    now,
                    now,
                ),
            )

    # ── Auth ──────────────────────────────────────────────

    def authenticate(self, login: str, password: str) -> Optional[User]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE login = ? AND status != 'blocked'",
                (login.strip(),),
            ).fetchone()
            if not row:
                return None
            if row["password_hash"] != hash_password(password):
                return None
            return self._user_from_row(row)

    def register_teacher(self, login: str, password: str, full_name: str) -> User:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (uuid, login, password_hash, full_name, role,
                                   online_enabled, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'teacher', 0, 'active', ?, ?)
                """,
                (_uid(), login.strip(), hash_password(password), full_name.strip(), now, now),
            )
            user_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO access_requests (uuid, user_id, message, status, created_at)
                VALUES (?, ?, ?, 'pending', ?)
                """,
                (_uid(), user_id, "Запрос на онлайн-доступ", now),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._user_from_row(row)

    def list_users(self) -> list[User]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY role, full_name").fetchall()
            return [self._user_from_row(r) for r in rows]

    def list_pending_requests(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, u.full_name, u.login
                FROM access_requests r
                JOIN users u ON u.id = r.user_id
                WHERE r.status = 'pending'
                ORDER BY r.created_at
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def approve_request(self, request_id: int, admin_id: int) -> str:
        key = f"OK-{uuid.uuid4().hex[:10].upper()}"
        now = _now()
        with self.connect() as conn:
            req = conn.execute(
                "SELECT * FROM access_requests WHERE id = ?", (request_id,)
            ).fetchone()
            if not req:
                raise ValueError("Заявка не найдена")
            conn.execute(
                """
                UPDATE access_requests
                SET status = 'approved', decided_by = ?, access_key = ?, decided_at = ?
                WHERE id = ?
                """,
                (admin_id, key, now, request_id),
            )
            conn.execute(
                """
                UPDATE users
                SET access_key = ?, online_enabled = 1, updated_at = ?
                WHERE id = ?
                """,
                (key, now, req["user_id"]),
            )
        return key

    def reject_request(self, request_id: int, admin_id: int) -> None:
        now = _now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE access_requests
                SET status = 'rejected', decided_by = ?, decided_at = ?
                WHERE id = ?
                """,
                (admin_id, now, request_id),
            )

    def activate_key(self, user_id: int, key: str) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM users WHERE access_key = ? AND id = ?",
                (key.strip(), user_id),
            ).fetchone()
            if not row:
                # ключ мог выдать админ другому — ищем по ключу глобально и привязываем
                owner = conn.execute(
                    "SELECT id FROM users WHERE access_key = ?", (key.strip(),)
                ).fetchone()
                if not owner or owner["id"] != user_id:
                    return False
            conn.execute(
                "UPDATE users SET online_enabled = 1, updated_at = ? WHERE id = ?",
                (_now(), user_id),
            )
            return True

    # ── Groups ────────────────────────────────────────────

    def create_group(self, name: str, description: str, creator_id: int) -> Group:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO groups (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), creator_id, now, now),
            )
            gid = cur.lastrowid
            conn.execute(
                "INSERT OR IGNORE INTO group_teachers (group_id, teacher_id) VALUES (?, ?)",
                (gid, creator_id),
            )
            row = conn.execute("SELECT * FROM groups WHERE id = ?", (gid,)).fetchone()
            return Group(row["id"], row["uuid"], row["name"], row["description"])

    def delete_group(self, group_id: int) -> None:
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM groups WHERE id = ?", (group_id,)).fetchone()
            if not row:
                raise ValueError("Группа не найдена")
            conn.execute("DELETE FROM groups WHERE id = ?", (group_id,))

    def list_groups_for_user(self, user: User) -> list[Group]:
        # Локальное однопользовательское рабочее место — видны все группы на этом ПК
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM groups ORDER BY name").fetchall()
            return [Group(r["id"], r["uuid"], r["name"], r["description"]) for r in rows]

    def assign_teacher_to_group(self, group_id: int, teacher_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO group_teachers (group_id, teacher_id) VALUES (?, ?)",
                (group_id, teacher_id),
            )

    def list_teachers(self) -> list[User]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM users WHERE role = 'teacher' ORDER BY full_name"
            ).fetchall()
            return [self._user_from_row(r) for r in rows]

    def group_teacher_ids(self, group_id: int) -> list[int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT teacher_id FROM group_teachers WHERE group_id = ?",
                (group_id,),
            ).fetchall()
            return [r["teacher_id"] for r in rows]

    # ── Students ──────────────────────────────────────────

    def create_student(
        self,
        full_name: str,
        personal_number: str,
        group_id: Optional[int],
        creator_id: int,
        rank: str = "",
        course: str = "",
        specialty: str = "",
        phone: str = "",
        notes: str = "",
    ) -> Student:
        now = _now()
        student_uuid = _uid()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO students
                    (uuid, full_name, personal_number, group_id, created_by,
                     rank, course, specialty, phone, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    student_uuid,
                    full_name.strip(),
                    personal_number.strip(),
                    group_id,
                    creator_id,
                    rank.strip(),
                    course.strip(),
                    specialty.strip(),
                    phone.strip(),
                    notes.strip(),
                    now,
                    now,
                ),
            )
            student_id = int(cur.lastrowid)
            group_name = None
            if group_id is not None:
                grow = conn.execute(
                    "SELECT name FROM groups WHERE id = ?", (group_id,)
                ).fetchone()
                group_name = grow["name"] if grow else None
            return Student(
                student_id,
                student_uuid,
                full_name.strip(),
                personal_number.strip(),
                group_id,
                group_name,
                creator_id,
                rank.strip(),
                course.strip(),
                specialty.strip(),
                phone.strip(),
                notes.strip(),
            )

    def update_student(
        self,
        student_id: int,
        full_name: str,
        personal_number: str,
        group_id: Optional[int],
        rank: str = "",
        course: str = "",
        specialty: str = "",
        phone: str = "",
        notes: str = "",
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE students
                SET full_name = ?, personal_number = ?, group_id = ?,
                    rank = ?, course = ?, specialty = ?, phone = ?, notes = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    full_name.strip(),
                    personal_number.strip(),
                    group_id,
                    rank.strip(),
                    course.strip(),
                    specialty.strip(),
                    phone.strip(),
                    notes.strip(),
                    _now(),
                    student_id,
                ),
            )

    def get_student(self, student_id: int) -> Optional[Student]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT s.*, g.name AS group_name
                FROM students s
                LEFT JOIN groups g ON g.id = s.group_id
                WHERE s.id = ?
                """,
                (student_id,),
            ).fetchone()
            if not row:
                return None
            return self._student_from_row(row)

    def list_students_for_user(
        self, user: User, group_id: Optional[int] = None, search: str = ""
    ) -> list[Student]:
        with self.connect() as conn:
            params: list[Any] = []
            sql = """
                SELECT s.*, g.name AS group_name
                FROM students s
                LEFT JOIN groups g ON g.id = s.group_id
                WHERE 1=1
            """
            if group_id is not None:
                sql += " AND s.group_id = ?"
                params.append(group_id)
            if search.strip():
                sql += """
                    AND (
                        lower(s.full_name) LIKE ?
                        OR lower(s.personal_number) LIKE ?
                        OR lower(COALESCE(s.rank, '')) LIKE ?
                    )
                """
                q = f"%{search.strip().lower()}%"
                params.extend([q, q, q])
            sql += " ORDER BY s.full_name"
            rows = conn.execute(sql, params).fetchall()
            return [self._student_from_row(r) for r in rows]

    def find_student_by_name(
        self, full_name: str, group_id: Optional[int] = None
    ) -> Optional[Student]:
        with self.connect() as conn:
            if group_id is None:
                row = conn.execute(
                    """
                    SELECT s.*, g.name AS group_name
                    FROM students s
                    LEFT JOIN groups g ON g.id = s.group_id
                    WHERE lower(s.full_name) = lower(?)
                    LIMIT 1
                    """,
                    (full_name.strip(),),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT s.*, g.name AS group_name
                    FROM students s
                    LEFT JOIN groups g ON g.id = s.group_id
                    WHERE lower(s.full_name) = lower(?) AND s.group_id = ?
                    LIMIT 1
                    """,
                    (full_name.strip(), group_id),
                ).fetchone()
            if not row:
                return None
            return self._student_from_row(row)

    def group_summary(self, user: User, group_id: Optional[int] = None) -> dict[str, Any]:
        students = self.list_students_for_user(user, group_id)
        if not students:
            return {
                "students": 0,
                "sessions": 0,
                "avg_score": None,
                "passed": 0,
                "failed": 0,
            }
        ids = [s.id for s in students]
        placeholders = ",".join("?" * len(ids))
        with self.connect() as conn:
            row = conn.execute(
                f"""
                SELECT COUNT(*) AS cnt,
                       AVG(score) AS avg_score,
                       SUM(CASE WHEN passed = 1 THEN 1 ELSE 0 END) AS passed,
                       SUM(CASE WHEN passed = 0 THEN 1 ELSE 0 END) AS failed
                FROM shooting_sessions
                WHERE student_id IN ({placeholders})
                """,
                ids,
            ).fetchone()
            return {
                "students": len(students),
                "sessions": int(row["cnt"] or 0),
                "avg_score": float(row["avg_score"]) if row["avg_score"] is not None else None,
                "passed": int(row["passed"] or 0),
                "failed": int(row["failed"] or 0),
            }

    # ── Catalogs: weapons / session types / grading ───────

    def list_weapons(self) -> list[Weapon]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM weapons ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                Weapon(r["id"], r["uuid"], r["name"], r["description"] or "")
                for r in rows
            ]

    def add_weapon(self, name: str, created_by: int, description: str = "") -> Weapon:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO weapons
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), created_by, now, now),
            )
            row = conn.execute(
                "SELECT * FROM weapons WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Weapon(row["id"], row["uuid"], row["name"], row["description"] or "")

    def delete_weapon(self, weapon_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM weapons WHERE id = ?", (weapon_id,))

    def list_session_types(self) -> list[SessionType]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM session_types ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                SessionType(r["id"], r["uuid"], r["name"], r["description"] or "")
                for r in rows
            ]

    def add_session_type(
        self, name: str, created_by: int, description: str = ""
    ) -> SessionType:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO session_types
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), created_by, now, now),
            )
            row = conn.execute(
                "SELECT * FROM session_types WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return SessionType(
                row["id"], row["uuid"], row["name"], row["description"] or ""
            )

    def delete_session_type(self, type_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM session_types WHERE id = ?", (type_id,))

    def list_exercises(self) -> list[Exercise]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM exercises ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                Exercise(r["id"], r["uuid"], r["name"], r["description"] or "")
                for r in rows
            ]

    def add_exercise(
        self, name: str, created_by: int, description: str = ""
    ) -> Exercise:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO exercises
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), created_by, now, now),
            )
            row = conn.execute(
                "SELECT * FROM exercises WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Exercise(
                row["id"], row["uuid"], row["name"], row["description"] or ""
            )

    def delete_exercise(self, exercise_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))

    def list_targets(self) -> list[Target]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM targets ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                Target(
                    r["id"],
                    r["uuid"],
                    r["name"],
                    r["description"] or "",
                    r["photo_path"] or "",
                )
                for r in rows
            ]

    def add_target(
        self,
        name: str,
        created_by: int,
        description: str = "",
        photo_path: str = "",
    ) -> Target:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO targets
                    (uuid, name, description, photo_path, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _uid(),
                    name.strip(),
                    description.strip(),
                    photo_path or "",
                    created_by,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM targets WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Target(
                row["id"],
                row["uuid"],
                row["name"],
                row["description"] or "",
                row["photo_path"] or "",
            )

    def update_target_photo(self, target_id: int, photo_path: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE targets
                SET photo_path = ?, updated_at = ?
                WHERE id = ?
                """,
                (photo_path or "", _now(), target_id),
            )

    def delete_target(self, target_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))

    def get_target_by_name(self, name: str) -> Optional[Target]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM targets WHERE lower(name) = lower(?)",
                (name.strip(),),
            ).fetchone()
            if not row:
                return None
            return Target(
                row["id"],
                row["uuid"],
                row["name"],
                row["description"] or "",
                row["photo_path"] or "",
            )

    def list_distances(self) -> list[Distance]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM distances ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                Distance(r["id"], r["uuid"], r["name"], r["description"] or "")
                for r in rows
            ]

    def add_distance(
        self, name: str, created_by: int, description: str = ""
    ) -> Distance:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO distances
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), created_by, now, now),
            )
            row = conn.execute(
                "SELECT * FROM distances WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Distance(
                row["id"], row["uuid"], row["name"], row["description"] or ""
            )

    def delete_distance(self, distance_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM distances WHERE id = ?", (distance_id,))

    def list_norm_times(self) -> list[NormTime]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM norm_times ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                NormTime(r["id"], r["uuid"], r["name"], r["description"] or "")
                for r in rows
            ]

    def add_norm_time(
        self, name: str, created_by: int, description: str = ""
    ) -> NormTime:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO norm_times
                    (uuid, name, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), description.strip(), created_by, now, now),
            )
            row = conn.execute(
                "SELECT * FROM norm_times WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return NormTime(
                row["id"], row["uuid"], row["name"], row["description"] or ""
            )

    def delete_norm_time(self, norm_time_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM norm_times WHERE id = ?", (norm_time_id,))

    def list_grading_criteria(self) -> list[GradingCriterion]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM grading_criteria ORDER BY name COLLATE NOCASE"
            ).fetchall()
            return [
                GradingCriterion(
                    r["id"],
                    r["uuid"],
                    r["name"],
                    int(r["shots_required"]),
                    float(r["excellent_min"]),
                    float(r["good_min"]),
                    float(r["satisfactory_min"]),
                    r["description"] or "",
                )
                for r in rows
            ]

    def add_grading_criterion(
        self,
        name: str,
        created_by: int,
        shots_required: int,
        excellent_min: float,
        good_min: float,
        satisfactory_min: float,
        description: str = "",
    ) -> GradingCriterion:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO grading_criteria
                    (uuid, name, shots_required, excellent_min, good_min,
                     satisfactory_min, description, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _uid(),
                    name.strip(),
                    int(shots_required),
                    float(excellent_min),
                    float(good_min),
                    float(satisfactory_min),
                    description.strip(),
                    created_by,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM grading_criteria WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return GradingCriterion(
                row["id"],
                row["uuid"],
                row["name"],
                int(row["shots_required"]),
                float(row["excellent_min"]),
                float(row["good_min"]),
                float(row["satisfactory_min"]),
                row["description"] or "",
            )

    def delete_grading_criterion(self, criterion_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM grading_criteria WHERE id = ?", (criterion_id,))

    # ── Sessions ──────────────────────────────────────────

    def add_session(
        self,
        student_id: int,
        session_date: str,
        score: float,
        created_by: int,
        distance: Optional[str] = None,
        weapon: Optional[str] = None,
        shots_count: Optional[int] = None,
        note: str = "",
        raw_meta: Optional[dict] = None,
        exercise: str = "",
        grade: str = "",
        hits: Optional[float] = None,
        norm_score: Optional[float] = None,
        passed: Optional[int] = None,
        conditions: str = "",
        teachers: str = "",
        semester: str = "",
        session_time: str = "",
        journal_grade: Optional[float] = None,
        session_type: str = "",
        target: str = "",
        norm_time: str = "",
    ) -> SessionRow:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO shooting_sessions
                    (uuid, student_id, session_date, score, distance, weapon,
                     shots_count, note, raw_meta, created_by, created_at, updated_at,
                     exercise, grade, hits, norm_score, passed, conditions,
                     teachers, semester, session_time, journal_grade, session_type,
                     target, norm_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _uid(),
                    student_id,
                    session_date,
                    float(score),
                    distance,
                    weapon,
                    shots_count,
                    note,
                    json.dumps(raw_meta or {}, ensure_ascii=False),
                    created_by,
                    now,
                    now,
                    exercise or "",
                    grade or "",
                    hits,
                    norm_score,
                    passed,
                    conditions or "",
                    teachers or "",
                    semester or "",
                    session_time or "",
                    journal_grade,
                    session_type or "",
                    target or "",
                    norm_time or "",
                ),
            )
            row = conn.execute(
                "SELECT * FROM shooting_sessions WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return self._session_from_row(row)

    def list_sessions_for_group(self, group_id: int) -> list[SessionRow]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT ss.*
                FROM shooting_sessions ss
                JOIN students s ON s.id = ss.student_id
                WHERE s.group_id = ?
                ORDER BY ss.session_date ASC, ss.id ASC
                """,
                (group_id,),
            ).fetchall()
            return [self._session_from_row(r) for r in rows]

    def list_group_session_timeline(
        self, group_id: int
    ) -> list[dict[str, Any]]:
        """Агрегаты по датам для графиков взвода."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT ss.session_date AS session_date,
                       COUNT(*) AS cnt,
                       AVG(ss.score) AS avg_score,
                       AVG(ss.hits) AS avg_hits,
                       AVG(ss.shots_count) AS avg_shots,
                       AVG(ss.norm_score) AS avg_norm
                FROM shooting_sessions ss
                JOIN students s ON s.id = ss.student_id
                WHERE s.group_id = ?
                GROUP BY ss.session_date
                ORDER BY ss.session_date ASC
                """,
                (group_id,),
            ).fetchall()
            result = []
            for r in rows:
                result.append(
                    {
                        "session_date": r["session_date"],
                        "cnt": int(r["cnt"] or 0),
                        "avg_score": float(r["avg_score"])
                        if r["avg_score"] is not None
                        else None,
                        "avg_hits": float(r["avg_hits"])
                        if r["avg_hits"] is not None
                        else None,
                        "avg_shots": float(r["avg_shots"])
                        if r["avg_shots"] is not None
                        else None,
                        "avg_norm": float(r["avg_norm"])
                        if r["avg_norm"] is not None
                        else None,
                    }
                )
            return result

    def find_session(
        self,
        student_id: int,
        session_date: str,
        exercise: str = "",
        semester: str = "",
    ) -> Optional[SessionRow]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM shooting_sessions
                WHERE student_id = ?
                  AND session_date = ?
                  AND COALESCE(exercise, '') = ?
                  AND COALESCE(semester, '') = ?
                LIMIT 1
                """,
                (student_id, session_date, exercise or "", semester or ""),
            ).fetchone()
            return self._session_from_row(row) if row else None

    def list_sessions(self, student_id: int) -> list[SessionRow]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM shooting_sessions
                WHERE student_id = ?
                ORDER BY session_date ASC, id ASC
                """,
                (student_id,),
            ).fetchall()
            return [self._session_from_row(r) for r in rows]

    def delete_session(self, session_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM shooting_sessions WHERE id = ?", (session_id,))

    def delete_student(self, student_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM students WHERE id = ?", (student_id,))

    # ── Remarks & media ───────────────────────────────────

    def add_remark(
        self,
        student_id: int,
        text: str,
        created_by: int,
        session_id: Optional[int] = None,
    ) -> Remark:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO remarks
                    (uuid, student_id, session_id, text, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (_uid(), student_id, session_id, text.strip(), created_by, now, now),
            )
            row = conn.execute(
                """
                SELECT r.*, u.full_name AS author_name
                FROM remarks r JOIN users u ON u.id = r.created_by
                WHERE r.id = ?
                """,
                (cur.lastrowid,),
            ).fetchone()
            return Remark(
                row["id"],
                row["uuid"],
                row["student_id"],
                row["session_id"],
                row["text"],
                row["author_name"],
                row["created_at"],
            )

    def list_remarks(self, student_id: int) -> list[Remark]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, u.full_name AS author_name
                FROM remarks r JOIN users u ON u.id = r.created_by
                WHERE r.student_id = ?
                ORDER BY r.created_at DESC
                """,
                (student_id,),
            ).fetchall()
            return [
                Remark(
                    r["id"],
                    r["uuid"],
                    r["student_id"],
                    r["session_id"],
                    r["text"],
                    r["author_name"],
                    r["created_at"],
                )
                for r in rows
            ]

    def add_media(
        self, remark_id: int, kind: str, file_path: str, original_name: str
    ) -> MediaItem:
        now = _now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO media (uuid, remark_id, kind, file_path, original_name, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_uid(), remark_id, kind, file_path, original_name, now),
            )
            row = conn.execute("SELECT * FROM media WHERE id = ?", (cur.lastrowid,)).fetchone()
            return MediaItem(
                row["id"],
                row["uuid"],
                row["remark_id"],
                row["kind"],
                row["file_path"],
                row["original_name"],
                row["created_at"],
            )

    def list_media(self, remark_id: int) -> list[MediaItem]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM media WHERE remark_id = ? ORDER BY created_at",
                (remark_id,),
            ).fetchall()
            return [
                MediaItem(
                    r["id"],
                    r["uuid"],
                    r["remark_id"],
                    r["kind"],
                    r["file_path"],
                    r["original_name"],
                    r["created_at"],
                )
                for r in rows
            ]

    # ── Import profiles ───────────────────────────────────

    def save_import_profile(self, name: str, mapping: dict, user_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO import_profiles (uuid, name, mapping_json, created_by, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (_uid(), name.strip(), json.dumps(mapping, ensure_ascii=False), user_id, _now()),
            )

    def list_import_profiles(self, user_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, mapping_json, created_at
                FROM import_profiles
                WHERE created_by = ?
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
            result = []
            for r in rows:
                result.append(
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "mapping": json.loads(r["mapping_json"]),
                        "created_at": r["created_at"],
                    }
                )
            return result

    # ── settings & sync snapshot ──────────────────────────

    def get_setting(self, key: str, default: str = "") -> str:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def local_owner(self) -> User:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if not row:
                raise RuntimeError("Локальный владелец не инициализирован")
            return self._user_from_row(row)

    def export_snapshot(self) -> dict[str, Any]:
        with self.connect() as conn:
            groups = [dict(r) for r in conn.execute("SELECT * FROM groups").fetchall()]
            students = [dict(r) for r in conn.execute("SELECT * FROM students").fetchall()]
            sessions = [
                dict(r) for r in conn.execute("SELECT * FROM shooting_sessions").fetchall()
            ]
            remarks = [dict(r) for r in conn.execute("SELECT * FROM remarks").fetchall()]
            # медиафайлы на первом этапе — только метаданные путей
            media = [dict(r) for r in conn.execute("SELECT * FROM media").fetchall()]
            weapons = [dict(r) for r in conn.execute("SELECT * FROM weapons").fetchall()]
            session_types = [
                dict(r) for r in conn.execute("SELECT * FROM session_types").fetchall()
            ]
            grading_criteria = [
                dict(r) for r in conn.execute("SELECT * FROM grading_criteria").fetchall()
            ]
            exercises = [
                dict(r) for r in conn.execute("SELECT * FROM exercises").fetchall()
            ]
            targets = [dict(r) for r in conn.execute("SELECT * FROM targets").fetchall()]
            distances = [
                dict(r) for r in conn.execute("SELECT * FROM distances").fetchall()
            ]
            norm_times = [
                dict(r) for r in conn.execute("SELECT * FROM norm_times").fetchall()
            ]
        return {
            "version": 1,
            "groups": groups,
            "students": students,
            "sessions": sessions,
            "remarks": remarks,
            "media": media,
            # опциональные каталоги — старые клиенты их игнорируют
            "weapons": weapons,
            "session_types": session_types,
            "grading_criteria": grading_criteria,
            "exercises": exercises,
            "targets": targets,
            "distances": distances,
            "norm_times": norm_times,
        }

    def import_snapshot(self, payload: dict[str, Any], owner_id: int) -> None:
        """Полная подмена локальных учебных данных снимком с сервера."""
        if not payload:
            return
        now = _now()
        with self.connect() as conn:
            conn.executescript(
                """
                DELETE FROM media;
                DELETE FROM remarks;
                DELETE FROM shooting_sessions;
                DELETE FROM students;
                DELETE FROM group_teachers;
                DELETE FROM groups;
                """
            )
            # Каталоги заменяем только если они есть в снимке (совместимость со старыми клиентами)
            if "weapons" in payload:
                conn.execute("DELETE FROM weapons")
                for w in payload.get("weapons") or []:
                    conn.execute(
                        """
                        INSERT INTO weapons
                            (uuid, name, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            w.get("uuid") or _uid(),
                            w["name"],
                            w.get("description") or "",
                            owner_id,
                            w.get("created_at") or now,
                            w.get("updated_at") or now,
                        ),
                    )
            if "session_types" in payload:
                conn.execute("DELETE FROM session_types")
                for t in payload.get("session_types") or []:
                    conn.execute(
                        """
                        INSERT INTO session_types
                            (uuid, name, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            t.get("uuid") or _uid(),
                            t["name"],
                            t.get("description") or "",
                            owner_id,
                            t.get("created_at") or now,
                            t.get("updated_at") or now,
                        ),
                    )
            if "grading_criteria" in payload:
                conn.execute("DELETE FROM grading_criteria")
                for c in payload.get("grading_criteria") or []:
                    conn.execute(
                        """
                        INSERT INTO grading_criteria
                            (uuid, name, shots_required, excellent_min, good_min,
                             satisfactory_min, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            c.get("uuid") or _uid(),
                            c["name"],
                            int(c.get("shots_required") or 4),
                            float(c.get("excellent_min") if c.get("excellent_min") is not None else 4),
                            float(c.get("good_min") if c.get("good_min") is not None else 3),
                            float(
                                c.get("satisfactory_min")
                                if c.get("satisfactory_min") is not None
                                else 2
                            ),
                            c.get("description") or "",
                            owner_id,
                            c.get("created_at") or now,
                            c.get("updated_at") or now,
                        ),
                    )
            if "exercises" in payload:
                conn.execute("DELETE FROM exercises")
                for e in payload.get("exercises") or []:
                    conn.execute(
                        """
                        INSERT INTO exercises
                            (uuid, name, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            e.get("uuid") or _uid(),
                            e["name"],
                            e.get("description") or "",
                            owner_id,
                            e.get("created_at") or now,
                            e.get("updated_at") or now,
                        ),
                    )
            if "targets" in payload:
                conn.execute("DELETE FROM targets")
                for t in payload.get("targets") or []:
                    conn.execute(
                        """
                        INSERT INTO targets
                            (uuid, name, description, photo_path, created_by,
                             created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            t.get("uuid") or _uid(),
                            t["name"],
                            t.get("description") or "",
                            t.get("photo_path") or "",
                            owner_id,
                            t.get("created_at") or now,
                            t.get("updated_at") or now,
                        ),
                    )
            if "distances" in payload:
                conn.execute("DELETE FROM distances")
                for d in payload.get("distances") or []:
                    conn.execute(
                        """
                        INSERT INTO distances
                            (uuid, name, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            d.get("uuid") or _uid(),
                            d["name"],
                            d.get("description") or "",
                            owner_id,
                            d.get("created_at") or now,
                            d.get("updated_at") or now,
                        ),
                    )
            if "norm_times" in payload:
                conn.execute("DELETE FROM norm_times")
                for n in payload.get("norm_times") or []:
                    conn.execute(
                        """
                        INSERT INTO norm_times
                            (uuid, name, description, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            n.get("uuid") or _uid(),
                            n["name"],
                            n.get("description") or "",
                            owner_id,
                            n.get("created_at") or now,
                            n.get("updated_at") or now,
                        ),
                    )

            uuid_to_group: dict[str, int] = {}
            for g in payload.get("groups") or []:
                cur = conn.execute(
                    """
                    INSERT INTO groups (uuid, name, description, created_by, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        g.get("uuid") or _uid(),
                        g["name"],
                        g.get("description") or "",
                        owner_id,
                        g.get("created_at") or now,
                        g.get("updated_at") or now,
                    ),
                )
                uuid_to_group[g.get("uuid") or ""] = int(cur.lastrowid)
                conn.execute(
                    "INSERT OR IGNORE INTO group_teachers (group_id, teacher_id) VALUES (?, ?)",
                    (cur.lastrowid, owner_id),
                )

            old_student: dict[int, int] = {}
            uuid_to_student: dict[str, int] = {}
            for s in payload.get("students") or []:
                gid = None
                if s.get("group_id") is not None:
                    # восстановим по uuid группы, если есть в снимке
                    for g in payload.get("groups") or []:
                        if g.get("id") == s.get("group_id"):
                            gid = uuid_to_group.get(g.get("uuid") or "")
                            break
                cur = conn.execute(
                    """
                    INSERT INTO students
                        (uuid, full_name, personal_number, group_id, created_by,
                         rank, course, specialty, phone, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        s.get("uuid") or _uid(),
                        s["full_name"],
                        s.get("personal_number") or "",
                        gid,
                        owner_id,
                        s.get("rank") or "",
                        s.get("course") or "",
                        s.get("specialty") or "",
                        s.get("phone") or "",
                        s.get("notes") or "",
                        s.get("created_at") or now,
                        s.get("updated_at") or now,
                    ),
                )
                new_id = int(cur.lastrowid)
                if s.get("id") is not None:
                    old_student[int(s["id"])] = new_id
                uuid_to_student[s.get("uuid") or ""] = new_id

            old_session: dict[int, int] = {}
            for sess in payload.get("sessions") or []:
                sid = old_student.get(int(sess["student_id"])) if sess.get("student_id") else None
                if sid is None:
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO shooting_sessions
                        (uuid, student_id, session_date, score, distance, weapon,
                         shots_count, note, raw_meta, created_by, created_at, updated_at,
                         exercise, grade, hits, norm_score, passed, conditions,
                         teachers, semester, session_time, journal_grade, session_type,
                         target, norm_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sess.get("uuid") or _uid(),
                        sid,
                        sess["session_date"],
                        float(sess["score"]),
                        sess.get("distance"),
                        sess.get("weapon"),
                        sess.get("shots_count"),
                        sess.get("note") or "",
                        sess.get("raw_meta") or "{}",
                        owner_id,
                        sess.get("created_at") or now,
                        sess.get("updated_at") or now,
                        sess.get("exercise") or "",
                        sess.get("grade") or "",
                        sess.get("hits"),
                        sess.get("norm_score"),
                        sess.get("passed"),
                        sess.get("conditions") or "",
                        sess.get("teachers") or "",
                        sess.get("semester") or "",
                        sess.get("session_time") or "",
                        sess.get("journal_grade"),
                        sess.get("session_type") or "",
                        sess.get("target") or "",
                        sess.get("norm_time") or "",
                    ),
                )
                if sess.get("id") is not None:
                    old_session[int(sess["id"])] = int(cur.lastrowid)

            old_remark: dict[int, int] = {}
            for r in payload.get("remarks") or []:
                sid = old_student.get(int(r["student_id"])) if r.get("student_id") else None
                if sid is None:
                    continue
                session_id = None
                if r.get("session_id") is not None:
                    session_id = old_session.get(int(r["session_id"]))
                cur = conn.execute(
                    """
                    INSERT INTO remarks
                        (uuid, student_id, session_id, text, created_by, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r.get("uuid") or _uid(),
                        sid,
                        session_id,
                        r.get("text") or "",
                        owner_id,
                        r.get("created_at") or now,
                        r.get("updated_at") or now,
                    ),
                )
                if r.get("id") is not None:
                    old_remark[int(r["id"])] = int(cur.lastrowid)

            for m in payload.get("media") or []:
                rid = old_remark.get(int(m["remark_id"])) if m.get("remark_id") else None
                if rid is None:
                    continue
                conn.execute(
                    """
                    INSERT INTO media
                        (uuid, remark_id, kind, file_path, original_name, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        m.get("uuid") or _uid(),
                        rid,
                        m["kind"],
                        m["file_path"],
                        m.get("original_name") or "",
                        m.get("created_at") or now,
                    ),
                )

    # ── helpers ───────────────────────────────────────────

    @staticmethod
    def _user_from_row(row: sqlite3.Row) -> User:
        return User(
            id=row["id"],
            uuid=row["uuid"],
            login=row["login"],
            full_name=row["full_name"],
            role=row["role"],
            access_key=row["access_key"],
            online_enabled=bool(row["online_enabled"]),
            status=row["status"],
        )

    @staticmethod
    def _row_get(row: sqlite3.Row, key: str, default=None):
        try:
            value = row[key]
        except (IndexError, KeyError):
            return default
        return default if value is None else value

    @classmethod
    def _student_from_row(cls, row: sqlite3.Row) -> Student:
        return Student(
            id=row["id"],
            uuid=row["uuid"],
            full_name=row["full_name"],
            personal_number=row["personal_number"] or "",
            group_id=row["group_id"],
            group_name=row["group_name"],
            created_by=row["created_by"],
            rank=cls._row_get(row, "rank", "") or "",
            course=cls._row_get(row, "course", "") or "",
            specialty=cls._row_get(row, "specialty", "") or "",
            phone=cls._row_get(row, "phone", "") or "",
            notes=cls._row_get(row, "notes", "") or "",
        )

    @classmethod
    def _session_from_row(cls, row: sqlite3.Row) -> SessionRow:
        return SessionRow(
            id=row["id"],
            uuid=row["uuid"],
            student_id=row["student_id"],
            session_date=row["session_date"],
            score=float(row["score"]),
            distance=row["distance"],
            weapon=row["weapon"],
            shots_count=row["shots_count"],
            note=row["note"] or "",
            exercise=cls._row_get(row, "exercise", "") or "",
            grade=cls._row_get(row, "grade", "") or "",
            hits=cls._row_get(row, "hits"),
            norm_score=cls._row_get(row, "norm_score"),
            passed=cls._row_get(row, "passed"),
            conditions=cls._row_get(row, "conditions", "") or "",
            teachers=cls._row_get(row, "teachers", "") or "",
            semester=cls._row_get(row, "semester", "") or "",
            session_time=cls._row_get(row, "session_time", "") or "",
            journal_grade=cls._row_get(row, "journal_grade"),
            session_type=cls._row_get(row, "session_type", "") or "",
            target=cls._row_get(row, "target", "") or "",
            norm_time=cls._row_get(row, "norm_time", "") or "",
        )
