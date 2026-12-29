import unittest
from unittest.mock import MagicMock, patch

from app.services.intent_service import detect_intent_with_source
from app.services.assistant_orchestrator import process_user_message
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
            "parcel 12345 current location please"
        )

        self.assertEqual(intent, "track_order")
        self.assertEqual(confidence, 0.88)
        self.assertEqual(version, "ml_five_intent_v1")
        self.assertEqual(source, "ml")

    @patch("app.services.intent_service.get_model")
    def test_weather_rule_is_preserved_when_no_dynamic_model_is_loaded(self, mock_get_model):
        mock_get_model.return_value = (None, "ml_five_intent_v1")
        result = detect_intent_with_source("weather in Hyderabad")

        self.assertEqual(result, ("weather", 0.94, "rule_v4", "rule"))
        mock_get_model.assert_called_once()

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

        with self.assertLogs("app.services.intent_service", level="INFO") as captured:
            result = detect_intent_with_source("show my cart")

        self.assertEqual(result, ("view_cart", 0.94, "rule_v4", "rule"))
        self.assertTrue(any("below confidence threshold" in line for line in captured.output))

    @patch("app.services.intent_service.get_model")
    def test_strong_cart_action_rule_overrides_conflicting_model_prediction(self, mock_get_model):
        model = FakeRuntimeModel(
            "view_cart",
            self.probability_row("view_cart", 0.95),
        )
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("add this product to my cart")

        self.assertEqual(result, ("add_to_cart", 0.96, "rule_v5", "rule"))

    @patch("app.services.intent_service.get_model")
    def test_explicit_natural_language_actions_override_conflicting_ml_predictions(self, mock_get_model):
        cases = {
            "I want to buy this product": ("add_to_cart", 0.96),
            "Display my recent purchases": ("show_orders", 0.96),
            "Can you tell me what I have purchased recently?": ("show_orders", 0.96),
            "What have I purchased recently?": ("show_orders", 0.96),
            "Show my purchase history": ("show_orders", 0.96),
            "Where is my latest package?": ("track_order", 0.97),
            "I don\x27t want this order anymore": ("cancel_order", 0.97),
        }
        for message, (expected_intent, expected_confidence) in cases.items():
            with self.subTest(message=message):
                model = FakeRuntimeModel(
                    "view_cart",
                    self.probability_row("view_cart", 0.99),
                )
                mock_get_model.return_value = (model, "ml_five_intent_v1")
                result = detect_intent_with_source(message)
                self.assertEqual(
                    result,
                    (expected_intent, expected_confidence, "rule_v5", "rule"),
                )

    def test_ml_cannot_invent_cart_add_or_order_cancellation_actions(self):
        for intent in ("add_to_cart", "cancel_order"):
            with self.subTest(intent=intent):
                model = FakeRuntimeModel(
                    intent,
                    self.probability_row(intent, 0.90),
                )
                with patch("app.services.intent_service.get_model", return_value=(model, "ml_five_intent_v1")):
                    result = detect_intent_with_source("shipment parcel 123 whereabouts")

                self.assertEqual(result, ("unknown", 0.0, "rule_v4", "rule"))

    @patch("app.services.intent_service.get_model")
    def test_prediction_exception_falls_back_without_breaking_chat(self, mock_get_model):
        model = FakeRuntimeModel(
            "track_order",
            self.probability_row("track_order", 0.90),
        )
        model.predict_proba = lambda values: (_ for _ in ()).throw(RuntimeError("test failure"))
        mock_get_model.return_value = (model, "ml_five_intent_v1")

        result = detect_intent_with_source("track my order")

        self.assertEqual(result, ("track_order", 0.97, "rule_v5", "rule"))


    @patch("app.services.assistant_orchestrator.get_chat_product_cards", return_value=([], []))
    @patch("app.services.assistant_orchestrator.get_intent_handler")
    @patch("app.services.assistant_orchestrator.resolve_followup", side_effect=lambda message, context: message)
    @patch("app.services.assistant_orchestrator.detect_intent_with_source")
    @patch("app.services.assistant_orchestrator.AssistantTrainingLog")
    @patch("app.services.assistant_orchestrator.ChatMessage")
    @patch("app.services.assistant_orchestrator.ChatSession")
    @patch("app.services.assistant_orchestrator.db")
    def test_orchestrator_routes_using_ml_and_returns_detection_metadata(
        self,
        mock_db,
        mock_chat_session,
        mock_chat_message,
        mock_training_log,
        mock_detect,
        mock_followup,
        mock_handler_factory,
        mock_product_cards,
    ):
        session = MagicMock(id=321, user_id=42, guest_owner_id=None, deleted_at=None, title=None)
        mock_chat_session.query.filter_by.return_value.first.return_value = session
        mock_chat_message.query.filter_by.return_value.order_by.return_value.limit.return_value.all.return_value = []
        mock_detect.return_value = ("track_order", 0.88, "ml_five_intent_v1", "ml")
        mock_handler_factory.return_value.handle.return_value = "Your order is being tracked."

        result = process_user_message(42, "parcel 12345 current location please")

        self.assertEqual(result["intent"], "track_order")
        self.assertEqual(result["confidence"], 0.88)
        self.assertEqual(result["model_version"], "ml_five_intent_v1")
        self.assertEqual(result["detection_source"], "ml")
        mock_handler_factory.assert_called_once_with("track_order")
        mock_handler_factory.return_value.handle.assert_called_once_with(
            user_id=42,
            message="parcel 12345 current location please",
        )
        mock_db.session.commit.assert_called()



if __name__ == "__main__":
    unittest.main()
