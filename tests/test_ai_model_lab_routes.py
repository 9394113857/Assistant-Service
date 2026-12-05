import unittest
from contextlib import nullcontext
from unittest.mock import patch
from io import BytesIO
from PIL import Image
from unittest.mock import Mock, patch

from app import create_app
from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_class import MlLabClass
from app.models.ml_lab_session import MlLabSession
from app.models.ml_lab_image import MlLabImage
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.models.ml_lab_storage_deletion import MlLabStorageDeletion
from app.services.ml_lab_storage import StorageOperationError
from app.services.ml_lab_image_storage import process_and_store_image
from app.services.ml_lab_training import _train, predict_image
from flask_jwt_extended import create_access_token


class AiModelLabRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.storage_objects = {}
        self.storage_patches = [
            patch("app.services.ml_lab_image_storage.upload_bytes", side_effect=self.fake_upload),
            patch("app.services.ml_lab_image_storage.download_bytes", side_effect=self.fake_download),
            patch("app.services.ml_lab_image_storage.delete_objects", side_effect=self.fake_delete),
            patch("app.services.ml_lab_image_storage.delete_prefix", side_effect=self.fake_delete_prefix),
            patch("app.services.ml_lab_storage.upload_bytes", side_effect=self.fake_upload),
            patch("app.services.ml_lab_storage.download_bytes", side_effect=self.fake_download),
            patch("app.services.ml_lab_training.upload_bytes", side_effect=self.fake_upload),
            patch("app.services.ml_lab_training.download_bytes", side_effect=self.fake_download),
        ]
        for storage_patch in self.storage_patches:
            storage_patch.start()

    def tearDown(self):
        for storage_patch in self.storage_patches:
            storage_patch.stop()
        db.session.remove()
        db.drop_all()
        self.context.pop()


    def fake_upload(self, key, content, content_type="application/octet-stream"):
        self.storage_objects[key] = bytes(content)
        return key

    def fake_download(self, key):
        if key not in self.storage_objects:
            raise FileNotFoundError(key)
        return self.storage_objects[key]

    def fake_delete(self, *keys):
        for key in keys:
            self.storage_objects.pop(key, None)

    def fake_delete_prefix(self, prefix):
        for key in list(self.storage_objects):
            if key.startswith(prefix.rstrip("/") + "/"):
                self.storage_objects.pop(key, None)

    def png_upload(self, filename="sample.png", size=(640, 320)):
        image = Image.new("RGB", size, (120, 40, 200))
        output = BytesIO()
        image.save(output, format="PNG")
        output.seek(0)
        return (output, filename)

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
    def test_workspace_creates_session_with_permanent_projects(self, get_profile):
        get_profile.return_value = self.mock_profile()
        response = self.client.get(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["retention"], "permanent")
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
        get_profile.return_value = self.mock_profile(user_id=101)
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
    def test_logout_ends_session_but_preserves_user_projects(self, get_profile):
        get_profile.return_value = self.mock_profile()
        session = MlLabSession(user_id=101, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        project = MlLabProject(
            session_id=session.id,
            user_id=101,
            name="Durable project",
        )
        db.session.add(project)
        db.session.commit()

        response = self.client.delete(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(MlLabSession.query.count(), 1)
        self.assertEqual(MlLabSession.query.first().status, "ended")
        self.assertEqual(MlLabProject.query.count(), 1)

        listed = self.client.get(
            "/api/v1/ml-lab/projects",
            headers=self.headers(),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["name"] for item in listed.get_json()["items"]], ["Durable project"])

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_seller_role_is_rejected(self, get_profile):
        response = self.client.get(
            "/api/v1/ml-lab/session/current",
            headers=self.headers(role="seller"),
        )
        self.assertEqual(response.status_code, 403)
        get_profile.assert_not_called()


    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_user_can_create_list_and_delete_dynamic_classes(self, get_profile):
        get_profile.return_value = self.mock_profile()
        created_project = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Fruit classifier"},
            headers=self.headers(),
        )
        project_id = created_project.get_json()["project"]["id"]

        created_class = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Apple"},
            headers=self.headers(),
        )
        self.assertEqual(created_class.status_code, 201)
        class_id = created_class.get_json()["class"]["id"]

        duplicate = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "apple"},
            headers=self.headers(),
        )
        self.assertEqual(duplicate.status_code, 409)

        listed = self.client.get(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            headers=self.headers(),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["name"] for item in listed.get_json()["items"]], ["Apple"])

        deleted = self.client.delete(
            f"/api/v1/ml-lab/classes/{class_id}",
            headers=self.headers(),
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(MlLabClass.query.count(), 0)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_classes_are_scoped_to_the_authenticated_account(self, get_profile):
        get_profile.return_value = self.mock_profile()
        session = MlLabSession(user_id=101, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        project = MlLabProject(session_id=session.id, user_id=101, name="Owned project")
        db.session.add(project)
        db.session.commit()

        response = self.client.post(
            f"/api/v1/ml-lab/projects/{project.id}/classes",
            json={"name": "Private category"},
            headers=self.headers(identity="202"),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(MlLabClass.query.count(), 0)


    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_user_can_restore_latest_training_run_for_project(self, get_profile):
        get_profile.return_value = self.mock_profile()
        created = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Restore training state"},
            headers=self.headers(),
        )
        project_id = created.get_json()["project"]["id"]
        run = MlLabTrainingRun(
            project_id=project_id,
            user_id=101,
            status="running",
            progress=55,
            message="Training the image classifier",
        )
        db.session.add(run)
        db.session.commit()

        response = self.client.get(
            f"/api/v1/ml-lab/projects/{project_id}/training-runs/latest",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()["run"]
        self.assertEqual(payload["id"], run.id)
        self.assertEqual(payload["status"], "running")
        self.assertEqual(payload["progress"], 55)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_latest_training_run_is_scoped_to_project_owner(self, get_profile):
        get_profile.return_value = self.mock_profile(user_id=101)
        session = MlLabSession(user_id=202, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        project = MlLabProject(session_id=session.id, user_id=202, name="Other user's project")
        db.session.add(project)
        db.session.commit()

        response = self.client.get(
            f"/api/v1/ml-lab/projects/{project.id}/training-runs/latest",
            headers=self.headers(identity="101"),
        )
        self.assertEqual(response.status_code, 404)

    def test_real_training_creates_metrics_and_predicts_unseen_image(self):
        session = MlLabSession(user_id=101, expires_at=__import__("datetime").datetime.utcnow())
        db.session.add(session)
        db.session.flush()
        project = MlLabProject(session_id=session.id, user_id=101, name="Train test")
        db.session.add(project)
        db.session.flush()
        class_a = MlLabClass(project_id=project.id, user_id=101, name="Dark")
        class_b = MlLabClass(project_id=project.id, user_id=101, name="Bright")
        db.session.add_all([class_a, class_b])
        db.session.flush()

        for item, color in [(class_a, (0, 0, 0)), (class_b, (255, 255, 255))]:
            for index in range(5):
                image = Image.new("RGB", (96 + index, 80), color)
                output = BytesIO()
                image.save(output, format="PNG")
                output.seek(0)
                stored = process_and_store_image(output, 101, project.id)
                db.session.add(MlLabImage(
                    project_id=project.id,
                    class_id=item.id,
                    user_id=101,
                    storage_key=stored["storage_key"],
                    thumbnail_key=stored["thumbnail_key"],
                    original_filename=f"{item.name}-{index}.png",
                    width=stored["width"],
                    height=stored["height"],
                    file_size=stored["file_size"],
                ))

        run = MlLabTrainingRun(project_id=project.id, user_id=101)
        db.session.add(run)
        db.session.commit()
        _train(type('CurrentContextApp', (), {'app_context': lambda self: nullcontext()})(), run.id, project.id, 101)

        completed = db.session.get(MlLabTrainingRun, run.id)
        self.assertEqual(completed.status, "completed")
        self.assertIsNotNone(completed.accuracy)
        self.assertIsNotNone(completed.loss)
        self.assertEqual(completed.metrics["total_images"], 10)

        test_image = Image.new("RGB", (100, 90), (0, 0, 0))
        test_output = BytesIO()
        test_image.save(test_output, format="PNG")
        test_output.seek(0)
        result = predict_image(completed.model_key, test_output)
        self.assertEqual(result["predicted_class"], "Dark")
        self.assertGreaterEqual(result["confidence"], 0.0)
        self.assertLessEqual(result["confidence"], 1.0)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_image_upload_is_normalized_and_user_can_manage_dataset(self, get_profile):
        get_profile.return_value = self.mock_profile()
        project_response = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Image test"},
            headers=self.headers(),
        )
        project_id = project_response.get_json()["project"]["id"]
        class_response = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Purple object"},
            headers=self.headers(),
        )
        class_id = class_response.get_json()["class"]["id"]

        uploaded = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes/{class_id}/images",
            data={"image": self.png_upload()},
            headers=self.headers(),
            content_type="multipart/form-data",
        )
        self.assertEqual(uploaded.status_code, 201)
        image = uploaded.get_json()["image"]
        self.assertEqual(image["width"], 224)
        self.assertEqual(image["height"], 224)
        self.assertEqual(MlLabImage.query.count(), 1)

        listed = self.client.get(
            f"/api/v1/ml-lab/projects/{project_id}/images",
            headers=self.headers(),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.get_json()["items"]), 1)

        preview = self.client.get(
            f"/api/v1/ml-lab/images/{image['id']}/thumbnail",
            headers=self.headers(),
        )
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.mimetype, "image/jpeg")

        with patch(
            "app.routes.ai_model_lab_routes.delete_objects",
            side_effect=self.fake_delete,
        ):
            deleted = self.client.delete(
                f"/api/v1/ml-lab/images/{image['id']}",
                headers=self.headers(),
            )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.get_json()["storage_cleanup"], "completed")
        self.assertEqual(MlLabImage.query.count(), 0)


    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_image_delete_commits_database_and_retries_storage_cleanup(self, get_profile):
        get_profile.return_value = self.mock_profile()
        project_id = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Deletion consistency"},
            headers=self.headers(),
        ).get_json()["project"]["id"]
        class_id = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Class A"},
            headers=self.headers(),
        ).get_json()["class"]["id"]
        image = MlLabImage(
            project_id=project_id,
            class_id=class_id,
            user_id=101,
            storage_key="users/101/projects/1/images/sample.jpg",
            thumbnail_key="users/101/projects/1/thumbnails/sample.jpg",
            original_filename="sample.jpg",
            width=224,
            height=224,
            file_size=100,
        )
        db.session.add(image)
        db.session.commit()

        with patch(
            "app.routes.ai_model_lab_routes.delete_objects",
            side_effect=StorageOperationError("storage temporarily unavailable"),
        ):
            deleted = self.client.delete(
                f"/api/v1/ml-lab/images/{image.id}",
                headers=self.headers(),
            )

        self.assertEqual(deleted.status_code, 202)
        self.assertEqual(MlLabImage.query.count(), 0)
        queued = MlLabStorageDeletion.query.one()
        self.assertEqual(queued.status, "pending")
        self.assertEqual(queued.attempts, 1)

        with patch(
            "app.routes.ai_model_lab_routes.delete_objects",
            side_effect=self.fake_delete,
        ):
            listed = self.client.get(
                "/api/v1/ml-lab/projects",
                headers=self.headers(),
            )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(MlLabStorageDeletion.query.one().status, "completed")

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_image_upload_rejects_invalid_file(self, get_profile):
        get_profile.return_value = self.mock_profile()
        project_id = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Invalid image test"},
            headers=self.headers(),
        ).get_json()["project"]["id"]
        class_id = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Class A"},
            headers=self.headers(),
        ).get_json()["class"]["id"]
        response = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes/{class_id}/images",
            data={"image": (BytesIO(b"not-an-image"), "bad.png")},
            headers=self.headers(),
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(MlLabImage.query.count(), 0)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_training_requires_two_classes_with_five_images_each(self, get_profile):
        get_profile.return_value = self.mock_profile()
        project_id = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "Training readiness"},
            headers=self.headers(),
        ).get_json()["project"]["id"]
        self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Class A"},
            headers=self.headers(),
        )
        response = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/train",
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least two classes", response.get_json()["error"])



    @patch("app.routes.ai_model_lab_routes.fetch_and_process_image_url")
    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_user_can_import_public_image_url_and_keep_source(self, get_profile, fetch_image):
        get_profile.return_value = self.mock_profile()
        fetch_image.return_value = ({
            "storage_key": "users/101/projects/1/images/imported.jpg",
            "thumbnail_key": "users/101/projects/1/thumbnails/imported.jpg",
            "width": 224,
            "height": 224,
            "file_size": 1234,
        }, "phone.webp")
        project_id = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "URL image import"},
            headers=self.headers(),
        ).get_json()["project"]["id"]
        class_id = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Phones"},
            headers=self.headers(),
        ).get_json()["class"]["id"]

        source_url = "https://images.example.com/phone.webp"
        response = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes/{class_id}/image-urls",
            json={"url": source_url},
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["image"]["source_url"], source_url)
        self.assertEqual(response.get_json()["image"]["width"], 224)
        record = MlLabImage.query.one()
        self.assertEqual(record.source_url, source_url)
        self.assertEqual(record.original_filename, "phone.webp")
        fetch_image.assert_called_once_with(source_url, 101, project_id)

    @patch("app.routes.ai_model_lab_routes.requests.get")
    def test_image_url_import_requires_a_url(self, get_profile):
        get_profile.return_value = self.mock_profile()
        project_id = self.client.post(
            "/api/v1/ml-lab/projects",
            json={"name": "URL validation"},
            headers=self.headers(),
        ).get_json()["project"]["id"]
        class_id = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes",
            json={"name": "Laptops"},
            headers=self.headers(),
        ).get_json()["class"]["id"]
        response = self.client.post(
            f"/api/v1/ml-lab/projects/{project_id}/classes/{class_id}/image-urls",
            json={"url": " "},
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(MlLabImage.query.count(), 0)

if __name__ == "__main__":
    unittest.main()
