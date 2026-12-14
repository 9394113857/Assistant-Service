import hashlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from app.services import ml_model_loader
from app.services.ml_intent_scope import (
    LEGACY_ML_INTENTS,
    SUPPORTED_REVIEW_INTENTS,
    model_matches_supported_scope,
)


class FakeModel:
    def __init__(self, classes):
        self.classes_ = classes


def manifest_for(classes, digest):
    return {
        "schema_version": 1,
        "model_id": "model-0001",
        "trained_at_utc": "2026-12-14T00:00:00+00:00",
        "training_run_id": "1001",
        "training_repository": "9394113857/assistant-ml-pipeline",
        "training_commit": "a" * 40,
        "classes": list(classes),
        "trained_class_count": len(classes),
        "class_counts": {name: 12 for name in classes},
        "metrics": {
            "accuracy": 0.82,
            "macro_f1": 0.78,
            "class_imbalance_ratio": 1.5,
            "per_class": {
                name: {"precision": 0.8, "recall": 0.75, "f1": 0.77, "support": 3}
                for name in classes
            },
        },
        "artifact": {
            "path": "models/assistant_intent_model.pkl",
            "sha256": digest,
        },
    }


class DynamicMLModelLoaderTests(unittest.TestCase):
    def test_registry_contains_more_than_five_review_intents(self):
        self.assertGreater(len(SUPPORTED_REVIEW_INTENTS), 5)
        self.assertIn("greeting", SUPPORTED_REVIEW_INTENTS)
        self.assertIn("checkout", SUPPORTED_REVIEW_INTENTS)

    def test_accepts_dynamic_subset_of_registered_classes(self):
        self.assertTrue(model_matches_supported_scope(FakeModel(["greeting", "checkout"])))
        self.assertTrue(model_matches_supported_scope(FakeModel(["view_cart", "show_orders", "track_order"])))

    def test_rejects_single_class_duplicate_or_unregistered_classes(self):
        self.assertFalse(model_matches_supported_scope(FakeModel(["greeting"])))
        self.assertFalse(model_matches_supported_scope(FakeModel(["greeting", "greeting"])))
        self.assertFalse(model_matches_supported_scope(FakeModel(["greeting", "made_up_intent"])))

    def test_legacy_five_class_artifact_remains_compatible_without_manifest(self):
        with patch.object(ml_model_loader, "MODEL_PATH", "legacy-model.pkl"), \
             patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", "missing-manifest.json"), \
             patch("app.services.ml_model_loader.os.path.exists", side_effect=lambda path: path == "legacy-model.pkl"), \
             patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(list(LEGACY_ML_INTENTS))):
            loaded = ml_model_loader.load_model()
            self.assertIsNotNone(loaded)
            self.assertEqual(ml_model_loader.get_model()[1], "ml_five_intent_v1")

    def test_valid_dynamic_manifest_loads_and_sets_immutable_model_identity(self):
        classes = ["checkout", "greeting", "view_cart"]
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"fake-model-bytes")
            digest = hashlib.sha256(b"fake-model-bytes").hexdigest()
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest_for(classes, digest), output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                loaded = ml_model_loader.load_model()
                self.assertIsNotNone(loaded)
                self.assertEqual(ml_model_loader.get_model()[1], "model-0001")

    def test_artifact_hash_mismatch_is_rejected(self):
        classes = ["checkout", "greeting"]
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"tampered")
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest_for(classes, "0" * 64), output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                self.assertIsNone(ml_model_loader.load_model())
                self.assertIsNone(ml_model_loader.get_model()[0])

    def test_dynamic_manifest_cannot_add_unregistered_class(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"fake-model-bytes")
            digest = hashlib.sha256(b"fake-model-bytes").hexdigest()
            classes = ["greeting", "made_up_intent"]
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest_for(classes, digest), output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                self.assertIsNone(ml_model_loader.load_model())

    def test_extreme_class_imbalance_manifest_is_rejected(self):
        classes = ["checkout", "greeting"]
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"fake-model-bytes")
            digest = hashlib.sha256(b"fake-model-bytes").hexdigest()
            manifest = manifest_for(classes, digest)
            manifest["metrics"]["class_imbalance_ratio"] = 21.0
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest, output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                self.assertIsNone(ml_model_loader.load_model())

    def test_manifest_class_count_must_match_class_list(self):
        classes = ["checkout", "greeting"]
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"fake-model-bytes")
            digest = hashlib.sha256(b"fake-model-bytes").hexdigest()
            manifest = manifest_for(classes, digest)
            manifest["trained_class_count"] = 1
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest, output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                self.assertIsNone(ml_model_loader.load_model())

    def test_low_quality_manifest_is_rejected(self):
        classes = ["checkout", "greeting"]
        with tempfile.TemporaryDirectory() as directory:
            artifact_path = os.path.join(directory, "assistant_intent_model.pkl")
            manifest_path = os.path.join(directory, "model_manifest.json")
            with open(artifact_path, "wb") as artifact:
                artifact.write(b"fake-model-bytes")
            digest = hashlib.sha256(b"fake-model-bytes").hexdigest()
            manifest = manifest_for(classes, digest)
            manifest["metrics"]["macro_f1"] = 0.2
            with open(manifest_path, "w", encoding="utf-8") as output:
                json.dump(manifest, output)
            with patch.object(ml_model_loader, "MODEL_PATH", artifact_path), \
                 patch.object(ml_model_loader, "MODEL_MANIFEST_PATH", manifest_path), \
                 patch("app.services.ml_model_loader.os.path.exists", return_value=True), \
                 patch("app.services.ml_model_loader.joblib.load", return_value=FakeModel(classes)):
                self.assertIsNone(ml_model_loader.load_model())


if __name__ == "__main__":
    unittest.main()
