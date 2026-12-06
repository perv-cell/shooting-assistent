from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from app.db import Student
from app.services.tesseract_runtime import configure_pytesseract


@dataclass
class ParsedResultRow:
    raw_name: str
    hits: Optional[float] = None
    score: Optional[float] = None
    time_text: str = ""
    raw_line: str = ""


@dataclass
class MatchedResultRow:
    parsed: ParsedResultRow
    student_id: Optional[int] = None
    student_name: str = ""
    confidence: float = 0.0
    status: str = "unknown"  # matched | review | unknown


@dataclass
class PhotoParseResult:
    rows: list[MatchedResultRow] = field(default_factory=list)
    raw_text: str = ""
    engine: str = ""
    error: str = ""


_TIME_RE = re.compile(
    r"(?P<t>\d{1,2}\s*[:.]\s*\d{1,2}|\d+(?:[.,]\d+)?\s*(?:сек|мин)?|\d+\s*мин(?:\s*\d+\s*сек)?)",
    re.IGNORECASE,
)
_HITS_RE = re.compile(
    r"(?P<a>\d+(?:[.,]\d+)?)\s*(?:/|из)\s*(?P<b>\d+(?:[.,]\d+)?)|"
    r"(?P<h>\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)


def ocr_available() -> tuple[bool, str]:
    """Проверяет встроенный/системный Tesseract и pytesseract."""
    return configure_pytesseract()


def extract_text_from_image(path: str | Path) -> tuple[str, str]:
    """OCR изображения. Возвращает (текст, имя_движка)."""
    ok, info = ocr_available()
    if not ok:
        raise RuntimeError(info)

    from PIL import Image, ImageOps, ImageFilter
    import pytesseract

    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    # усиливаем контраст для скринов таблиц
    gray = ImageOps.grayscale(image)
    gray = ImageOps.autocontrast(gray)
    gray = gray.filter(ImageFilter.SHARPEN)

    langs = []
    try:
        available = set(pytesseract.get_languages(config=""))
    except Exception:
        available = set()
    for lang in ("rus", "eng"):
        if not available or lang in available:
            langs.append(lang)
    lang = "+".join(langs) if langs else "eng"

    config = "--psm 6"
    text = pytesseract.image_to_string(gray, lang=lang, config=config)
    return text or "", f"tesseract:{lang}"


_LAT_TO_CYR = str.maketrans(
    {
        "a": "а",
        "b": "б",
        "c": "к",
        "d": "д",
        "e": "е",
        "f": "ф",
        "g": "г",
        "h": "х",
        "i": "и",
        "j": "й",
        "k": "к",
        "l": "л",
        "m": "м",
        "n": "н",
        "o": "о",
        "p": "п",
        "q": "к",
        "r": "р",
        "s": "с",
        "t": "т",
        "u": "у",
        "v": "в",
        "w": "в",
        "x": "кс",
        "y": "ы",
        "z": "з",
    }
)


def _normalize_name(value: str) -> str:
    text = (value or "").strip().lower().replace("ё", "е")
    text = re.sub(r"[^\w\s.\-]+", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _fold_name(value: str) -> str:
    """Нормализация + грубая латиница→кириллица для OCR-ников."""
    text = _normalize_name(value)
    # многосимвольные замены до посимвольных
    replacements = (
        ("sh", "ш"),
        ("ch", "ч"),
        ("zh", "ж"),
        ("kh", "х"),
        ("ts", "ц"),
        ("ya", "я"),
        ("yu", "ю"),
        ("yo", "ё"),
        ("ye", "е"),
    )
    for src, dst in replacements:
        text = text.replace(src, dst)
    return text.translate(_LAT_TO_CYR).replace("ё", "е")


def _name_tokens(value: str) -> list[str]:
    return [t for t in _fold_name(value).replace(".", " ").split() if t]


def _similarity(a: str, b: str) -> float:
    variants_a = {_normalize_name(a), _fold_name(a)}
    variants_b = {_normalize_name(b), _fold_name(b)}
    best = 0.0
    for na in variants_a:
        for nb in variants_b:
            if not na or not nb:
                continue
            if na == nb:
                return 1.0
            if na in nb or nb in na:
                best = max(best, 0.92)
            best = max(best, SequenceMatcher(None, na, nb).ratio())
    ta, tb = set(_name_tokens(a)), set(_name_tokens(b))
    if ta and tb:
        inter = len(ta & tb) / max(len(ta), len(tb))
        best = max(best, inter)
        if list(ta)[0:1] and list(tb)[0:1] and _name_tokens(a)[0] == _name_tokens(b)[0]:
            best = max(best, 0.8)
    return best


def parse_result_lines(text: str) -> list[ParsedResultRow]:
    """Разбирает OCR/вставленный текст в строки результатов."""
    rows: list[ParsedResultRow] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or len(line) < 2:
            continue
        # отбрасываем явные заголовки
        low = line.lower()
        if any(h in low for h in ("фио", "имя", "ник", "username", "попадан", "время", "результат")):
            # но если в строке есть цифры после заголовка — всё же пробуем
            if not re.search(r"\d", line):
                continue

        working = line
        time_text = ""
        tm = list(_TIME_RE.finditer(working))
        # время чаще в конце
        if tm:
            last = tm[-1]
            candidate = last.group("t").strip()
            # не считаем одиночное число временем, если это может быть попаданиями
            if re.fullmatch(r"\d{1,2}\s*[:.]\s*\d{1,2}", candidate) or re.search(
                r"(сек|мин)", candidate, re.I
            ):
                time_text = re.sub(r"\s+", "", candidate.replace(",", "."))
                if ":" not in time_text and "." in candidate and re.fullmatch(
                    r"\d{1,2}\.\d{1,2}", candidate.replace(" ", "")
                ):
                    time_text = candidate.replace(" ", "").replace(".", ":")
                working = (working[: last.start()] + " " + working[last.end() :]).strip()

        hits: Optional[float] = None
        score: Optional[float] = None
        nums = list(_HITS_RE.finditer(working))
        if nums:
            # берём первое числовое совпадение после имени
            m = nums[0]
            if m.group("a") is not None:
                hits = float(m.group("a").replace(",", "."))
                score = hits
            elif m.group("h") is not None:
                hits = float(m.group("h").replace(",", "."))
                score = hits
            working = (working[: m.start()] + " " + working[m.end() :]).strip()
            # второе число — очки, если есть
            rest_nums = re.findall(r"\d+(?:[.,]\d+)?", working)
            if rest_nums and score is not None:
                # если осталось число и hits уже есть — возможно очки отдельно
                maybe_score = float(rest_nums[0].replace(",", "."))
                if maybe_score != hits:
                    score = maybe_score
                working = re.sub(r"\d+(?:[.,]\d+)?", " ", working, count=1).strip()

        name = re.sub(r"\s+", " ", working).strip(" -–—|·•\t")
        name = re.sub(r"^[\d#.)]+\s*", "", name).strip()
        if not name or (hits is None and not time_text):
            continue
        # слишком короткое «имя» из мусора OCR
        if len(name) < 2:
            continue
        rows.append(
            ParsedResultRow(
                raw_name=name,
                hits=hits,
                score=score,
                time_text=time_text,
                raw_line=line,
            )
        )
    return rows


def match_rows_to_students(
    parsed: list[ParsedResultRow],
    students: list[Student],
    *,
    auto_threshold: float = 0.82,
    review_threshold: float = 0.55,
) -> list[MatchedResultRow]:
    """Сопоставляет распознанные ники с учениками группы."""
    used_ids: set[int] = set()
    result: list[MatchedResultRow] = []

    # сначала однозначные совпадения
    scored: list[tuple[ParsedResultRow, Student, float]] = []
    for row in parsed:
        best: Optional[Student] = None
        best_score = 0.0
        for st in students:
            candidates = [st.full_name, st.personal_number or ""]
            # отдельные части ФИО и заметки
            candidates.extend(_name_tokens(st.full_name))
            if st.notes:
                candidates.append(st.notes)
            score = max((_similarity(row.raw_name, c) for c in candidates if c), default=0.0)
            if score > best_score:
                best_score = score
                best = st
        if best is not None:
            scored.append((row, best, best_score))

    scored.sort(key=lambda x: x[2], reverse=True)
    assigned_rows: set[int] = set()
    for idx, (row, student, score) in enumerate(scored):
        if id(row) in assigned_rows:
            continue
        if score >= auto_threshold and student.id not in used_ids:
            used_ids.add(student.id)
            assigned_rows.add(id(row))
            result.append(
                MatchedResultRow(
                    parsed=row,
                    student_id=student.id,
                    student_name=student.full_name,
                    confidence=score,
                    status="matched",
                )
            )
        elif score >= review_threshold:
            assigned_rows.add(id(row))
            result.append(
                MatchedResultRow(
                    parsed=row,
                    student_id=student.id if student.id not in used_ids else None,
                    student_name=student.full_name if student.id not in used_ids else "",
                    confidence=score,
                    status="review",
                )
            )
        else:
            assigned_rows.add(id(row))
            result.append(
                MatchedResultRow(
                    parsed=row,
                    student_id=None,
                    student_name="",
                    confidence=score,
                    status="unknown",
                )
            )

    # строки без кандидатов
    for row in parsed:
        if id(row) in assigned_rows:
            continue
        result.append(
            MatchedResultRow(
                parsed=row,
                status="unknown",
                confidence=0.0,
            )
        )
    return result


def analyze_result_photo(
    path: str | Path,
    students: list[Student],
    *,
    raw_text: Optional[str] = None,
) -> PhotoParseResult:
    """Полный цикл: OCR (или готовый текст) → разбор → сопоставление."""
    out = PhotoParseResult()
    try:
        if raw_text is None:
            text, engine = extract_text_from_image(path)
            out.engine = engine
        else:
            text = raw_text
            out.engine = "manual_text"
        out.raw_text = text
        parsed = parse_result_lines(text)
        out.rows = match_rows_to_students(parsed, students)
    except Exception as exc:
        out.error = str(exc)
    return out
