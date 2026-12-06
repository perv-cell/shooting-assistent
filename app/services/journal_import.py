from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

# Подписи колонок внутри блока занятия
_SCORE_LABELS = {
    "итог": "score",
    "итог в журнал": "journal_grade",
    "журнал": "journal_grade",
    "расход": "ammo",
    "проб.": "probe",
    "проб": "probe",
    "проб. лев": "probe_left",
    "проб.прав": "probe_right",
    "проб. прав": "probe_right",
    "левая": "left",
    "правая": "right",
    "время": "time_result",
    "направление": "direction",
    "direction": "direction",
}

_SKIP_SHEET_HINTS = ("расп", "лист1", "зачёт", "зачет")
_JOURNAL_SHEET_HINTS = ("сем", "руза", "выезд", "сбор")
_WEEKDAYS = {
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
}
_CODE_RE = re.compile(r"^(п\.|уч\.|доп)", re.IGNORECASE)
_PLATOON_RE = re.compile(r"(\d{3,4})")


@dataclass
class LessonBlock:
    sheet: str
    semester: str
    start_col: int
    end_col: int
    labels: list[tuple[int, str]]  # (col, raw label)
    date: Optional[str] = None
    time: Optional[str] = None
    teachers: str = ""
    exercise_code: str = ""
    description: str = ""


@dataclass
class StudentResult:
    student_name: str
    sheet: str
    semester: str
    lesson_date: str
    lesson_time: str
    teachers: str
    exercise_code: str
    description: str
    score: Optional[float]
    journal_grade: Optional[float]
    ammo: Optional[int]
    attempts: dict[str, Any] = field(default_factory=dict)
    raw_cells: dict[str, Any] = field(default_factory=dict)


@dataclass
class JournalParseResult:
    path: Path
    platoon_hint: str
    sheets: list[str]
    lessons: list[LessonBlock]
    results: list[StudentResult]
    roster: list[str]
    warnings: list[str] = field(default_factory=list)

    @property
    def student_names(self) -> list[str]:
        names = {r.student_name for r in self.results}
        names.update(self.roster)
        return sorted(names)


def guess_platoon_from_filename(path: Path) -> str:
    m = _PLATOON_RE.search(path.stem)
    return m.group(1) if m else path.stem.strip()


def is_journal_sheet(name: str) -> bool:
    low = name.strip().lower().replace("ё", "е")
    if any(h in low for h in _SKIP_SHEET_HINTS):
        return False
    if any(h in low for h in _JOURNAL_SHEET_HINTS):
        return True
    # запасной вариант: лист с типичной шапкой разберём по содержимому
    return True


def parse_journal_workbook(path: str | Path) -> JournalParseResult:
    path = Path(path)
    wb = load_workbook(path, data_only=True)
    warnings: list[str] = []
    lessons: list[LessonBlock] = []
    results: list[StudentResult] = []
    roster: list[str] = []

    for sheet_name in wb.sheetnames:
        low = sheet_name.strip().lower().replace("ё", "е")
        if "лист1" in low or "состав" in low:
            roster.extend(_parse_roster_sheet(wb[sheet_name]))
            continue
        if any(h in low for h in ("расп", "зачет", "зачёт")):
            continue
        if not is_journal_sheet(sheet_name):
            continue
        try:
            sheet_lessons, sheet_results, sheet_warn = _parse_journal_sheet(
                wb[sheet_name], sheet_name
            )
        except Exception as exc:  # noqa: BLE001 — хотим продолжить другие листы
            warnings.append(f"Лист «{sheet_name}»: не разобран ({exc})")
            continue
        lessons.extend(sheet_lessons)
        results.extend(sheet_results)
        warnings.extend(sheet_warn)

    if not lessons and not results and not roster:
        warnings.append("Не найдено ни одного журнального листа с занятиями или составом.")

    return JournalParseResult(
        path=path,
        platoon_hint=guess_platoon_from_filename(path),
        sheets=list(wb.sheetnames),
        lessons=lessons,
        results=results,
        roster=_unique_preserve(roster),
        warnings=warnings,
    )


