import logging
import time
from app.config import get_settings
from app.db import SessionLocal
from app.services.indexing import claim_job, run_job

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    # Возвращаем осиротевшие задания после аварийного завершения контейнера.
    from sqlalchemy import update
    from app.models import IndexJob
    with SessionLocal.begin() as db:
        db.execute(update(IndexJob).where(IndexJob.status == "running").values(status="queued"))
    while True:
        try:
            with SessionLocal() as db:
                job = claim_job(db)
            if job:
                logger.info("Начата индексация #%s", job.id)
                run_job(job.id)
            else:
                time.sleep(get_settings().worker_poll_seconds)
        except Exception:
            logger.exception("Ошибка index-worker")
            time.sleep(3)


if __name__ == "__main__":
    main()
