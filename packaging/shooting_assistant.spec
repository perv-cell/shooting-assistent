# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: onedir-сборка с встроенным vendor/tesseract (+ .app на macOS)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

# SPECPATH у PyInstaller — каталог, где лежит .spec (packaging/), не сам файл
_spec_dir = Path(SPECPATH).resolve()
if _spec_dir.is_file():
    _spec_dir = _spec_dir.parent
ROOT = _spec_dir.parent
APP_NAME = "ShootingAssistant"

datas = []
binaries = []
hiddenimports = [
    "pytesseract",
    "PIL",
    "PIL.Image",
    "PIL.ImageOps",
    "PIL.ImageFilter",
]

# Qt / matplotlib / pandas extras
for pkg in ("PySide6", "matplotlib", "pandas"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

vendor = ROOT / "vendor"
if vendor.exists():
    datas.append((str(vendor), "vendor"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)

# На Darwin дополнительно собираем .app для удобной установки
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=None,
        bundle_identifier="ru.ognevyaya.shootingassistant",
        info_plist={
            "CFBundleDisplayName": "Помощник огневой кафедры",
            "CFBundleName": APP_NAME,
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
        },
    )
