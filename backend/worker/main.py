"""Один процесс для последовательной индексации документов."""
import logging
import time

from app.config import get_settings
from app.db import SessionLocal
from app.services.indexing import IndexStepTimeout, claim_job, recover_interrupted_jobs, run_job

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    with SessionLocal() as db:
        recover_interrupted_jobs(db)
    while True:
        try:
            with SessionLocal() as db:
                job = claim_job(db)
            if job:
                logger.info("Индексация #%s: начало", job.id)
                run_job(job.id)
            else:
                time.sleep(get_settings().worker_poll_seconds)
        except IndexStepTimeout:
            logger.exception("Истёк тайм-аут; worker будет перезапущен")
            raise SystemExit(1)
        except Exception:
            logger.exception("Ошибка index-worker")
            time.sleep(3)


if __name__ == "__main__":
    main()
