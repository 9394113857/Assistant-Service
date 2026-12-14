import unittest
from unittest.mock import patch

from app.services.intent_registry import INTENT_HANDLER_MAP
from app.services.intent_service import detect_intent_with_source
from app.services.ml_intent_scope import SUPPORTED_REVIEW_INTENTS


class FakeModel:
    def __init__(self, classes, prediction, probabilities):
        self.classes_ = classes
        self.prediction = prediction
        self.probabilities = probabilities

    def predict(self, messages):
        return [self.prediction]

    def predict_proba(self, messages):
        return [self.probabilities]


class DynamicMLIntentRoutingTests(unittest.TestCase):
    def test_every_reviewable_intent_has_an_application_handler(self):
        self.assertTrue(set(SUPPORTED_REVIEW_INTENTS).issubset(set(INTENT_HANDLER_MAP)))

    def test_model_can_classify_unknown_message_into_dynamic_registered_class(self):
        model = FakeModel(["checkout", "greeting"], "greeting", [0.05, 0.95])
        with patch("app.services.intent_service.get_model", return_value=(model, "model-0001")):
            result = detect_intent_with_source("blorptastic phrase")
        self.assertEqual(result, ("greeting", 0.95, "model-0001", "ml"))

    def test_model_cannot_initiate_checkout_or_checkout_confirmation(self):
        for intent in ("add_to_cart", "cancel_order", "checkout", "checkout_confirm"):
            classes = [intent, "greeting"] if intent != "greeting" else ["checkout", intent]
            probabilities = [0.95, 0.05]
            model = FakeModel(classes, intent, probabilities)
            with self.subTest(intent=intent):
                with patch("app.services.intent_service.get_model", return_value=(model, "model-0002")):
                    result = detect_intent_with_source("blorptastic phrase")
                self.assertEqual(result[3], "rule")
                self.assertEqual(result[0], "unknown")

    def test_existing_rule_intent_outside_model_class_list_remains_rule_owned(self):
        model = FakeModel(["checkout", "view_cart"], "view_cart", [0.1, 0.9])
        with patch("app.services.intent_service.get_model", return_value=(model, "model-0003")):
            result = detect_intent_with_source("hello there")
        self.assertEqual(result[0], "greeting")
        self.assertEqual(result[3], "rule")

    def test_unregistered_model_class_is_rejected_and_rules_fallback(self):
        model = FakeModel(["greeting", "made_up_intent"], "greeting", [0.1, 0.9])
        with patch("app.services.intent_service.get_model", return_value=(model, "model-0004")):
            result = detect_intent_with_source("blorptastic phrase")
        self.assertEqual(result[0], "unknown")
        self.assertEqual(result[3], "rule")


if __name__ == "__main__":
    unittest.main()
