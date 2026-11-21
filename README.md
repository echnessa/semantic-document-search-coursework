# Поиск документов

Локальная система поиска по русскоязычным документам. Семантический поиск (Sentence Transformers + pgvector) и полнотекстовый поиск PostgreSQL.

## Запуск

1. Создайте `.env` из `.env.example` и задайте `POSTGRES_PASSWORD`.
2. Запустите `docker compose up --build -d`.
3. Откройте http://localhost:8080.

В интерфейсе создайте корпус, загрузите TXT UTF-8, затем откройте «Индексация». Корпуса можно удалять вместе с документами; удаление запрашивает подтверждение. При обновлении приложения данные PostgreSQL сохраняются.

## Реальные документы

`data/datasets/manifest.json` — 20 кандидатов из открытых материалов архивных учреждений. Часть источников уже использована успешно, остальные требуют проверки скачивания и извлечения текста. При проблеме с источником запись останется со статусом `error` в отчёте.

Пакетная загрузка из PowerShell в запущенное приложение:

```powershell
docker run --rm `
  --add-host=host.docker.internal:host-gateway `
  -v "${PWD}:/work" -w /work python:3.11-slim `
  sh -c "pip install -q -r scripts/requirements-import.txt && python scripts/import_corpus.py --upload --batch-size 3 --api http://host.docker.internal:8080/api"
```

Для проверки трёх файлов добавьте `--limit 3` перед `--upload`. Оригиналы, подготовленные TXT и `report.json` сохраняются в `data/import_cache/` (исключены из Git). Повторный импорт пропускает дубликаты. Для PDF требуется текстовый слой, OCR нет.

**Хранение:** сейчас исходные тексты и векторы находятся в PostgreSQL. Отдельное хранилище оригиналов в Docker volume пока не реализовано; локальный кеш импортёра — не часть backend.

## Проверки

GitHub Actions запускает тесты из корневой `tests/` на PostgreSQL/pgvector и сборку React. Реальную ML-модель CI не скачивает. Для оценки Precision@K, Recall@K и MRR нужны вручную размеченные запросы к реальному корпусу; прежний искусственный набор удалён.

Подробности реализации: [архитектура](docs/architecture.md) и [тестирование](docs/testing.md).
