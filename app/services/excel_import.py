from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd

# Поля, которые умеет понимать приложение.
# Обязательные для графика: student_name + date + score
FIELD_LABELS = {
    "student_name": "ФИО ученика *",
    "date": "Дата стрельбы *",
    "score": "Результат / очки *",
    "personal_number": "Личный номер",
    "group_name": "Группа / взвод",
    "rank": "Звание",
    "course": "Курс / год",
    "specialty": "Специальность",
    "distance": "Дистанция",
    "weapon": "Оружие",
    "exercise": "Упражнение",
    "shots_count": "Кол-во выстрелов",
    "hits": "Попадания",
    "norm_score": "Норматив",
    "grade": "Оценка",
    "passed": "Сдал / не сдал",
    "conditions": "Условия",
    "note": "Примечание",
}

REQUIRED_FIELDS = ("student_name", "date", "score")


@dataclass
class ImportPreview:
    path: Path
    sheet_names: list[str]
    columns: list[str]
    sample_rows: list[dict[str, Any]]
    dataframe: pd.DataFrame


def load_workbook_preview(path: str | Path, sheet: Optional[str] = None) -> ImportPreview:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        xl = pd.ExcelFile(path)
        sheet_names = xl.sheet_names
        use_sheet = sheet or sheet_names[0]
        df = pd.read_excel(path, sheet_name=use_sheet, dtype=object)
    elif suffix in {".csv", ".tsv"}:
        sep = "\t" if suffix == ".tsv" else ","
        df = pd.read_csv(path, sep=sep, dtype=object)
        sheet_names = ["CSV"]
        use_sheet = "CSV"
    else:
        raise ValueError(f"Неподдерживаемый формат: {suffix}")

    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    sample = df.head(8).fillna("").to_dict(orient="records")
    return ImportPreview(
        path=path,
        sheet_names=sheet_names,
        columns=list(df.columns),
        sample_rows=sample,
        dataframe=df,
    )


def guess_mapping(columns: list[str]) -> dict[str, Optional[str]]:
    """Эвристики по названиям колонок — стартовая подсказка в мастере."""
    mapping: dict[str, Optional[str]] = {k: None for k in FIELD_LABELS}
    lowered = {c: c.lower().replace("ё", "е") for c in columns}

    rules: dict[str, tuple[str, ...]] = {
        "student_name": ("фио", "ф.и.о", "фамилия", "курсант", "ученик", "имя", "name"),
        "date": ("дата", "date", "день"),
        "score": ("очк", "балл", "результат", "score", "итог"),
        "personal_number": ("личн", "жетон", "лн"),
        "group_name": ("взвод", "групп", "рота", "отделение", "group"),
        "rank": ("зван", "rank"),
        "course": ("курс", "год обуч"),
        "specialty": ("специальн", "профиль"),
        "distance": ("дистан", "дальност", "meter"),
        "weapon": ("оруж", "автомат", "пистолет", "weapon"),
        "exercise": ("упражн", "exercise", "укс"),
        "shots_count": ("выстрел", "патрон", "shots"),
        "hits": ("попадан", "hits"),
        "norm_score": ("норматив", "норма", "norm"),
        "grade": ("оценк", "grade"),
        "passed": ("сдал", "зачёт", "зачет", "passed"),
        "conditions": ("услов", "погод", "ночь", "день"),
        "note": ("прим", "замечан", "коммент", "note"),
    }

    used: set[str] = set()
    for field, keywords in rules.items():
        for col, low in lowered.items():
            if col in used:
                continue
            if any(k in low for k in keywords):
                mapping[field] = col
                used.add(col)
                break
    return mapping


def _parse_date(value: Any) -> Optional[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y.%m.%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date().isoformat()
        except ValueError:
            continue
    try:
        return pd.to_datetime(text, dayfirst=True).date().isoformat()
    except Exception:
        return None


def _parse_float(value: Any) -> Optional[float]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", ".").replace("%", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def apply_mapping(
    df: pd.DataFrame, mapping: dict[str, Optional[str]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Преобразует DataFrame по выбранному сопоставлению колонок."""
    missing = [f for f in REQUIRED_FIELDS if not mapping.get(f)]
    if missing:
        labels = ", ".join(FIELD_LABELS[m] for m in missing)
        raise ValueError(f"Не сопоставлены обязательные поля: {labels}")

    rows: list[dict[str, Any]] = []
    errors: list[str] = []

    for idx, raw in df.iterrows():
        line_no = int(idx) + 2  # учитываем заголовок Excel
        name_col = mapping["student_name"]
        date_col = mapping["date"]
        score_col = mapping["score"]

        name = str(raw.get(name_col, "")).strip() if name_col else ""
        if not name or name.lower() == "nan":
            continue

        date_val = _parse_date(raw.get(date_col)) if date_col else None
        score_val = _parse_float(raw.get(score_col)) if score_col else None
        if not date_val or score_val is None:
            errors.append(f"Строка {line_no}: пропуск — нет даты или результата ({name})")
            continue

        def opt(field: str) -> Optional[str]:
            col = mapping.get(field)
            if not col:
                return None
            v = raw.get(col)
            if v is None or (isinstance(v, float) and pd.isna(v)):
                return None
            text = str(v).strip()
            return text if text and text.lower() != "nan" else None

        shots = None
        if mapping.get("shots_count"):
            parsed = _parse_float(raw.get(mapping["shots_count"]))
            shots = int(parsed) if parsed is not None else None

        hits = None
        if mapping.get("hits"):
            hits = _parse_float(raw.get(mapping["hits"]))

        norm_score = None
        if mapping.get("norm_score"):
            norm_score = _parse_float(raw.get(mapping["norm_score"]))

        passed = None
        passed_raw = opt("passed")
        if passed_raw:
            low = passed_raw.lower()
            if low in {"1", "да", "сдал", "зачёт", "зачет", "true", "yes", "+"}:
                passed = 1
            elif low in {"0", "нет", "не сдал", "false", "no", "-"}:
                passed = 0

        rows.append(
            {
                "student_name": name,
                "date": date_val,
                "score": score_val,
                "personal_number": opt("personal_number") or "",
                "group_name": opt("group_name"),
                "rank": opt("rank") or "",
                "course": opt("course") or "",
                "specialty": opt("specialty") or "",
                "distance": opt("distance"),
                "weapon": opt("weapon"),
                "exercise": opt("exercise") or "",
                "shots_count": shots,
                "hits": hits,
                "norm_score": norm_score,
                "grade": opt("grade") or "",
                "passed": passed,
                "conditions": opt("conditions") or "",
                "note": opt("note") or "",
                "raw": {str(k): ("" if pd.isna(v) else v) for k, v in raw.items()},
            }
        )
    return rows, errors
