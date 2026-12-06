from __future__ import annotations

import os
import platform
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config import vendor_dir


def _candidate_binaries() -> list[Path]:
    root = vendor_dir() / "tesseract"
    system = platform.system().lower()
    machine = platform.machine().lower()
    names: list[str] = []
    if system.startswith("win"):
        names = ["tesseract.exe", "tesseract"]
        search_dirs = [
            root / "win64",
            root / "windows",
            root / "bin",
            root,
        ]
    elif system == "darwin":
        names = ["tesseract"]
        search_dirs = [root / "macos", root / "bin", root]
    else:
        names = ["tesseract"]
        arch = "arm64" if machine in {"aarch64", "arm64"} else "x86_64"
        search_dirs = [
            root / "linux" / arch,
            root / "linux",
            root / "bin",
            root,
        ]

    out: list[Path] = []
    for folder in search_dirs:
        for name in names:
            out.append(folder / name)
    return out


def bundled_tesseract_cmd() -> Optional[Path]:
    for path in _candidate_binaries():
        if path.is_file() and os.access(path, os.X_OK):
            return path
        # Windows: executable bit may be missing on copied files
        if path.is_file() and path.suffix.lower() == ".exe":
            return path
    return None


def bundled_tessdata_dir() -> Optional[Path]:
    candidates = [
        vendor_dir() / "tesseract" / "tessdata",
        vendor_dir() / "tessdata",
    ]
    for path in candidates:
        if path.is_dir() and any(path.glob("*.traineddata")):
            return path
    return None


@lru_cache(maxsize=1)
def resolve_tesseract() -> tuple[Optional[str], Optional[str], str]:
    """
    Возвращает (cmd, tessdata_prefix, source).
    source: bundled | system | missing
    """
    bundled = bundled_tesseract_cmd()
    tessdata = bundled_tessdata_dir()
    if bundled:
        return str(bundled), str(tessdata) if tessdata else None, "bundled"

    system_cmd = shutil.which("tesseract")
    if system_cmd:
        # даже при системном бинарнике предпочитаем наш tessdata, если есть
        return system_cmd, str(tessdata) if tessdata else None, "system"

    return None, str(tessdata) if tessdata else None, "missing"


def configure_pytesseract() -> tuple[bool, str]:
    """Настраивает pytesseract на встроенный или системный tesseract."""
    try:
        import pytesseract
    except ImportError:
        return False, (
            "В сборке нет pytesseract. Пересоберите приложение "
            "с зависимостями из requirements.txt."
        )

    cmd, tessdata, source = resolve_tesseract()
    if not cmd:
        return False, (
            "Tesseract не найден во встроенном пакете приложения.\n"
            "Для разработчика: выполните scripts/prepare_ocr_vendor.sh\n"
            "и пересоберите exe/пакет."
        )

    pytesseract.pytesseract.tesseract_cmd = cmd
    if tessdata:
        tessdata_path = Path(tessdata)
        # tesseract ищет $TESSDATA_PREFIX/tessdata/*.traineddata
        prefix = (
            tessdata_path.parent
            if tessdata_path.name == "tessdata"
            else tessdata_path
        )
        os.environ["TESSDATA_PREFIX"] = str(prefix)

    return True, f"{source}:{cmd}"
