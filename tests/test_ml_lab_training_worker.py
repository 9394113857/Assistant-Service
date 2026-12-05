import unittest
from datetime import datetime, timedelta

from app import create_app
from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.services.ml_lab_training import _train
from app.services.ml_lab_training_worker import (
    MAX_ATTEMPTS,
    claim_next_training_run,
    recover_stale_training_runs,
)


class MlLabTrainingWorkerTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def _queued_run(self):
        project = MlLabProject(user_id=501, name="Worker test project")
        db.session.add(project)
        db.session.flush()
        run = MlLabTrainingRun(project_id=project.id, user_id=501)
        db.session.add(run)
        db.session.commit()
        return run

    def test_claim_marks_job_running_and_prevents_second_claim(self):
        run = self._queued_run()

        claimed = claim_next_training_run("worker-one")
        self.assertEqual(claimed["id"], run.id)

        stored = db.session.get(MlLabTrainingRun, run.id)
        self.assertEqual(stored.status, "running")
        self.assertEqual(stored.worker_id, "worker-one")
        self.assertEqual(stored.attempts, 1)
        self.assertIsNotNone(stored.heartbeat_at)
        self.assertIsNone(claim_next_training_run("worker-two"))

    def test_stale_worker_cannot_take_over_a_reclaimed_job(self):
        run = self._queued_run()
        run.status = "running"
        run.worker_id = "current-worker"
        run.attempts = 2
        db.session.commit()
        run_id = run.id
        project_id = run.project_id
        user_id = run.user_id

        _train(
            self.app,
            run_id,
            project_id,
            user_id,
            worker_id="stale-worker",
        )

        stored = db.session.get(MlLabTrainingRun, run_id)
        self.assertEqual(stored.status, "running")
        self.assertEqual(stored.worker_id, "current-worker")
        self.assertEqual(stored.attempts, 2)

    def test_failed_training_restores_project_status(self):
        run = self._queued_run()
        run.status = "running"
        run.worker_id = "worker-one"
        run.attempts = 1
        db.session.commit()
        run_id = run.id
        project_id = run.project_id
        user_id = run.user_id

        _train(
            self.app,
            run_id,
            project_id,
            user_id,
            worker_id="worker-one",
        )

        # _train runs in its own Flask application context/session.
        db.session.expire_all()
        stored_run = db.session.get(MlLabTrainingRun, run_id)
        stored_project = db.session.get(MlLabProject, project_id)
        self.assertEqual(stored_run.status, "failed")
        self.assertEqual(stored_project.status, "draft")

    def test_expired_worker_lease_requeues_job(self):
        run = self._queued_run()
        run.status = "running"
        run.worker_id = "dead-worker"
        run.attempts = 1
        run.started_at = datetime.utcnow() - timedelta(minutes=10)
        run.heartbeat_at = datetime.utcnow() - timedelta(minutes=10)
        db.session.commit()

        recovered = recover_stale_training_runs()

        self.assertEqual(recovered, 1)
        stored = db.session.get(MlLabTrainingRun, run.id)
        self.assertEqual(stored.status, "queued")
        self.assertIsNone(stored.worker_id)
        self.assertIsNone(stored.heartbeat_at)
        self.assertEqual(stored.attempts, 1)

    def test_expired_job_fails_after_retry_limit(self):
        run = self._queued_run()
        run.status = "running"
        run.worker_id = "dead-worker"
        run.attempts = MAX_ATTEMPTS
        run.started_at = datetime.utcnow() - timedelta(minutes=10)
        run.heartbeat_at = datetime.utcnow() - timedelta(minutes=10)
        db.session.commit()

        recovered = recover_stale_training_runs()

        self.assertEqual(recovered, 1)
        stored = db.session.get(MlLabTrainingRun, run.id)
        self.assertEqual(stored.status, "failed")
        self.assertEqual(stored.attempts, MAX_ATTEMPTS)
        self.assertIsNotNone(stored.completed_at)
        self.assertIsNone(stored.worker_id)


if __name__ == "__main__":
    unittest.main()
