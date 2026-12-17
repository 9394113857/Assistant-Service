"""Regression tests for the Docker container startup contract."""

from pathlib import Path
import unittest


class DockerStartupMigrationTests(unittest.TestCase):
    def test_container_startup_does_not_apply_database_migrations(self):
        dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
        content = dockerfile.read_text(encoding="utf-8")

        self.assertNotIn("flask --app run:app db upgrade", content)
        self.assertNotIn("flask db upgrade", content)

    def test_container_still_starts_gunicorn_on_platform_port(self):
        dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
        content = dockerfile.read_text(encoding="utf-8")

        self.assertIn(
            'exec gunicorn run:app -w 1 -b 0.0.0.0:$PORT '
            '--access-logfile - --error-logfile -',
            content,
        )


if __name__ == "__main__":
    unittest.main()
