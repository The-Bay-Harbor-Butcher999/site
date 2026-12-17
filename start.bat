@echo off
chcp 65001 > nul
echo ===================================================
echo   Запуск АИС "Учёт занятий автошколы" (ООО Драйв)
echo ===================================================

if not exist venv (
    echo [1/5] Создание виртуального окружения...
    py -m venv venv || python -m venv venv
)

echo [2/5] Активация окружения и установка библиотек...
call venv\Scripts\activate

if exist packages (
    pip install --no-index --find-links=packages -r requirements.txt || pip install -r requirements.txt
) else (
    pip install -r requirements.txt
)

if not exist .env (
    echo [3/5] Создание .env из .env.example...
    copy .env.example .env > nul
    python -c "import secrets, pathlib; p=pathlib.Path('.env'); t=p.read_text(encoding='utf-8'); t=t.replace('change-me-in-production', secrets.token_urlsafe(50)); p.write_text(t, encoding='utf-8')"
)

echo [4/5] Применение миграций и загрузка демо-данных...
python manage.py migrate
python manage.py init_demo

echo [5/5] Запуск веб-сервера! Откройте в браузере: http://127.0.0.1:8000
start http://127.0.0.1:8000
python manage.py runserver
pause