def _unique_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _parse_roster_sheet(ws: Worksheet) -> list[str]:
    names: list[str] = []
    for r in range(1, min(ws.max_row or 0, 200) + 1):
        a = ws.cell(r, 1).value
        b = ws.cell(r, 2).value
        if not isinstance(b, str):
            continue
        name = b.strip()
        if not name or "ф.и.о" in name.lower() or "фамил" in name.lower():
            continue
        if isinstance(a, (int, float)) or (isinstance(a, str) and a.strip().isdigit()):
            names.append(name)
        elif len(name.split()) >= 2 and not name.lower().startswith("рабоч"):
            # строка состава без номера
            names.append(name)
    return names


def _parse_journal_sheet(
    ws: Worksheet, sheet_name: str
) -> tuple[list[LessonBlock], list[StudentResult], list[str]]:
    warnings: list[str] = []
    name_row = _find_name_header_row(ws)
    if name_row is None:
        return [], [], [f"Лист «{sheet_name}»: не найдена строка «Фамилия»"]

    sub_row = name_row + 1
    semester = _semester_from_sheet(sheet_name)
    blocks = _detect_lesson_blocks(ws, name_row, sub_row, sheet_name, semester)
    if not blocks:
        return [], [], [f"Лист «{sheet_name}»: блоки занятий не найдены"]

    students = _read_students(ws, name_row)
    if not students:
        warnings.append(f"Лист «{sheet_name}»: нет строк с курсантами")

    results: list[StudentResult] = []
    for block in blocks:
        if not block.date:
            warnings.append(
                f"Лист «{sheet_name}», колонки {block.start_col}-{block.end_col}: нет даты — пропуск"
            )
            continue
        for row_idx, student_name in students:
            parsed = _read_student_in_block(ws, row_idx, student_name, block)
            if parsed is not None:
                results.append(parsed)

    return blocks, results, warnings


def _find_name_header_row(ws: Worksheet) -> Optional[int]:
    max_r = min(ws.max_row or 0, 30)
    for r in range(1, max_r + 1):
        for c in range(1, 5):
            v = ws.cell(r, c).value
            if isinstance(v, str) and "амили" in v.lower():
                return r
    return None


def _semester_from_sheet(sheet_name: str) -> str:
    return sheet_name.strip()


def _lesson_scan_start(ws: Worksheet, sub_row: int) -> int:
    """Где начинать искать блоки занятий.

    Полный журнал: сводка в C–K, занятия с ~M.
    Короткий (Руза и т.п.): «Проб./Итог» сразу в C.
    """
    early_hits = 0
    for c in range(3, 12):
        v = ws.cell(sub_row, c).value
        if not isinstance(v, str):
            continue
        role = _map_label(v)
        if role in {"score", "journal_grade", "ammo", "probe", "left", "right"} or (
            role and str(role).startswith("probe")
        ):
            early_hits += 1
    return 3 if early_hits >= 2 else 12


def _normalize_label(raw: str) -> str:
    text = str(raw).strip().lower().replace("ё", "е")
    text = re.sub(r"\s+", " ", text)
    return text


def _map_label(raw: str) -> Optional[str]:
    norm = _normalize_label(raw)
    if norm in _SCORE_LABELS:
        return _SCORE_LABELS[norm]
    for key, field_name in _SCORE_LABELS.items():
        if key in norm:
            return field_name
    # свободные подписи вроде «эстафета», «ПМ-4…» — доп. попытка
    if norm and not norm.startswith("unnamed"):
        return f"extra:{raw.strip()}"
    return None


