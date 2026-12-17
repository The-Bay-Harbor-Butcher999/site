# АИС «Учёт занятий автошколы» (ООО «Драйв»)

Учебный прототип прикладной программной системы для автоматизации учёта занятий автошколы.

## Стек

- Python 3.11+
- Django 6.1
- SQLite 3 (встроенная, по умолчанию)
- Bootstrap-подобный собственный CSS

Без Docker, без Redis, без Node.js, без обязательного PostgreSQL.

## Быстрый старт (Windows)

1. Дважды щёлкнуть `start.bat`.
2. Скрипт сам:
   - создаст `venv`, если её нет;
   - установит зависимости из `requirements.txt`;
   - создаст `.env` из `.env.example` и сгенерирует `SECRET_KEY`;
   - применит миграции (`python manage.py migrate`);
   - загрузит демо-данные (`python manage.py init_demo`) и выведет логины/пароли в консоль;
   - запустит сервер и откроет `http://127.0.0.1:8000`.
3. Скопировать логины/пароли из консоли в блокнот (в базе они хранятся только в виде хешей).

## Ручной запуск

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py init_demo
python manage.py runserver