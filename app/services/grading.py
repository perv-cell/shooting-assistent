from __future__ import annotations

import re
from typing import Optional

from app.db import GradingCriterion


GRADE_LABELS = (
    "отлично",
    "хорошо",
    "удовлетворительно",
    "неудовлетворительно",
)


def grade_from_hits(
    hits: Optional[float], criterion: Optional[GradingCriterion]
) -> str:
    """Оценка по попаданиям и критерию преподавателя."""
    if hits is None or criterion is None:
        return ""
    value = float(hits)
    if value >= float(criterion.excellent_min):
        return "отлично"
    if value >= float(criterion.good_min):
        return "хорошо"
    if value >= float(criterion.satisfactory_min):
        return "удовлетворительно"
    return "неудовлетворительно"


def grade_to_rank(grade: str) -> Optional[float]:
    """Числовой ранг оценки для графиков (5..2)."""
    mapping = {
        "отлично": 5.0,
        "хор": 4.0,
        "хорошо": 4.0,
        "удовл": 3.0,
        "удовлетворительно": 3.0,
        "неудовл": 2.0,
        "неудовлетворительно": 2.0,
    }
    text = (grade or "").strip().lower()
    if not text:
        return None
    if text in mapping:
        return mapping[text]
    try:
        return float(text.replace(",", "."))
    except ValueError:
        pass
    for key, value in mapping.items():
        if key in text:
            return value
    return None


def parse_time_seconds(value: str) -> Optional[float]:
    """Разбирает время занятия в секунды: 1:23, 83, 1 мин 23 сек, 1.5."""
    text = (value or "").strip().lower().replace(",", ".")
    if not text:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    m = re.fullmatch(r"(\d+)\s*[:\.]\s*(\d{1,2})", text)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    minutes = 0.0
    seconds = 0.0
    mm = re.search(r"(\d+(?:\.\d+)?)\s*мин", text)
    ss = re.search(r"(\d+(?:\.\d+)?)\s*сек", text)
    if mm:
        minutes = float(mm.group(1))
    if ss:
        seconds = float(ss.group(1))
    if mm or ss:
        return minutes * 60 + seconds
    return None
