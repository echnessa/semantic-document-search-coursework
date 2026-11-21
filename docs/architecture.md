# Архитектура системы

Исходные требования определяются `Шляк_ИСЭбд-41_ТЗ.docx` и проектом `Шляк_ИСЭбд-41_Лаб_2_Проект.docx`. В лабораторном проекте представлены диаграммы вариантов использования, компонентов, последовательности и развёртывания. Ниже отражено уточнение проектной архитектуры на уровне реализации.

## Компоненты

```mermaid
flowchart LR
    U[Браузер] --> W[web / Nginx + React]
    W --> A[api / FastAPI]
    A --> D[(PostgreSQL + pgvector)]
    I[index-worker] --> D
    I --> M[SentenceTransformer CPU]
    A --> M2[SentenceTransformer CPU / запросы]
```

Один и тот же идентификатор модели из `.env` используется в API для векторизации запросов и в worker для векторизации фрагментов. Файлы модели кешируются в общем persistent volume. API создаёт записи `index_jobs`, worker принимает их транзакционно с `FOR UPDATE SKIP LOCKED`.

**Отличие от диаграммы развёртывания лабораторной:** в её схеме сервер в Docker содержит web-интерфейс и Backend (Python), а браузер размещается на отдельном клиентском устройстве. При реализации Backend разбит на процессы `api` и `index-worker`, добавлен PostgreSQL в отдельном контейнере. Все они принадлежат одному Docker Compose на сервере. Таким образом исходная клиент-серверная схема сохранена.

## Варианты использования

- Загрузить документы в корпус, открыть список и просмотр, удалить документ.
- Построить/полностью обновить индекс и просмотреть состояние задания.
- Выполнить семантический поиск и сравнить с полнотекстовым по одним и тем же входным данным.

## Последовательность

```mermaid
sequenceDiagram
    actor User as Пользователь
    participant Web as Web / React
    participant API as FastAPI
    participant DB as PostgreSQL / pgvector
    participant Worker as index-worker
    User->>Web: Загрузить TXT
    Web->>API: POST /api/documents/upload
    API->>DB: Сохранить документы, SHA-256
    DB-->>API: ID документов
    API-->>Web: Список загруженных
    User->>Web: Построить индекс
    Web->>API: POST /api/index/build
    API->>DB: Создать queued job
    Worker->>DB: FOR UPDATE SKIP LOCKED
    Worker->>Worker: Очистить, разбить, векторизовать
    Worker->>DB: Атомарно заменить чанки и эмбеддинги
    Web->>API: GET /api/index/status
    API-->>Web: Статистика индексации
    User->>Web: Ввести запрос
    Web->>API: POST /api/search/semantic
    API->>API: Векторизовать запрос
    API->>DB: Найти ближайшие фрагменты
    DB-->>API: Фрагменты с расстояниями
    API->>API: Агрегация по документам и Top-K
    API-->>Web: Ранжированный список
    opt Сравнение по словам
        Web->>API: POST /api/search/compare
        API->>DB: to_tsvector + plainto_tsquery
        API-->>Web: Две независимые выдачи
    end
```

## Схема данных

```mermaid
erDiagram
    CORPORA ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : split_into
    CORPORA { int id PK string name }
    DOCUMENTS { int id PK int corpus_id FK string name text content string checksum string status datetime created_at datetime updated_at }
    DOCUMENT_CHUNKS { bigint id PK int document_id FK int position text content vector embedding string model_version }
    INDEX_JOBS { int id PK string status string job_type datetime started_at datetime completed_at jsonb stats }
```

`documents` имеет уникальную пару `(corpus_id, checksum)`, `document_chunks` — `(document_id, position)`, индекс HNSW векторов с `vector_cosine_ops` и GIN индекс русского полнотекстового представления.

## Алгоритм

1. Нормализуем пробелы, переносы и управляющие символы без агрессивного удаления смысловых частей.
2. Разбиваем документ на куски приблизительно по 500 символов с перекрытием 100, предпочтительно по пробелам и границам предложений. Фрагменты, превышающие длину контекста модели, дополнительно делим с перекрытием по токенам.
3. Строим нормализованные эмбеддинги через Sentence Transformers (384 измерения) и храним их в `pgvector`.
4. Для запроса вычисляем эмбеддинг той же моделью, ищем по косинусному расстоянию `1 - cosine_similarity`, оставляем лучший чанк на каждый документ и сортируем документы.
5. Для базы сравнения применяем PostgreSQL `plainto_tsquery('russian', query)` + `ts_rank_cd`. Его значения нельзя напрямую сравнивать с косинусным сходством.

## Операционные свойства

Хранение в Postgres volume сохраняет документы и индексы после перезапуска; model cache volume сохраняет скачанные веса. Обновление фрагментов каждого документа выполняется в одной транзакции. При ошибке задания сохраняется диагностика. Для локального курсового проекта достаточно одного worker; масштабирование потребует дополнительной логики восстановления заданий и блокировок.

## Разделение интерфейса (KISS/DRY)

- `frontend/src/App.jsx` — навигация и общие данные.
- `frontend/src/pages/` — «Обзор», «Документы», «Индексация», «Поиск».
- `frontend/src/components/` — просмотр документа и списки найденного.
- `frontend/src/api.js` — единая обработка HTTP-ошибок; `frontend/src/lib/data.js` — расчёты статистики и пересечения рангов.

Навигация использует hash-адреса без React Router. Диаграммы — простые CSS-полосы, отображающие реальные данные из API. Графические библиотеки и новые backend-компоненты не требуются.
