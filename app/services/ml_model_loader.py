import hashlib
import json
import os
import re

import joblib

from app.services.ml_intent_scope import (
    LEGACY_ML_INTENTS,
    get_model_classes,
    model_matches_supported_scope,
)

MODEL_PATH = os.path.join(os.getcwd(), "models", "assistant_intent_model.pkl")
MODEL_MANIFEST_PATH = os.path.join(os.getcwd(), "models", "model_manifest.json")

model = None
model_version = "ml_five_intent_v1"


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_dynamic_manifest(candidate, manifest_path):
    """Validate manifest provenance, class contract, quality gates, and bytes."""
    with open(manifest_path, encoding="utf-8") as source:
        manifest = json.load(source)

    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported model manifest schema version.")

    candidate_id = str(manifest.get("model_id", ""))
    if not re.fullmatch(r"model-[0-9]{4,}", candidate_id):
        raise ValueError("Model identity is missing or invalid.")

    classes = manifest.get("classes")
    if not isinstance(classes, list) or len(classes) < 2:
        raise ValueError("Manifest must contain at least two model classes.")
    manifest_classes = [str(value) for value in classes]
    if len(manifest_classes) != len(set(manifest_classes)):
        raise ValueError("Manifest contains duplicate classes.")
    if int(manifest.get("trained_class_count", -1)) != len(manifest_classes):
        raise ValueError("Manifest trained class count does not match its class list.")
    if not model_matches_supported_scope(candidate):
        raise ValueError("Artifact classes are outside the trusted intent registry.")
    artifact_classes = list(get_model_classes(candidate) or ())
    if set(manifest_classes) != set(artifact_classes):
        raise ValueError("Manifest classes do not match the serialized model.")

    counts = manifest.get("class_counts")
    if not isinstance(counts, dict):
        raise ValueError("Per-class reviewed example counts are missing.")
    for intent in manifest_classes:
        if int(counts.get(intent, 0)) < 10:
            raise ValueError(f"Class {intent} does not meet the reviewed-data minimum.")

    metrics = manifest.get("metrics")
    if not isinstance(metrics, dict):
        raise ValueError("Model evaluation metrics are missing.")
    if float(metrics.get("accuracy", -1)) < 0.70:
        raise ValueError("Model accuracy is below the promotion threshold.")
    if float(metrics.get("macro_f1", -1)) < 0.60:
        raise ValueError("Model macro F1 is below the promotion threshold.")
    imbalance = float(metrics.get("class_imbalance_ratio", -1))
    if not 1.0 <= imbalance <= 20.0:
        raise ValueError("Model class balance ratio is outside the promotion threshold.")
    per_class = metrics.get("per_class")
    if not isinstance(per_class, dict):
        raise ValueError("Per-class evaluation metrics are missing.")
    for intent in manifest_classes:
        if float(per_class.get(intent, {}).get("recall", -1)) < 0.50:
            raise ValueError(f"Class {intent} is below the per-class recall threshold.")

    artifact = manifest.get("artifact")
    if not isinstance(artifact, dict) or artifact.get("path") != "models/assistant_intent_model.pkl":
        raise ValueError("Manifest artifact path is invalid.")
    expected_hash = str(artifact.get("sha256", ""))
    if not re.fullmatch(r"[a-f0-9]{64}", expected_hash):
        raise ValueError("Manifest artifact SHA-256 is missing or invalid.")
    if _sha256_file(MODEL_PATH) != expected_hash:
        raise ValueError("Model artifact SHA-256 does not match the manifest.")

    for field in ("trained_at_utc", "training_run_id", "training_repository", "training_commit"):
        if not manifest.get(field):
            raise ValueError(f"Model provenance field {field} is missing.")
    if manifest.get("training_repository") != "9394113857/assistant-ml-pipeline":
        raise ValueError("Model artifact was not produced by the trusted assistant-ml-pipeline repository.")
    if not re.fullmatch(r"[a-f0-9]{40}", str(manifest.get("training_commit", ""))):
        raise ValueError("Training source commit is not a full Git commit SHA.")

    return candidate_id


def load_model():
    """Load a compatible model; every failure safely retains rule-based routing."""
    global model, model_version
    model = None
    model_version = "ml_five_intent_v1"

    if not os.path.exists(MODEL_PATH):
        print("⚠ ML model not found. Falling back to rule-based intent detection.")
        return None

    try:
        candidate = joblib.load(MODEL_PATH)
        if os.path.exists(MODEL_MANIFEST_PATH):
            candidate_version = _validate_dynamic_manifest(candidate, MODEL_MANIFEST_PATH)
            model = candidate
            model_version = candidate_version
            print(
                f"✅ Dynamic ML model {model_version} loaded with "
                f"{len(get_model_classes(candidate) or ())} registered classes."
            )
            return model

        # Backward compatibility for the currently deployed five-class artifact.
        classes = get_model_classes(candidate)
        if not classes or set(classes) != LEGACY_ML_INTENTS:
            print(
                "⚠ Legacy model rejected: no dynamic manifest exists and its "
                "classes do not match the previous five-class contract."
            )
            return None

        model = candidate
        print("✅ Legacy five-class ML model loaded; rule-based fallback remains active.")
        return model
    except Exception as exc:
        model = None
        model_version = "ml_five_intent_v1"
        print(
            "⚠ ML model failed compatibility or integrity validation "
            f"({type(exc).__name__}: {exc}). Falling back to rule-based detection."
        )
        return None


def get_model():
    return model, model_version
