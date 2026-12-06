#!/usr/bin/env bash
# Готовит vendor/tesseract для встраивания OCR в сборку приложения.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendor/tesseract"
TESSDATA="$VENDOR/tessdata"
BASE_URL="${TESSDATA_URL:-https://github.com/tesseract-ocr/tessdata_fast/raw/main}"

mkdir -p "$TESSDATA"

download_lang() {
  local lang="$1"
  local dest="$TESSDATA/${lang}.traineddata"
  if [[ -f "$dest" && -s "$dest" ]]; then
    echo "[ok] $lang уже есть: $dest"
    return
  fi
  echo "[download] $lang.traineddata"
  curl -fsSL -o "$dest" "$BASE_URL/${lang}.traineddata"
}

echo "==> Языковые модели OCR"
download_lang eng
download_lang rus

SYSTEM="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) ARCH_DIR="x86_64" ;;
  aarch64|arm64) ARCH_DIR="arm64" ;;
  *) ARCH_DIR="$ARCH" ;;
esac

if [[ "$SYSTEM" == "linux" ]]; then
  DEST_DIR="$VENDOR/linux/$ARCH_DIR"
  mkdir -p "$DEST_DIR/lib"
  if command -v tesseract >/dev/null 2>&1; then
    SRC="$(command -v tesseract)"
    echo "==> Копирую системный tesseract: $SRC"
    cp -f "$SRC" "$DEST_DIR/tesseract.bin"
    chmod +x "$DEST_DIR/tesseract.bin"

    # Зависимости .so рядом с бинарником (для portable-сборки)
    if command -v ldd >/dev/null 2>&1; then
      echo "==> Копирую разделяемые библиотеки"
      ldd "$SRC" | awk '/=>/ {print $3} /^\// {print $1}' | while read -r lib; do
        [[ -z "$lib" || ! -f "$lib" ]] && continue
        # системный glibc/loader не копируем
        base="$(basename "$lib")"
        case "$base" in
          ld-linux*|libc.so*|libm.so*|libdl.so*|libpthread.so*|librt.so*) continue ;;
        esac
        cp -n "$lib" "$DEST_DIR/lib/" 2>/dev/null || cp -f "$lib" "$DEST_DIR/lib/"
      done
    fi

    cat > "$DEST_DIR/tesseract" <<'EOF'
#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
export LD_LIBRARY_PATH="$DIR/lib:${LD_LIBRARY_PATH:-}"
# TESSDATA_PREFIX выставляет само приложение; запасной путь:
if [[ -z "${TESSDATA_PREFIX:-}" ]]; then
  export TESSDATA_PREFIX="$(cd "$DIR/../.." && pwd)"
fi
exec "$DIR/tesseract.bin" "$@"
EOF
    chmod +x "$DEST_DIR/tesseract"
    echo "[ok] встроенный Linux-бинарник: $DEST_DIR/tesseract"
    "$DEST_DIR/tesseract" --list-langs || true
  else
    echo "[warn] tesseract не найден в PATH."
    echo "       Установите для сборки: sudo apt install tesseract-ocr tesseract-ocr-rus"
    echo "       Затем снова запустите этот скрипт."
  fi
elif [[ "$SYSTEM" == "darwin" ]]; then
  DEST_DIR="$VENDOR/macos"
  mkdir -p "$DEST_DIR"
  if command -v tesseract >/dev/null 2>&1; then
    cp -f "$(command -v tesseract)" "$DEST_DIR/tesseract"
    chmod +x "$DEST_DIR/tesseract"
    echo "[ok] macos binary: $DEST_DIR/tesseract"
  else
    echo "[warn] brew install tesseract tesseract-lang"
  fi
else
  echo "==> Windows: положите portable tesseract.exe (+ dll) в:"
  echo "    $VENDOR/win64/"
  echo "    Языки уже будут в $TESSDATA"
fi

echo
echo "Готово. Дальше сборка:"
echo "  Linux:   ./scripts/build_linux.sh"
echo "  macOS:   ./scripts/build_macos.sh"
echo "  Windows: scripts/build_windows.ps1"
echo "OCR в runtime возьмётся из vendor/ автоматически."
