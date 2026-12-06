# Сборка Windows onedir (.exe для преподавателя).
# Запускать в PowerShell из корня репозитория или из scripts/.
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

if (-not (Test-Path ".venv")) {
  python -m venv .venv
}
& .\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -r requirements-build.txt

# Языки OCR
New-Item -ItemType Directory -Force -Path "vendor\tesseract\tessdata" | Out-Null
$base = "https://github.com/tesseract-ocr/tessdata_fast/raw/main"
foreach ($lang in @("eng", "rus")) {
  $dest = "vendor\tesseract\tessdata\$lang.traineddata"
  if (-not (Test-Path $dest)) {
    Write-Host "download $lang.traineddata"
    Invoke-WebRequest -Uri "$base/$lang.traineddata" -OutFile $dest
  }
}

$winBin = "vendor\tesseract\win64\tesseract.exe"
if (-not (Test-Path $winBin)) {
  Write-Host @"
[!] Положите portable Tesseract в vendor\tesseract\win64\
    Нужны: tesseract.exe и DLL из дистрибутива UB Mannheim / аналогичного.
    Затем снова запустите этот скрипт.
"@
  exit 1
}

pyinstaller --noconfirm packaging\shooting_assistant.spec

Write-Host ""
Write-Host "Готово: dist\ShootingAssistant\"
Write-Host "Отдайте преподавателю всю папку dist\ShootingAssistant"