def _detect_lesson_blocks(
    ws: Worksheet,
    name_row: int,
    sub_row: int,
    sheet_name: str,
    semester: str,
) -> list[LessonBlock]:
    max_c = ws.max_column or 0
    # Сводка обычно в C–K (посещения/расход/%); на коротких листах (Руза)
    # занятия начинаются сразу с колонки C.
    start_scan = _lesson_scan_start(ws, sub_row)
    labeled: list[tuple[int, str]] = []
    for c in range(start_scan, max_c + 1):
        v = ws.cell(sub_row, c).value
        if v is None:
            continue
        text = str(v).strip()
        if text:
            labeled.append((c, text))

    if not labeled:
        return []

    groups: list[list[tuple[int, str]]] = []
    current = [labeled[0]]
    for item in labeled[1:]:
        if item[0] == current[-1][0] + 1:
            current.append(item)
        else:
            groups.append(current)
            current = [item]
    groups.append(current)

    # Внутри сплошной ленты (как на «Руза») режем по датам в шапке
    # и по повторному старту «Проб.» после итога/расхода.
    split_groups: list[list[tuple[int, str]]] = []
    for group in groups:
        split_groups.extend(_split_contiguous_group(ws, name_row, group))

    blocks: list[LessonBlock] = []
    for group in split_groups:
        roles = {_map_label(lbl) for _, lbl in group}
        roles.discard(None)
        useful = {
            r
            for r in roles
            if r
            and (
                r in {"score", "journal_grade", "ammo", "probe", "left", "right"}
                or str(r).startswith("extra:")
                or str(r).startswith("probe")
            )
        }
        # один только «Расход» без попыток/итога — не занятие
        if not useful or useful == {"ammo"}:
            continue
        start_col, end_col = group[0][0], group[-1][0]
        meta = _extract_block_meta(ws, name_row, start_col, end_col)
        # код «п.» без номера на выездах — нормализуем
        code = meta.get("code") or ""
        if code.strip().lower() in {"п.", "п", "уч.", "доп.", "доп"}:
            code = ""
        blocks.append(
            LessonBlock(
                sheet=sheet_name,
                semester=semester,
                start_col=start_col,
                end_col=end_col,
                labels=group,
                date=meta.get("date"),
                time=meta.get("time"),
                teachers=meta.get("teachers") or "",
                exercise_code=code,
                description=meta.get("description") or "",
            )
        )
    return blocks


def _header_has_date(ws: Worksheet, name_row: int, col: int) -> bool:
    for r in range(1, name_row):
        v = ws.cell(r, col).value
        if isinstance(v, datetime):
            return True
        if isinstance(v, date) and not isinstance(v, datetime):
            return True
    return False


def _is_lesson_start_col(
    ws: Worksheet, name_row: int, col: int, label: str
) -> bool:
    """Колонка-старт занятия: дата + «Проб.» (не дата в колонке «Расход»)."""
    role = _map_label(label)
    if role == "ammo":
        return False
    if not _header_has_date(ws, name_row, col):
        return False
    # типичный старт — Проб./Итог в первой колонке блока
    if role in {"probe", "score", "left", "right"} or (
        role and str(role).startswith("probe")
    ):
        return True
    # или в этой колонке есть код пункта / преподаватели
    for r in range(1, name_row):
        v = ws.cell(r, col).value
        if isinstance(v, str):
            text = v.strip()
            if _CODE_RE.match(text) or _looks_like_teachers(text):
                return True
    return False


