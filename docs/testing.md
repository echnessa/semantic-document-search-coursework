# Проверка

GitHub Actions: PostgreSQL + pgvector, Alembic, Python-тесты и сборка фронтенда. Все тесты лежат в корневом `tests/`.

Локально, при доступной тестовой PostgreSQL:

```bash
python -m pip install -r tests/requirements.txt
PYTHONPATH=backend RUN_INTEGRATION=1 python -m pytest -q --import-mode=importlib tests
node --test tests/frontend/*.test.mjs
```

Тестовые эмбеддинги заменяют модель только в CI. Реальную загрузку ML-модели, полную индексацию и качество выдачи нужно проверять отдельно на запущенном приложении.

Реальные документы: `data/datasets/manifest.json`; ошибки загрузки и текстового извлечения — `data/import_cache/report.json`. Тестовые запросы для Precision@K, Recall@K и MRR должны быть размечены вручную под фактически загруженные документы. Запуск: `python scripts/evaluate.py --corpus "Имя корпуса" --qrels путь/к/разметке.json`.
