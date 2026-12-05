# Market Watch API

![CI](https://github.com/IlyaNaumenko7/market-watch-api/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.14-blue)
![code style](https://img.shields.io/badge/code%20style-black-000000.svg)
![types](https://img.shields.io/badge/types-mypy-blue.svg)

Асинхронный REST-сервис списков наблюдения за биржевыми инструментами:
история котировок в PostgreSQL, расчёт технических индикаторов, конкуррентная
загрузка данных из внешнего API.

## Возможности

- CRUD списков наблюдения с пагинацией и частичным обновлением (PATCH)
- Привязка инструментов к спискам, нормализация символа на границе входа
- Загрузка котировок конкуррентно по всем тикерам списка, идемпотентная запись
- Расчёт SMA, EMA, RSI по сохранённой истории
- Liveness и readiness пробы, разделённые по назначению
- OpenAPI/Swagger из коробки

## Архитектура

```
app/
├── api/        HTTP: роутеры, зависимости, статус-коды
├── schemas/    Pydantic: контракты входа/выхода, валидация
├── services/   бизнес-логика и транзакции
├── clients/    источники котировок: Protocol + две реализации
├── db/         ORM-модели, движок, фабрика сессий
└── core/       конфигурация из переменных окружения
```

Роутеры отвечают только за HTTP, сервисы — за бизнес-логику, доступ к данным
изолирован в `db`. Зависимости внедряются через `Depends`, что позволяет
подменять их в тестах без monkeypatch.

### Ключевые решения

| Решение | Обоснование |
|---|---|
| Цены в `Numeric(18, 6)`, не `Float` | Двоичная плавающая точка накапливает ошибку округления на деньгах |
| `UNIQUE (ticker_id, trade_date)` | Запрещает дубли котировок на уровне БД; созданный им индекс покрывает поиск по левому префиксу `ticker_id`, отдельный индекс не нужен |
| `ON DELETE CASCADE` на внешних ключах | Целостность обеспечивает БД, а не код |
| Источник котировок за `Protocol` | Две реализации (детерминированный генератор и Yahoo Finance), выбор через конфигурацию, бизнес-логика не меняется |
| `INSERT ... ON CONFLICT DO UPDATE` | Повторное обновление не создаёт дублей; атомарно, без race condition |
| SMA — оконная функция SQL, EMA и RSI — в Python | SMA это агрегат по окну, для него есть инструмент в SQL. EMA и RSI рекуррентные, в SQL потребовали бы `RECURSIVE CTE` — неоправданно для сотен строк |
| `/health` не трогает БД | Сбой базы не должен убивать контейнер по liveness-пробе; готовность проверяет `/health/ready` |

## API

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/health` | Liveness: процесс жив |
| GET | `/health/ready` | Readiness: пингует БД, при недоступности 503 |
| POST | `/watchlists` | Создать список |
| GET | `/watchlists` | Страница списков (`offset`, `limit`) |
| GET | `/watchlists/{id}` | Список с вложенными тикерами |
| PATCH | `/watchlists/{id}` | Частичное обновление |
| DELETE | `/watchlists/{id}` | Удалить список |
| POST | `/watchlists/{id}/tickers` | Добавить тикер (upsert по символу) |
| DELETE | `/watchlists/{id}/tickers/{symbol}` | Убрать тикер из списка |
| POST | `/watchlists/{id}/refresh` | Загрузить котировки (`days`, по умолчанию 90) |
| GET | `/watchlists/{id}/indicators` | SMA/EMA/RSI (`symbol`, `period`) |

Корень `/` ведёт на `/docs`. Полная интерактивная схема — там же.

## Быстрый старт

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec api alembic upgrade head
```

Документация: http://localhost:8000/docs

Связка из двух контейнеров: `api` стартует только после того, как `db` пройдёт
healthcheck (`depends_on: condition: service_healthy`).

## Локальная разработка

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt

docker compose up -d db
python -m alembic upgrade head
```

Запуск сервера:

```bash
python -m uvicorn app.main:app --reload    # Linux / macOS
python run_dev.py                          # Windows
```

На Windows psycopg в async-режиме не работает в дефолтном `ProactorEventLoop`:
ему нужны `add_reader`/`add_writer`, которых там нет. `run_dev.py` задаёт
`SelectorEventLoop` через `loop_factory` в `asyncio.run`. В Linux-контейнере
проблемы нет — там селектор по умолчанию.

Все команды запускаются через `python -m`: этот режим добавляет корень проекта
в `sys.path`, а консольные скрипты (`pytest`, `alembic`) — нет. Одинаковая форма
локально и в CI исключает расхождение поведения.

## Тесты

```bash
docker compose up -d db
python -m alembic upgrade head
python -m pytest
```

**33 теста.** Unit-тесты идут через ASGI-транспорт без обращения к БД.
Интеграционные работают с реальной PostgreSQL, но каждый тест выполняется
внутри SAVEPOINT внешней транзакции (`join_transaction_mode="create_savepoint"`),
которая откатывается в конце. `session.commit()` в коде работает как обычно,
а данные не утекают между тестами.

Проверить изоляцию можно так — после прогона база остаётся пустой:

```bash
docker compose exec db psql -U market -d market_watch \
  -c "SELECT count(*) FROM watchlists;"
```

Движок в тестах создаётся на каждый тест с `NullPool`: pytest-asyncio выдаёт
новый event loop каждому тесту, а переиспользование соединения из прошлого
loop ломается.

## Производительность

Эффект составного индекса измерен на 146 160 строках через
`EXPLAIN (ANALYZE, BUFFERS)`:

| Метрика | Индексный доступ | Seq Scan |
|---|---|---|
| Execution Time | 2.337 ms | 47.469 ms |
| Buffers, shared hit | 54 | 1511 |

Методика, полные планы и ограничения замера — в
[docs/query-performance.md](docs/query-performance.md).

Наполнить БД тестовыми данными для повторного замера:

```bash
python -m scripts.seed_perf_data
```

## Проверки качества

```bash
python -m black --check .
python -m flake8 .
python -m mypy app tests
python -m pytest
```

CI (GitHub Actions) поднимает PostgreSQL, накатывает миграции и прогоняет все
четыре проверки на каждый push. Версии зависимостей запинены, Python 3.14
одинаков в CI, Dockerfile и локально.

## Ограничения

- **Источник по умолчанию — генератор.** `QUOTE_PROVIDER=fake` даёт
  детерминированные данные, поэтому демо и CI работают без сети. Публичный
  эндпоинт Yahoo Finance может ответить 429 или потребовать crumb — живой режим
  не гарантирован.
- **Аутентификации нет.** Сервис демонстрационный, все списки общие.
- **Миграции не накатываются автоматически** при `docker compose up` — шаг
  выполняется явно.
- **`Decimal` сериализуется в JSON строкой** (`"close": "123.456000"`). Это
  осознанно: цены не проходят через двоичную плавающую точку.
- **Windows event loop policy в тестах устарела.** `asyncio.set_event_loop_policy`
  помечена deprecated в Python 3.14 и будет удалена в 3.16. Замена —
  хук `pytest_asyncio_loop_factories`; миграция запланирована.

## Roadmap

- [x] Каркас: FastAPI, конфигурация, liveness-проба, Docker Compose, CI
- [x] Модели SQLAlchemy + миграции Alembic, readiness-проба
- [x] CRUD списков наблюдения и тикеров, пагинация
- [x] Загрузка котировок через httpx, расчёт индикаторов
- [x] Интеграционные тесты с реальной PostgreSQL
- [x] Замер эффекта индекса через EXPLAIN ANALYZE

Возможные развития: JWT-аутентификация, Redis-кеш индикаторов, отдельный
`migrate`-сервис в compose с `service_completed_successfully`, переход
на хук `pytest_asyncio_loop_factories`.