def _split_contiguous_group(
    ws: Worksheet, name_row: int, group: list[tuple[int, str]]
) -> list[list[tuple[int, str]]]:
    if len(group) <= 1:
        return [group]

    starts = {
        col
        for col, label in group
        if _is_lesson_start_col(ws, name_row, col, label)
    }
    if len(starts) >= 2:
        parts: list[list[tuple[int, str]]] = []
        current: list[tuple[int, str]] = []
        for col, label in group:
            if col in starts and current:
                parts.append(current)
                current = []
            current.append((col, label))
        if current:
            parts.append(current)
        return parts

    # Запасной вариант (листы без пустых колонок): новый блок, если
    # снова «Проб.» после «Итог в журнал»/«Расход». Обычный «Итог»
    # внутри занятия (несколько попыток) не режет блок.
    parts: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    seen_end = False
    for col, label in group:
        role = _map_label(label)
        is_probe = role == "probe" or (role or "").startswith("probe")
        if current and seen_end and is_probe:
            parts.append(current)
            current = []
            seen_end = False
        current.append((col, label))
        if role in {"journal_grade", "ammo"}:
            seen_end = True
    if current:
        parts.append(current)
    return parts if parts else [group]


def _extract_block_meta(
    ws: Worksheet, name_row: int, start_col: int, end_col: int
) -> dict[str, Optional[str]]:
    # Типичная раскладка журнала кафедры:
    # R2 код пункта / дата, R3 дата, R4 время, R5 преподы, R6 день недели, R7 описание
    meta: dict[str, Optional[str]] = {
        "date": None,
        "time": None,
        "teachers": None,
        "code": None,
        "description": None,
    }

    dates: list[date] = []
    times: list[time] = []
    codes: list[str] = []
    teachers: list[str] = []
    descriptions: list[str] = []

    for r in range(1, name_row):
        for c in range(start_col, end_col + 1):
            v = ws.cell(r, c).value
            if v is None:
                continue
            if isinstance(v, datetime):
                dates.append(v.date())
                continue
            if isinstance(v, date) and not isinstance(v, datetime):
                dates.append(v)
                continue
            if isinstance(v, time):
                times.append(v)
                continue
            if not isinstance(v, str):
                continue
            text = v.strip()
            if not text:
                continue
            low = text.lower().replace("ё", "е")
            if low in _WEEKDAYS:
                continue
            if _CODE_RE.match(text) or re.match(r"^п\.\d", text, re.I):
                codes.append(text)
                continue
            if r <= 5 and _looks_like_teachers(text):
                teachers.append(_normalize_teachers(text))
                continue
            if r >= 6 or (len(text) > 12 and not _looks_like_teachers(text)):
                descriptions.append(text)
            elif _looks_like_teachers(text):
                teachers.append(_normalize_teachers(text))
            else:
                descriptions.append(text)

    if dates:
        # предпочитаем дату из «начала» блока (обычно row 3), иначе первую
        meta["date"] = dates[0].isoformat() if len(dates) == 1 else _prefer_block_date(ws, start_col, end_col, name_row, dates)
    if times:
        t = times[0]
        meta["time"] = f"{t.hour:02d}:{t.minute:02d}"
    if codes:
        meta["code"] = codes[0]
    if teachers:
        meta["teachers"] = teachers[0]
    if descriptions:
        # самое информативное описание
        meta["description"] = max(descriptions, key=len)

    return meta


def _prefer_block_date(
    ws: Worksheet,
    start_col: int,
    end_col: int,
    name_row: int,
    dates: list[date],
) -> str:
    # Дата в первой колонке блока (часто row 3) важнее даты в колонке «Расход» (row 2)
    for r in range(1, name_row):
        v = ws.cell(r, start_col).value
        if isinstance(v, datetime):
            return v.date().isoformat()
        if isinstance(v, date) and not isinstance(v, datetime):
            return v.isoformat()
    return dates[0].isoformat()


_NOT_TEACHER_WORDS = {
    "отработка",
    "зачет",
    "зачёт",
    "теория",
    "практика",
    "тир",
    "выезд",
    "сдача",
    "контроль",
    "допуск",
    "пятница",
    "четверг",
    "вторник",
    "среда",
    "понедельник",
    "суббота",
    "воскресенье",
    "мишень",
    "упр",
    "направление",
}


