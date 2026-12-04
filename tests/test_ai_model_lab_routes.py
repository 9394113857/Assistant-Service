import unittest
from unittest.mock import Mock, patch

from app import create_app
from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_session import MlLabSession
from flask_jwt_extended import create_access_token


class AiModelLabRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def headers(self, identity="101", role="user"):
        token = create_access_token(
            identity=identity,
            additional_claims={"role": role},
        )
        return {"Authorization": f"Bearer {token}"}

    def mock_profile(self, user_id=101, role="user"):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"user_id": user_id, "role": role}
        return response

    def test_workspace_requires_login(self):
        response = self.client.get("/api/v1/ml-lab/session/current")
        self.assertEqual(response.status_code, 401)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_workspace_creates_temporary_session(self, get_profile):
        get_profile.return_value = self.mock_profile()
        response = self.client.get(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["retention"], "temporary")
        self.assertEqual(payload["projects"], [])
        self.assertEqual(MlLabSession.query.count(), 1)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_user_can_create_and_list_project(self, get_profile):
        get_profile.return_value = self.mock_profile()
        created = self.client.post(
            "/api/v1/ml-lab/projects",
            json={
                "name": "Fruit Recognition",
                "description": "Classify fruit images",
            },
            headers=self.headers(),
        )
        self.assertEqual(created.status_code, 201)
        project = created.get_json()["project"]
        self.assertEqual(project["task_type"], "image_classification")

        listed = self.client.get(
            "/api/v1/ml-lab/projects",
            headers=self.headers(),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.get_json()["items"]), 1)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_user_cannot_access_another_users_project(self, get_profile):
        get_profile.return_value = self.mock_profile(user_id=202)
        session = MlLabSession(user_id=202, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        project = MlLabProject(
            session_id=session.id,
            user_id=202,
            name="Private project",
        )
        db.session.add(project)
        db.session.commit()

        response = self.client.delete(
            f"/api/v1/ml-lab/projects/{project.id}",
            headers=self.headers(identity="101"),
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(MlLabProject.query.count(), 1)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_logout_cleanup_deletes_only_current_users_workspace(self, get_profile):
        get_profile.return_value = self.mock_profile()
        session = MlLabSession(user_id=101, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        db.session.add(MlLabProject(
            session_id=session.id,
            user_id=101,
            name="Temporary project",
        ))
        db.session.commit()

        response = self.client.delete(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(MlLabSession.query.count(), 0)
        self.assertEqual(MlLabProject.query.count(), 0)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_seller_role_is_rejected(self, get_profile):
        response = self.client.get(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(role="seller"),
        )
        self.assertEqual(response.status_code, 403)
        get_profile.assert_not_called()


if __name__ == "__main__":
    unittest.main()
