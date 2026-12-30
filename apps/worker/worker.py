"""Standalone isolated simulation worker.

Consumes queued run IDs from Redis (futurescape:simulation_queue) when REDIS_URL
is configured, or polls the database for QUEUED runs in local environments.
Idempotent: retries never overwrite SUCCEEDED or CANCELLED runs.
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.entities import SimulationRun  # noqa: E402
from app.services.queue import process_simulation_run  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [worker] %(levelname)s %(message)s")
logger = logging.getLogger("futurescape.worker")


def main() -> None:
    settings = get_settings()
    redis_client = None
    if settings.REDIS_URL:
        try:
            import redis
            redis_client = redis.from_url(settings.REDIS_URL)
            redis_client.ping()
            logger.info("Connected to Redis queue at %s", settings.REDIS_URL)
        except Exception as exc:
            logger.warning("Redis unavailable (%s); falling back to DB polling.", exc)
            redis_client = None

    logger.info("Futurescape simulation worker started.")
    while True:
        try:
            if redis_client is not None:
                item = redis_client.blpop("futurescape:simulation_queue", timeout=5)
                if item:
                    run_id = item[1].decode("utf-8")
                    logger.info("Processing Redis job %s", run_id)
                    db = SessionLocal()
                    try:
                        process_simulation_run(db, run_id)
                    finally:
                        db.close()
                continue

            db = SessionLocal()
            try:
                queued = (
                    db.query(SimulationRun)
                    .filter(SimulationRun.status == "QUEUED")
                    .order_by(SimulationRun.created_at.asc())
                    .first()
                )
                if queued:
                    logger.info("Processing DB-queued job %s", queued.id)
                    process_simulation_run(db, queued.id)
                else:
                    time.sleep(2.0)
            finally:
                db.close()
        except KeyboardInterrupt:
            logger.info("Worker shutting down cleanly.")
            break
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(3.0)


if __name__ == "__main__":
    main()
