#!/usr/bin/env bash
# Сборка macOS (Darwin): onedir + .app для преподавателя.
# Запускать только на Mac (PyInstaller не кросс-компилирует).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

SYSTEM="$(uname -s | tr '[:upper:]' '[:lower:]')"
if [[ "$SYSTEM" != "darwin" ]]; then
  echo "[error] build_macos.sh нужно запускать на macOS, сейчас: $(uname -s)"
  exit 1
fi

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -U pip
pip install -r requirements-build.txt

./scripts/prepare_ocr_vendor.sh

if [[ ! -x vendor/tesseract/macos/tesseract ]]; then
  echo "[warn] Встроенный tesseract не найден."
  echo "       Установите: brew install tesseract tesseract-lang"
  echo "       Затем снова: ./scripts/prepare_ocr_vendor.sh"
  echo "       OCR сможет работать только если tesseract есть в PATH у преподавателя."
fi

pyinstaller --noconfirm packaging/shooting_assistant.spec

echo
echo "Готово:"
echo "  папка:  dist/ShootingAssistant/"
if [[ -d dist/ShootingAssistant.app ]]; then
  echo "  бандл:  dist/ShootingAssistant.app"
  echo
  echo "Отдайте преподавателю .app (или упакуйте в .dmg)."
  echo "Запуск: open dist/ShootingAssistant.app"
else
  echo
  echo "Запуск: dist/ShootingAssistant/ShootingAssistant"
  echo "Эту папку можно архивировать (.zip / .tar.gz) и отдавать преподавателю."
fi
