# Встроенный Tesseract для OCR

Преподавателю **ничего ставить не нужно**, если сборка сделана правильно:
OCR берётся из этой папки внутри приложения.

## Структура

```
vendor/tesseract/
  tessdata/
    eng.traineddata
    rus.traineddata
  linux/x86_64/tesseract      # Linux-сборка
  macos/tesseract             # macOS-сборка
  win64/tesseract.exe         # Windows-сборка
```

## Подготовка перед сборкой

```bash
# из корня shooting_assistant
./scripts/prepare_ocr_vendor.sh
```

Скрипт:
1. скачает языковые модели `rus` + `eng`;
2. на Linux попробует скопировать системный `tesseract` (если установлен) во `vendor/`;
3. для Windows подскажет, куда положить portable `tesseract.exe`.

## Windows (exe)

1. Скачайте portable Tesseract (например UB Mannheim).
2. Положите `tesseract.exe` и нужные DLL в `vendor/tesseract/win64/`.
3. Убедитесь, что `vendor/tesseract/tessdata/rus.traineddata` есть.
4. Соберите: `./scripts/build_windows.ps1` или PyInstaller-spec.

## Linux (пакет / onedir)

Вариант A — встроить бинарник:
```bash
sudo apt install tesseract-ocr tesseract-ocr-rus
./scripts/prepare_ocr_vendor.sh
./scripts/build_linux.sh
```

Вариант B — зависимость пакета `.deb`:
```
Depends: tesseract-ocr, tesseract-ocr-rus
```
Тогда в runtime приложение возьмёт системный tesseract, а `tessdata` может остаться встроенным.

## macOS

```bash
brew install tesseract tesseract-lang
./scripts/prepare_ocr_vendor.sh
./scripts/build_macos.sh
```

Готовый бандл: `dist/ShootingAssistant.app`.
