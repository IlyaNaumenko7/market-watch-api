# Market Watch API

![CI](https://github.com/IlyaNaumenko7/market-watch-api/actions/workflows/ci.yml/badge.svg)

REST-сервис списков наблюдения за биржевыми инструментами: история котировок
в PostgreSQL и расчёт технических индикаторов.

## Стек

FastAPI, Pydantic Settings, PostgreSQL, Docker Compose, pytest, mypy, black, flake8.

## Запуск

```bash
cp .env.example .env
docker compose up --build
```

API: http://localhost:8000 — документация: http://localhost:8000/docs

## Локальная разработка

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload
```

## Проверки качества

```bash
black --check .
flake8 .
mypy app tests
pytest
```

## Roadmap

- [x] Каркас: FastAPI, конфигурация, liveness-проба, Docker Compose, CI
- [ ] Модели SQLAlchemy + миграции Alembic, readiness-проба
- [ ] CRUD списков наблюдения и тикеров, пагинация
- [ ] Загрузка котировок через httpx, расчёт индикаторов
- [ ] Интеграционные тесты с реальной PostgreSQL
- [ ] Составной индекс + замер EXPLAIN ANALYZE