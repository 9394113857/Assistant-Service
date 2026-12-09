import unittest
from unittest.mock import patch

from app.services.intent_service import detect_intent_with_source
from app.services.ml_intent_scope import INITIAL_ML_INTENTS


class FakeRuntimeModel:
    def __init__(self, prediction, probabilities):
        self.classes_ = list(INITIAL_ML_INTENTS)
        self.prediction = prediction
        self.probabilities = probabilities
        self.predict_calls = 0
        self.predict_proba_calls = 0

    def predict(self, values):
        self.predict_calls += 1
        return [self.prediction]

    def predict_proba(self, values):
        self.predict_proba_calls += 1
        return [self.probabilities]


class RuntimeMLIntentTests(unittest.TestCase):
    def probability_row(self, intent, confidence):
        remaining = (1.0 - confidence) / (len(INITIAL_ML_INTENTS) - 1)
        return [confidence if label == intent else remaining for label in INITIAL_ML_INTENTS]

    @patch("app.services.intent_service.get_model")
    def test_valid_model_predicts_five_class_intent_and_reports_ml_source(self, mock_get_model):
        model = FakeRuntimeModel(
            "add_to_cart",
            self.probability_row("add_to_cart", 0.91),
        )
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("Could you put this in my cart?")

        self.assertEqual(result, ("add_to_cart", 0.91, "ml_five_intent_v1", "ml"))
        self.assertEqual(model.predict_calls, 1)
        self.assertEqual(model.predict_proba_calls, 1)

    @patch("app.services.intent_service.get_model")
    def test_model_can_detect_intent_when_rules_return_unknown(self, mock_get_model):
        model = FakeRuntimeModel(
            "track_order",
            self.probability_row("track_order", 0.88),
        )
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        intent, confidence, version, source = detect_intent_with_source(
            "Where is shipment number 12345 right now?"
        )

        self.assertEqual(intent, "track_order")
        self.assertEqual(confidence, 0.88)
        self.assertEqual(version, "ml_five_intent_v1")
        self.assertEqual(source, "ml")

    @patch("app.services.intent_service.get_model")
    def test_non_ml_rule_intents_are_preserved_without_calling_model(self, mock_get_model):
        result = detect_intent_with_source("weather in Hyderabad")

        self.assertEqual(result, ("weather", 0.94, "rule_v4", "rule"))
        mock_get_model.assert_not_called()

    @patch("app.services.intent_service.get_model")
    def test_missing_model_uses_existing_rule_fallback(self, mock_get_model):
        mock_get_model.return_value = (None, "ml_five_intent_v1")

        result = detect_intent_with_source("show my cart")

        self.assertEqual(result, ("view_cart", 0.94, "rule_v4", "rule"))

    @patch("app.services.intent_service.get_model")
    def test_low_confidence_model_prediction_uses_existing_rule_fallback(self, mock_get_model):
        model = FakeRuntimeModel(
            "view_cart",
            self.probability_row("view_cart", 0.42),
        )
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("show my cart")

        self.assertEqual(result, ("view_cart", 0.94, "rule_v4", "rule"))

    @patch("app.services.intent_service.get_model")
    def test_strong_cart_action_rule_overrides_conflicting_model_prediction(self, mock_get_model):
        model = FakeRuntimeModel(
            "view_cart",
            self.probability_row("view_cart", 0.95),
        )
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("add this product to my cart")

        self.assertEqual(result, ("add_to_cart", 0.96, "rule_v4", "rule"))

    @patch("app.services.intent_service.get_model")
    def test_prediction_exception_falls_back_without_breaking_chat(self, mock_get_model):
        model = FakeRuntimeModel(
            "track_order",
            self.probability_row("track_order", 0.90),
        )
        model.predict_proba = lambda values: (_ for _ in ()).throw(RuntimeError("test failure"))
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("track my order")

        self.assertEqual(result, ("track_order", 0.92, "rule_v4", "rule"))


if __name__ == "__main__":
    unittest.main()