def _looks_like_teachers(text: str) -> bool:
    # «Ким,Петров» / «Ким» / «Ким, Юшкевич»
    parts = [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]
    if not parts:
        return False
    if len(text) > 40:
        return False
    for p in parts:
        if not re.fullmatch(r"[A-Za-zА-Яа-яЁё\-]+", p):
            return False
        if len(p) < 3:
            return False
        if p.casefold().replace("ё", "е") in _NOT_TEACHER_WORDS:
            return False
    return True


def _normalize_teachers(text: str) -> str:
    parts = [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]
    return ", ".join(parts)


def _read_students(ws: Worksheet, name_row: int) -> list[tuple[int, str]]:
    students: list[tuple[int, str]] = []
    empty_streak = 0
    for r in range(name_row + 2, (ws.max_row or 0) + 1):
        num = ws.cell(r, 1).value
        name = ws.cell(r, 2).value
        if isinstance(name, str) and name.strip():
            # строки итогов/справки без номера пропускаем
            if isinstance(num, (int, float)) or (
                isinstance(num, str) and num.strip().isdigit()
            ):
                students.append((r, name.strip()))
                empty_streak = 0
                continue
        if name is None and num is None:
            empty_streak += 1
            if empty_streak >= 3:
                break
        # «Всего», видео и т.п. — конец списка
        if isinstance(name, str) and name.strip().lower() in {"всего", "итого"}:
            break
    return students


def _as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value != value:  # NaN
            return None
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace(",", ".")
        if not text or text.startswith("#"):
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _read_student_in_block(
    ws: Worksheet, row_idx: int, student_name: str, block: LessonBlock
) -> Optional[StudentResult]:
    attempts: dict[str, Any] = {}
    raw_cells: dict[str, Any] = {}
    score: Optional[float] = None
    journal: Optional[float] = None
    ammo: Optional[float] = None
    extras: list[tuple[str, float]] = []

    role_counts: dict[str, int] = {}
    for col, label in block.labels:
        value = ws.cell(row_idx, col).value
        raw_cells[label] = value
        num = _as_float(value)
        role = _map_label(label)
        if role is None:
            continue
        if role.startswith("extra:"):
            if num is not None:
                extras.append((label, num))
                attempts[label] = num
            continue
        # несколько одинаковых ролей (Проб./Проб.)
        role_counts[role] = role_counts.get(role, 0) + 1
        key = role if role_counts[role] == 1 else f"{role}_{role_counts[role]}"
        if num is not None:
            attempts[key] = num
        if role == "score" and num is not None and score is None:
            # берём последний «Итог», если их несколько — перезапишем ниже
            score = num
        elif role == "score" and num is not None:
            score = num
        elif role == "journal_grade" and num is not None:
            journal = num
        elif role == "ammo" and num is not None:
            ammo = num

    # если «Итог» встречался несколько раз — уже в score последний;
    # если итога нет, пробуем среднее по попыткам left/right/probe/extra
    if score is None and journal is None:
        attempt_vals = [
            v
            for k, v in attempts.items()
            if isinstance(v, (int, float))
            and not str(k).startswith("ammo")
            and "time" not in str(k)
        ]
        if attempt_vals:
            score = sum(attempt_vals) / len(attempt_vals)

    has_data = any(
        _as_float(v) is not None
        for v in raw_cells.values()
    )
    if not has_data:
        return None

    primary = journal if journal is not None else score
    if primary is None:
        primary = 0.0

    return StudentResult(
        student_name=student_name,
        sheet=block.sheet,
        semester=block.semester,
        lesson_date=block.date or "",
        lesson_time=block.time or "",
        teachers=block.teachers,
        exercise_code=block.exercise_code,
        description=block.description,
        score=float(primary),
        journal_grade=journal,
        ammo=int(ammo) if ammo is not None else None,
        attempts=attempts,
        raw_cells={k: ("" if v is None else v) for k, v in raw_cells.items()},
    )
