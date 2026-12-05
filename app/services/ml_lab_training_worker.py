"""Database-backed worker for durable AI Model Lab training jobs.

The PostgreSQL queue is the source of truth. Multiple web processes may poll it;
row-level SKIP LOCKED claims ensure a queued run is owned by only one worker.
"""
import atexit
import os
import socket
import threading
import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_

from app.extensions import db
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.models.ml_lab_project import MlLabProject

POLL_SECONDS = 5
HEARTBEAT_SECONDS = 20
STALE_AFTER_SECONDS = 300
MAX_ATTEMPTS = 3

_worker_lock = threading.Lock()
_worker_thread = None
_worker_stop = threading.Event()


def _new_worker_id():
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def recover_stale_training_runs():
    """Requeue expired leases; fail jobs that exhausted their retry budget."""
    cutoff = datetime.utcnow() - timedelta(seconds=STALE_AFTER_SECONDS)
    stale = (
        MlLabTrainingRun.query
        .filter(
            MlLabTrainingRun.status == "running",
            or_(
                MlLabTrainingRun.heartbeat_at < cutoff,
                (MlLabTrainingRun.heartbeat_at.is_(None))
                & (MlLabTrainingRun.started_at < cutoff),
            ),
        )
        .with_for_update(skip_locked=True)
        .all()
    )
    recovered = 0
    now = datetime.utcnow()
    for run in stale:
        run.worker_id = None
        run.heartbeat_at = None
        if run.attempts >= MAX_ATTEMPTS:
            run.status = "failed"
            run.progress = 100
            run.message = "Training stopped after repeated worker interruptions"
            run.error = "The training worker lease expired too many times"
            run.completed_at = now
            project = db.session.get(MlLabProject, run.project_id)
            if project is not None:
                previous_success = MlLabTrainingRun.query.filter(
                    MlLabTrainingRun.project_id == run.project_id,
                    MlLabTrainingRun.user_id == run.user_id,
                    MlLabTrainingRun.status == "completed",
                    MlLabTrainingRun.id != run.id,
                ).count()
                project.status = "trained" if previous_success else "draft"
        else:
            run.status = "queued"
            run.progress = 0
            run.message = "Training queued again after an interrupted worker"
            run.started_at = None
        recovered += 1
    if recovered:
        db.session.commit()
    else:
        db.session.rollback()
    return recovered


def claim_next_training_run(worker_id):
    """Atomically claim the oldest queued job and persist its lease."""
    run = (
        MlLabTrainingRun.query
        .filter_by(status="queued")
        .order_by(MlLabTrainingRun.created_at.asc(), MlLabTrainingRun.id.asc())
        .with_for_update(skip_locked=True)
        .first()
    )
    if run is None:
        db.session.rollback()
        return None
    now = datetime.utcnow()
    run.status = "running"
    run.progress = max(run.progress, 1)
    run.message = "Training worker claimed this job"
    run.worker_id = worker_id
    run.heartbeat_at = now
    run.started_at = now
    run.attempts += 1
    run.error = None
    db.session.commit()
    return {"id": run.id, "project_id": run.project_id, "user_id": run.user_id}


def _heartbeat(app, run_id, worker_id, stop_event):
    while not stop_event.wait(HEARTBEAT_SECONDS):
        with app.app_context():
            try:
                updated = (
                    db.session.query(MlLabTrainingRun)
                    .filter_by(
                        id=run_id,
                        status="running",
                        worker_id=worker_id,
                    )
                    .update(
                        {"heartbeat_at": datetime.utcnow()},
                        synchronize_session=False,
                    )
                )
                db.session.commit()
                if not updated:
                    return
            except Exception:
                db.session.rollback()
                app.logger.exception("AI Model Lab heartbeat update failed for run %s", run_id)
            finally:
                db.session.remove()


def _run_claimed_job(app, job, worker_id):
    from app.services.ml_lab_training import _train

    heartbeat_stop = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat,
        args=(app, job["id"], worker_id, heartbeat_stop),
        name=f"ml-lab-heartbeat-{job['id']}",
        daemon=True,
    )
    heartbeat.start()
    try:
        _train(
            app,
            job["id"],
            job["project_id"],
            job["user_id"],
            worker_id=worker_id,
        )
    finally:
        heartbeat_stop.set()
        heartbeat.join(timeout=HEARTBEAT_SECONDS + 2)
        with app.app_context():
            db.session.remove()


def _worker_loop(app):
    worker_id = _new_worker_id()
    app.logger.info("AI Model Lab training worker started (%s)", worker_id)
    while not _worker_stop.is_set():
        try:
            with app.app_context():
                recover_stale_training_runs()
                job = claim_next_training_run(worker_id)
            if job is None:
                _worker_stop.wait(POLL_SECONDS)
                continue
            app.logger.info("AI Model Lab worker claimed training run %s", job["id"])
            try:
                _run_claimed_job(app, job, worker_id)
            except Exception:
                app.logger.exception("Unexpected AI Model Lab worker failure for run %s", job["id"])
        except Exception:
            app.logger.exception("AI Model Lab worker polling cycle failed")
            _worker_stop.wait(POLL_SECONDS)
    app.logger.info("AI Model Lab training worker stopped")


def start_training_worker(app):
    """Start one poller per process; tests and explicitly disabled deployments skip it."""
    global _worker_thread
    enabled = os.getenv("ML_LAB_TRAINING_WORKER_ENABLED", "true").strip().lower()
    if app.config.get("TESTING") or enabled not in {"1", "true", "yes", "on"}:
        app.logger.info("AI Model Lab training worker disabled")
        return
    with _worker_lock:
        if _worker_thread and _worker_thread.is_alive():
            return
        _worker_stop.clear()
        _worker_thread = threading.Thread(
            target=_worker_loop,
            args=(app,),
            name="ml-lab-training-worker",
            daemon=True,
        )
        _worker_thread.start()


def stop_training_worker():
    """Stop polling and allow the active job to finish its current execution."""
    _worker_stop.set()
    thread = _worker_thread
    if thread and thread.is_alive():
        thread.join(timeout=10)


atexit.register(stop_training_worker)
