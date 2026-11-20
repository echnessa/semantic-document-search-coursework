# Справочник REST API

Префикс: `/api`. Все ответы в JSON, кроме `DELETE` (204). При ошибках FastAPI возвращает `{ "detail": "..." }`.

## Документы и корпуса

`GET /api/corpora` — получить корпуса; `POST /api/corpora` с `{"name":"Отдел кадров"}` — создать корпус.

`POST /api/documents/upload?corpus_id=1` — `multipart/form-data`, поле `files` допускает несколько TXT. Ответ HTTP 201:

```json
{"created":[{"id":12,"name":"договор.txt","corpus_id":1,"size_bytes":600,"status":"pending","chunk_count":0,"created_at":"2026-11-20T10:00:00Z"}],"duplicates":[]}
```

`GET /api/documents?corpus_id=1`, `GET /api/documents/{id}`, `PUT /api/documents/{id}` (форма с одним полем `file`), `DELETE /api/documents/{id}`. Замена очищает старые фрагменты и переводит документ в `pending`. Подробный ответ включает исходное поле `content`. Неподходящее расширение — 415, слишком большой файл — 413, некорректная кодировка или пустой документ — 422, повторное содержимое — `duplicates` в ответе.

## Индексирование

`POST /api/index/build` — индексировать новые, изменённые и устаревшие относительно текущей модели документы.

`POST /api/index/rebuild` — перепостроить все текущие документы.

Оба метода возвращают 202 и объект задания (`id`, `status`, `job_type`, `created_at`, `started_at`, `completed_at`, `error_message`, `stats`). Если уже идёт индексация — 409.

`stats.stage` показывает этап (`queued`, `loading_model`, `preparing`, `embedding`, `saving`, `completed`, `failed`), `stats.total_documents` — число документов к обработке. Шаг загрузки модели и векторизации имеет ограничение по времени; после повторного падения worker задача становится `failed`.

`GET /api/index/jobs/{id}` — состояние одного задания; `GET /api/index/status` — число документов, проиндексированных документов и чанков, модель, параметры чанкинга, последнее задание.

## Поиск

`POST /api/search/semantic`, `POST /api/search/keyword`, `POST /api/search/compare`:

```json
{"query":"оборудование для нового сотрудника","top_k":5,"corpus_id":1}
```

`top_k` принимает только `3`, `5`, `10`, запрос не может быть пустым. `corpus_id` необязателен: без него будут доступны все корпуса.

Обычный ответ:

```json
{"method":"semantic","query":"оборудование для нового сотрудника","results":[{"document_id":19,"title":"рабочее место.txt","score":0.731,"fragment":"...","rank":1}],"elapsed_ms":25.2}
```

Это иллюстративный пример **формата JSON**, не измеренные показатели. Метод `compare` возвращает поля `semantic` и `keyword` с такими же объектами выдачи. При ошибках загрузки модели — HTTP 503.

`GET /api/health` — проверка доступности API и БД.

Автоматическое описание OpenAPI строится FastAPI. Swagger доступен через прокси по `/api/docs`, JSON OpenAPI — `/api/openapi.json`.
