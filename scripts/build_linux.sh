#!/usr/bin/env bash
# Сборка Linux onedir (готовая папка для преподавателя).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -U pip
pip install -r requirements-build.txt

./scripts/prepare_ocr_vendor.sh

if [[ ! -x vendor/tesseract/linux/*/tesseract ]]; then
  echo "[warn] Встроенный tesseract не найден. OCR сможет работать только если"
  echo "       на ПК преподавателя установлен tesseract-ocr."
fi

pyinstaller --noconfirm packaging/shooting_assistant.spec

echo
echo "Готово: dist/ShootingAssistant/"
echo "Запуск: dist/ShootingAssistant/ShootingAssistant"
echo "Эту папку можно архивировать и отдавать преподавателю."
