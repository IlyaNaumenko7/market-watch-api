# Замер эффекта составного индекса

## Постановка

Таблица `price_snapshots` наполнена синтетическими данными: 40 инструментов
по 3654 дня (2015-01-01 — 2025-01-01), всего **146 160 строк**.
Скрипт наполнения: `scripts/seed_perf_data.py`.

Запрос — история одного инструмента, тот же паттерн, что использует эндпоинт
индикаторов:

```sql
SELECT trade_date, close
FROM price_snapshots
WHERE ticker_id = (SELECT id FROM tickers WHERE symbol = 'SEED1')
ORDER BY trade_date;
```

Индекс `uq_snapshot_ticker_date` создан UNIQUE-констрейнтом
`(ticker_id, trade_date)` и покрывает поиск по левому префиксу `ticker_id`.
Отдельный индекс по `ticker_id` не нужен — он дублировал бы левый префикс.

## Методика

Сравниваются два плана одного запроса: с разрешённым индексным доступом
и с принудительно выключенным (`enable_indexscan = off`,
`enable_bitmapscan = off` внутри транзакции с `ROLLBACK`, чтобы настройка
не утекла за пределы сессии).

Перед замерами выполнен `ANALYZE price_snapshots` для актуальной статистики.

## Результат

| Метрика | Индексный доступ | Seq Scan | Отношение |
|---|---|---|---|
| Execution Time | 2.337 ms | 47.469 ms | 20.3× |
| Buffers, shared hit | 54 | 1511 | 28× |
| Heap Blocks | exact=38 | 1508 | — |
| Rows Removed by Filter | 0 | 142 506 | — |
| Planning Time | 2.136 ms | 1.810 ms | — |

Индекс обрабатывает 432 КиБ страниц вместо ~11.8 МиБ: отсекается 97.5% таблицы.

## Ограничения замера

- Все обращения — `shared hit`, ни одного `read`. Данные целиком находились
  в `shared_buffers`, дискового ввода-вывода не было. Замер показывает экономию
  на доступе к страницам и CPU, а не выигрыш на диске; на холодном кеше разрыв
  был бы больше.
- Один прогон, без усреднения по серии. Предыдущий прогон того же запроса дал
  2.3 против 11.9 мс, то есть разброс по времени значительный. Устойчива
  метрика `Buffers` — она определяется планом, а не таймингом. Порядок
  величины показателен, абсолютные значения зависят от машины и нагрузки.

## Почему в плане остался Sort

Bitmap Heap Scan возвращает строки в физическом порядке страниц, а не в порядке
индекса, поэтому `ORDER BY trade_date` выполняется отдельным узлом `Sort`
(quicksort, 211 kB в памяти).

Обычный Index Scan отдавал бы строки уже упорядоченными и устранил бы Sort.
Планировщик выбрал bitmap из-за дефолтного `random_page_cost = 4`; на SSD эта
оценка завышена, и снижение до ~1.1 обычно переключает план на Index Scan.

## Планирование против выполнения

Для индексного варианта `Planning Time` (2.136 ms) почти равен
`Execution Time` (2.337 ms), а планировщик обращается к 149 буферам — больше,
чем само выполнение (54). На быстрых запросах накладные расходы планировщика
составляют заметную долю латентности, что мотивирует prepared statements
и кеширование планов.

## Планы выполнения

### С индексным доступом

```
 Sort  (cost=1849.68..1858.82 rows=3654 width=13) (actual time=1.754..1.949 rows=3654 loops=1)
   Sort Key: price_snapshots.trade_date
   Sort Method: quicksort  Memory: 211kB
   Buffers: shared hit=54
   InitPlan 1
     ->  Index Scan using tickers_symbol_key on tickers  (cost=0.14..8.16 rows=1 width=4) (actual time=0.030..0.032 rows=1 loops=1)
           Index Cond: ((symbol)::text = 'SEED1'::text)
           Buffers: shared hit=2
   ->  Bitmap Heap Scan on price_snapshots  (cost=72.61..1625.29 rows=3654 width=13) (actual time=0.295..0.960 rows=3654 loops=1)
         Recheck Cond: (ticker_id = (InitPlan 1).col1)
         Heap Blocks: exact=38
         Buffers: shared hit=51
         ->  Bitmap Index Scan on uq_snapshot_ticker_date  (cost=0.00..71.70 rows=3654 width=0) (actual time=0.271..0.271 rows=3654 loops=1)
               Index Cond: (ticker_id = (InitPlan 1).col1)
               Buffers: shared hit=13
 Planning:
   Buffers: shared hit=149
 Planning Time: 2.136 ms
 Execution Time: 2.337 ms
```

### С выключенным индексным доступом

```
 Sort  (cost=3562.11..3571.24 rows=3654 width=13) (actual time=46.830..47.032 rows=3654 loops=1)
   Sort Key: price_snapshots.trade_date
   Sort Method: quicksort  Memory: 211kB
   Buffers: shared hit=1511
   InitPlan 1
     ->  Seq Scan on tickers  (cost=0.00..11.88 rows=1 width=4) (actual time=0.008..0.012 rows=1 loops=1)
           Filter: ((symbol)::text = 'SEED1'::text)
           Rows Removed by Filter: 39
           Buffers: shared hit=1
   ->  Seq Scan on price_snapshots  (cost=0.00..3334.00 rows=3654 width=13) (actual time=0.035..46.003 rows=3654 loops=1)
         Filter: (ticker_id = (InitPlan 1).col1)
         Rows Removed by Filter: 142506
         Buffers: shared hit=1508
 Planning:
   Buffers: shared hit=149
 Planning Time: 1.810 ms
 Execution Time: 47.469 ms
```
