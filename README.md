# Огневая кафедра — три отдельных части

```
shooting_assistant/   ← это десктоп-клиент (то, что у преподавателя)
server/               ← sync-сервис на вашем сервере
telegram_bot/         ← отдельный Telegram-бот (можно расширять)
```

## Связь

```
Клиент  --HTTP-->  server (статистика, ключи, sync)
                      ↑
Telegram-бот --Admin API--┘
                      │
                 outbox событий
                      ↓
                 вам в Telegram (да/нет)
```

## Запуск (прод-схема)

1. **Сервис** на VPS:
   ```bash
   cd server && source .venv/bin/activate && python run.py
   ```
2. **Бот** (тот же сервер или другой хост с доступом к API):
   ```bash
   cd telegram_bot && source .venv/bin/activate && python run.py
   ```
3. **Клиент** у преподавателя:
   ```bash
   source .venv/bin/activate && python main.py
   ```
   На входе: «Работать офлайн» или «Личный кабинет» (ключ). Адрес сервера — в «Параметры подключения».

4. **Веб-версия** (многостраничный UI из `~/shooting-assistent-site`):
   ```bash
   source .venv/bin/activate
   pip install -r requirements.txt
   python -m app.web --open
   ```
   Или в десктопе кнопка **«Веб-версия»** → `http://127.0.0.1:8765`.
   Данные те же (`~/.shooting_assistant/local.db`), онлайн/sync — те же ручки.

## OCR и сборка для преподавателя (exe / папка Linux)

Преподу **не нужно** вручную ставить `pip`/`apt` для OCR, если вы собрали пакет правильно.

Что входит в окружение приложения:
- Python-зависимости (`Pillow`, `pytesseract`, …) — из `requirements.txt`, попадают в `.venv` и в PyInstaller-сборку;
- движок Tesseract + языки `rus`/`eng` — из `vendor/tesseract/`, тоже кладутся внутрь сборки.

### Разработка (один раз на машине сборки)

```bash
cd shooting_assistant
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-build.txt
./scripts/prepare_ocr_vendor.sh    # скачает tessdata; на Linux скопирует tesseract
```

На машине сборки Linux для копирования бинарника нужен системный tesseract:
```bash
sudo apt install tesseract-ocr tesseract-ocr-rus
./scripts/prepare_ocr_vendor.sh
```

### Сборка

Сборку каждой ОС нужно делать **на этой же ОС** (PyInstaller не кросс-компилирует).

```bash
# Linux → папка dist/ShootingAssistant/
./scripts/build_linux.sh

# macOS → dist/ShootingAssistant/ и dist/ShootingAssistant.app
# (нужен Mac; для OCR: brew install tesseract tesseract-lang)
./scripts/build_macos.sh

# Windows → dist\ShootingAssistant\
.\scripts\build_windows.ps1
```

Преподавателю отдаёте **всю папку** `dist/ShootingAssistant/` (или архив).  
На macOS удобнее отдать `ShootingAssistant.app` (или `.dmg`).  
Запуск: `ShootingAssistant` / `ShootingAssistant.exe` / `open ShootingAssistant.app`.  
OCR ищет сначала встроенный `vendor/tesseract`, потом системный.

Подробности: `vendor/tesseract/README.md`.

`ADMIN_API_TOKEN` в `server/.env` и `telegram_bot/.env` должен совпадать.

## Кто подтверждает

В `server/.env` просто username (как в Telegram) и/или числовой id:

```env
APPROVERS=@ivanov,@petrov,123456789
REQUIRED_APPROVALS=1
```

Дальше человек из списка пишет боту `/start` — и всё, бот работает для него.  
Чужим бот ответит, что доступа нет.

Числовой id не обязателен: достаточно `@username`.  
(У аккаунта в Telegram должен быть публичный username.)

## Поток

1. При запуске: «Войти в кабинет» или «Работать офлайн».
2. Офлайн — локальные данные этого компьютера, без сервера.
3. В кабинет входят сразу логином и секретным ключом из Telegram. Та же пара работает на нескольких компьютерах преподавателя.
4. Адрес сервера открывается кнопкой «Изменить адрес сервера».
5. «Синхронизация» уходит администратору на подтверждение. Пока её не приняли, боевые данные на сервере не меняются. Откат — в кабинете бота.
