"""Очередь индексации: один worker, прогресс и ограничение повторных попыток."""
import logging
import queue
import threading
import time

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import Document, DocumentChunk, IndexJob, utc_now
from app.services.embeddings import embed, fit_model_context, get_model
from app.services.text import split_chunks

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 2


class IndexStepTimeout(TimeoutError):
    """Операция индексации превысила ограничение времени."""


def enqueue_job(db: Session, kind: str) -> IndexJob:
    if kind not in ("build", "rebuild"):
        raise ValueError("Неизвестный тип индексации")
    db.execute(text("SELECT pg_advisory_xact_lock(15862026)"))
    active = db.scalar(select(IndexJob.id).where(IndexJob.status.in_(["queued", "running"])).limit(1))
    if active is not None:
        raise ValueError("Индексация уже выполняется")
    job = IndexJob(status="queued", job_type=kind, stats={"stage": "queued", "attempts": 0})
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def claim_job(db: Session) -> IndexJob | None:
    with db.begin():
        job = db.scalar(select(IndexJob).where(IndexJob.status == "queued")
                        .order_by(IndexJob.id).with_for_update(skip_locked=True).limit(1))
        if job:
            job.status = "running"
            job.started_at = utc_now()
            job.stats = {**(job.stats or {}), "attempts": (job.stats or {}).get("attempts", 0) + 1,
                         "stage": "preparing"}
    return job


def recover_interrupted_jobs(db: Session) -> None:
    """После падения worker ограничиваем повторные попытки, а не зацикливаем их."""
    with db.begin():
        jobs = db.scalars(select(IndexJob).where(IndexJob.status == "running")
                          .with_for_update()).all()
        for job in jobs:
            if (job.stats or {}).get("attempts", 0) >= MAX_ATTEMPTS:
                job.status = "failed"
                job.completed_at = utc_now()
                job.error_message = ("Обработчик аварийно завершался повторно. "
                                     "Проверьте память компьютера и логи index-worker.")
                job.stats = {**(job.stats or {}), "stage": "failed"}
            else:
                job.status = "queued"
                job.stats = {**(job.stats or {}), "stage": "queued"}


def _save_progress(job_id: int, stats: dict) -> None:
    with SessionLocal.begin() as db:
        job = db.get(IndexJob, job_id)
        if job is not None:
            job.stats = dict(stats)


def _bounded_step(action, timeout_seconds: float, on_tick):
    """Не допускает бесконечного ожидания модели/инференса.

    Заблокированная библиотека работает в daemon-потоке. При превышении
    тайм-аута worker завершится с ошибкой и будет перезапущен Docker.
    """
    out = queue.Queue(maxsize=1)

    def run():
        try:
            out.put((True, action()))
        except BaseException as exc:
            out.put((False, exc))

    threading.Thread(target=run, daemon=True, name="index-step").start()
    deadline = time.monotonic() + timeout_seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise IndexStepTimeout(f"Превышено время ожидания ({timeout_seconds:g} с). Проверьте загрузку модели и ресурсы компьютера")
        try:
            ok, value = out.get(timeout=min(3, remaining))
            if ok:
                return value
            raise value
        except queue.Empty:
            on_tick()


def run_job(job_id: int) -> None:
    settings = get_settings()
    started = time.perf_counter()
    stats = {"documents": 0, "chunks": 0, "duration_seconds": 0, "stage": "preparing"}

    def progress(stage: str, document_id: int | None = None):
        stats["stage"] = stage
        if document_id is not None:
            stats["current_document"] = document_id
        stats["duration_seconds"] = round(time.perf_counter() - started, 1)
        _save_progress(job_id, stats)

    with SessionLocal() as db:
        job = db.get(IndexJob, job_id)
        if job is None:
            return
        stats["attempts"] = (job.stats or {}).get("attempts", 0)
        docs = select(Document.id)
        if job.job_type == "build":
            # Повторно индексируем также документы со старой версией модели.
            current = select(DocumentChunk.id).where(
                DocumentChunk.document_id == Document.id,
                DocumentChunk.model_version == settings.embedding_model,
            ).exists()
            docs = docs.where((Document.status != "indexed") | ~current)
        doc_ids = db.scalars(docs.order_by(Document.id)).all()
    stats["total_documents"] = len(doc_ids)

    try:
        if doc_ids:
            progress("loading_model")
            logger.info("Загрузка модели %s для индексации #%s", settings.embedding_model, job_id)
            _bounded_step(get_model, settings.index_step_timeout_seconds,
                          lambda: progress("loading_model"))
        for doc_id in doc_ids:
            progress("preparing", doc_id)
            with SessionLocal() as db:
                doc = db.get(Document, doc_id)
                if doc is None:
                    continue
                content, checksum = doc.content, doc.checksum
            fragments = fit_model_context(split_chunks(content, settings.chunk_size, settings.chunk_overlap))
            if not fragments:
                raise ValueError(f"Документ {doc_id} не содержит текста")
            progress("embedding", doc_id)
            vectors = _bounded_step(lambda: embed(fragments), settings.index_step_timeout_seconds,
                                    lambda: progress("embedding", doc_id))
            if len(vectors) != len(fragments):
                raise RuntimeError(f"Модель вернула неверное число векторов для документа {doc_id}")
            with SessionLocal.begin() as db:
                document = db.get(Document, doc_id, with_for_update=True)
                if document is None:
                    continue
                # Документ могли заменить в интерфейсе во время вычисления векторов.
                # Не записываем фрагменты старого содержимого поверх нового.
                if document.checksum != checksum:
                    logger.info("Документ #%s изменился во время индексации; оставлен pending", doc_id)
                    continue
                db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
                for position, (fragment, vector) in enumerate(zip(fragments, vectors, strict=True)):
                    db.add(DocumentChunk(document_id=doc_id, position=position, content=fragment,
                                         embedding=vector, model_version=settings.embedding_model))
                document.status = "indexed"
            stats["documents"] += 1
            stats["chunks"] += len(fragments)
            progress("saving")
        progress("completed")
        with SessionLocal.begin() as db:
            job = db.get(IndexJob, job_id)
            job.status = "completed"
            job.completed_at = utc_now()
            job.stats = dict(stats)
    except Exception as exc:
        logger.exception("Ошибка индексации #%s", job_id)
        stats["stage"] = "failed"
        stats["duration_seconds"] = round(time.perf_counter() - started, 1)
        with SessionLocal.begin() as db:
            job = db.get(IndexJob, job_id)
            if job is not None:
                job.status = "failed"
                job.completed_at = utc_now()
                job.error_message = str(exc)[:2000]
                job.stats = dict(stats)
        if isinstance(exc, IndexStepTimeout):
            # Daemon-поток может ещё ждать сетевой ответ. Worker должен выйти.
            raise
