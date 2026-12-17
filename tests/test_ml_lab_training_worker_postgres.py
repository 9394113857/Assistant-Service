"""PostgreSQL-only concurrency coverage for the AI Model Lab job queue.

The CI PostgreSQL service runs the complete Alembic upgrade before this module.
Set POSTGRES_TEST_DATABASE_URL to run locally; otherwise these tests are skipped.
"""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app import create_app
from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.services.ml_lab_training_worker import claim_next_training_run


DATABASE_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "POSTGRES_TEST_DATABASE_URL is not configured")
class PostgreSQLTrainingWorkerConcurrencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(testing=True, database_url=DATABASE_URL)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()

    def setUp(self):
        with self.app.app_context():
            self.project = MlLabProject(user_id=987654, name="PostgreSQL worker concurrency test")
            db.session.add(self.project)
            db.session.flush()
            self.project_id = self.project.id
            self.runs = [
                MlLabTrainingRun(project_id=self.project.id, user_id=987654),
                MlLabTrainingRun(project_id=self.project.id, user_id=987654),
            ]
            db.session.add_all(self.runs)
            db.session.commit()
            self.run_ids = [run.id for run in self.runs]

    def tearDown(self):
        with self.app.app_context():
            db.session.query(MlLabTrainingRun).filter(
                MlLabTrainingRun.id.in_(self.run_ids)
            ).delete(synchronize_session=False)
            db.session.query(MlLabProject).filter_by(id=self.project_id).delete()
            db.session.commit()
            db.session.remove()

    def _concurrent_claim(self, worker_id, barrier):
        with self.app.app_context():
            barrier.wait(timeout=10)
            result = claim_next_training_run(worker_id)
            db.session.remove()
            return result

    def test_two_workers_claim_distinct_jobs_concurrently(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(self._concurrent_claim, "postgres-worker-a", barrier),
                pool.submit(self._concurrent_claim, "postgres-worker-b", barrier),
            ]
            claimed = [future.result(timeout=20) for future in futures]

        claimed_ids = [job["id"] for job in claimed if job is not None]
        self.assertEqual(len(claimed_ids), 2)
        self.assertEqual(len(set(claimed_ids)), 2)
        self.assertEqual(set(claimed_ids), set(self.run_ids))

        with self.app.app_context():
            stored = (
                db.session.query(MlLabTrainingRun)
                .filter(MlLabTrainingRun.id.in_(self.run_ids))
                .all()
            )
            self.assertEqual({run.status for run in stored}, {"running"})
            self.assertEqual({run.attempts for run in stored}, {1})
            self.assertEqual(
                {run.worker_id for run in stored},
                {"postgres-worker-a", "postgres-worker-b"},
            )

    def test_only_one_worker_can_claim_a_single_queued_job(self):
        with self.app.app_context():
            db.session.query(MlLabTrainingRun).filter(
                MlLabTrainingRun.id == self.run_ids[1]
            ).delete(synchronize_session=False)
            db.session.commit()

        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(self._concurrent_claim, "postgres-worker-a", barrier),
                pool.submit(self._concurrent_claim, "postgres-worker-b", barrier),
            ]
            claimed = [future.result(timeout=20) for future in futures]

        self.assertEqual(sum(job is not None for job in claimed), 1)
        self.assertEqual(
            [job["id"] for job in claimed if job is not None],
            [self.run_ids[0]],
        )


if __name__ == "__main__":
    unittest.main()
