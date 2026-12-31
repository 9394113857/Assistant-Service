import unittest
import requests
from unittest.mock import patch

from app.services.assistant_orchestrator import LOGIN_REQUIRED_INTENTS, guest_login_message
from app.services.intent_service import detect_intent
from app.services.public_information_service import get_general_knowledge
from app.services.followup_resolver import resolve_followup
from app.services.public_information_service import _query_after_command


class IntentServiceTests(unittest.TestCase):
    def test_reference_bot_commands_are_recognized(self):
        cases = {
            "good morning": "greeting",
            "who are you": "assistant_identity",
            "about": "assistant_about",
            "weather in Hyderabad": "weather",
            "wiki Python": "wikipedia",
            "movie Interstellar": "movie",
            "book Atomic Habits": "book",
            "synonym happy": "synonym",
            "meaning resilience": "meaning",
            "news": "news",
            "joke": "joke",
            "fact": "random_fact",
            "quote": "quote",
            "coronastats": "covid_stats",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                intent, confidence, version = detect_intent(message)
                self.assertEqual(intent, expected)
                self.assertGreaterEqual(confidence, 0.60)
                self.assertEqual(version, "rule_v4")

    def test_explicit_login_commands_are_recognized(self):
        cases = (
            "login",
            "Login now",
            "please log in",
            "I want to login",
            "I need to sign in",
            "show login",
        )
        for message in cases:
            with self.subTest(message=message):
                intent, confidence, version = detect_intent(message)
                self.assertEqual(intent, "login")
                self.assertGreaterEqual(confidence, 0.95)
                self.assertEqual(version, "rule_v10")

    def test_ecommerce_intents_keep_public_search_separate_from_private_actions(self):
        cases = {
            "show products": "show_products",
            "cheaper products": "cheaper_product",
            "what is your cheapest product": "cheaper_product",
            "find products below ₹20,000": "cheaper_product",
            "show laptops": "product_category",
            "do you have any smartphones": "product_category",
            "show me headphones": "product_category",
            "Hi! My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000. Show me matching products with their prices and Add to Cart options.": "cheaper_product",
            "Show me gaming laptops within my ₹60,000 budget with Add to Cart buttons.": "cheaper_product",
            "Search the live product catalogue for all gaming laptops with Add to Cart controls.": "product_category",
            "i am looking for an affordable laptop for programming": "product_advice",
            "i need a budget laptop": "cheaper_product",
            "suggest good phones": "recommend_product",
            "show my orders": "show_orders",
            "display my recent purchases": "show_orders",
            "recommend products based on my past purchases": "recommendation",
            "track my order": "track_order",
            "where is my latest package?": "track_order",
            "check delivery status of my order": "track_order",
            "cancel my recent order": "cancel_order",
            "i don\x27t want this order anymore": "cancel_order",
            "i want to buy this product": "add_to_cart",
            "recommend products for me": "recommend_product",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_cart_mutation_phrases_take_precedence_over_view_cart(self):
        cases = {
            "Increase Gaming Laptop Pro quantity to 3 in my cart": "update_cart_quantity",
            "decrease quantity by 1 in my basket": "update_cart_quantity",
            "set my cart quantity to 2": "update_cart_quantity",
            "remove Gaming Laptop Pro from my cart": "remove_from_cart",
            "delete an item from my basket": "remove_from_cart",
            "show my cart": "view_cart",
            "Show me Gaming Laptop Pro and display its Add to Cart button": "add_to_cart",
            "calculate 10% discount on my cart": "calculate_cart_discount",
            "what if I get ₹5,000 off my cart": "calculate_cart_discount",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_product_price_ranking_and_budget_intents_are_recognized(self):
        cases = {
            "What is your costliest product?": "costliest_product",
            "Show me the most expensive smartphone": "costliest_product",
            "What is your cheapest product?": "cheaper_product",
            "Show smartphones under ₹30,000": "cheaper_product",
            "Show laptops between ₹40,000 and ₹80,000": "cheaper_product",
            "Show phones above 20k": "cheaper_product",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_product_advice_and_price_filtering_have_distinct_intents(self):
        cases = {
            "I need a laptop for programming": "product_advice",
            "Find an affordable laptop for programming": "product_advice",
            "Recommend a phone for gaming": "recommend_product",
            "I need a budget laptop": "cheaper_product",
            "Show laptops under ₹50,000": "cheaper_product",
            "Find the cheapest smartphone": "cheaper_product",
            "Suggest good phones": "recommend_product",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_identity_about_and_weather_phrasing_are_recognized(self):
        cases = {
            "Who built you?": "assistant_identity",
            "Tell me about your capabilities": "assistant_about",
            "What services and features are available in this AI assistant?": "assistant_about",
            "Is it hot in Hyderabad today?": "weather",
            "Is it raining in Hyderabad?": "weather",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_general_knowledge_questions_are_recognized(self):
        self.assertEqual(
            detect_intent("What is the capital of Japan?")[0],
            "general_knowledge",
        )

    def test_real_chat_messages_route_to_specific_intents(self):
        cases = {
            "What can you help me with?": "assistant_about",
            "I am looking for some information about your services.": "assistant_about",
            "Which products are available in stock?": "product_stock",
            "Show me the details of the first product.": "product_detail",
            "What is the price of this product?": "product_price",
            "Do you have any alternative products?": "product_alternatives",
            "I want to add a product to my cart.": "add_to_cart",
            "Show me my cart items.": "view_cart",
            "How many items are in my cart?": "view_cart",
            "I need help choosing a suitable product.": "product_advice",
            "I need a laptop for programming and office work.": "product_advice",
            "Can you explain the difference between these two products?": "product_compare",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected)

    def test_deictic_or_gibberish_questions_do_not_trigger_general_search(self):
        self.assertEqual(detect_intent("asdfghjkl what is this")[0], "unknown")
        self.assertEqual(detect_intent("what is this?")[0], "unknown")

    @patch("app.services.public_information_service._get_json")
    def test_capital_question_uses_rest_countries_primary_provider(self, mock_get_json):
        mock_get_json.return_value = [
            {"name": {"common": "Canada", "official": "Canada"}, "capital": ["Ottawa"]}
        ]
        response = get_general_knowledge("What is the capital of Canada?")
        self.assertIn("The capital of Canada is Ottawa.", response)
        self.assertIn("https://restcountries.com/", response)
        self.assertEqual(mock_get_json.call_count, 1)

    @patch("app.services.public_information_service._get_json")
    def test_india_capital_is_new_delhi(self, mock_get_json):
        mock_get_json.return_value = [
            {"name": {"common": "India", "official": "Republic of India"},
             "capital": ["New Delhi"]}
        ]
        response = get_general_knowledge("What is the capital of India?")
        self.assertIn("The capital of India is New Delhi.", response)
        mock_get_json.assert_not_called()

    @patch("app.services.public_information_service._get_json")
    def test_capital_lookup_falls_back_to_wikidata(self, mock_get_json):
        mock_get_json.side_effect = [
            requests.ConnectionError("primary provider unavailable"),
            {
                "search": [
                    {"id": "Q16", "label": "Canada", "description": "country in North America"}
                ]
            },
            {
                "entities": {
                    "Q16": {
                        "claims": {
                            "P36": [
                                {"mainsnak": {"datavalue": {"value": {"id": "Q1490"}}}}
                            ]
                        }
                    }
                }
            },
            {"entities": {"Q1490": {"labels": {"en": {"value": "Ottawa"}}}}},
        ]
        response = get_general_knowledge("What is the capital of Canada?")
        self.assertIn("The capital of Canada is Ottawa.", response)

    @patch("app.services.public_information_service._get_json")
    def test_common_country_capitals_are_deterministic_without_external_requests(self, mock_get_json):
        cases = {
            "Japan": "Tokyo",
            "India": "New Delhi",
            "France": "Paris",
            "Australia": "Canberra",
            "Germany": "Berlin",
            "the United States": "Washington, D.C.",
        }
        for country, capital in cases.items():
            with self.subTest(country=country):
                response = get_general_knowledge(f"What is the capital of {country}?")
                self.assertIn(f"The capital of {country} is {capital}.", response)
        mock_get_json.assert_not_called()

    def test_public_product_intents_do_not_require_login(self):
        self.assertNotIn("product_category", LOGIN_REQUIRED_INTENTS)
        self.assertNotIn("cheaper_product", LOGIN_REQUIRED_INTENTS)
        self.assertNotIn("recommend_product", LOGIN_REQUIRED_INTENTS)
        self.assertIn("recommendation", LOGIN_REQUIRED_INTENTS)
        self.assertIn("show_orders", LOGIN_REQUIRED_INTENTS)
        self.assertIn("add_to_cart", LOGIN_REQUIRED_INTENTS)
        self.assertIn("view_cart", LOGIN_REQUIRED_INTENTS)

    def test_guest_cart_actions_return_specific_login_prompts(self):
        self.assertEqual(
            guest_login_message("add_to_cart"),
            "Please log in to add products to your cart.",
        )
        self.assertEqual(
            guest_login_message("view_cart"),
            "Please log in to view your cart.",
        )
        self.assertIsNone(guest_login_message("show_products"))

    def test_natural_language_greetings_and_about_are_recognized(self):
        self.assertEqual(detect_intent("hello bro")[0], "greeting")
        self.assertEqual(detect_intent("what can you do?")[0], "assistant_about")
        self.assertEqual(detect_intent("help me with something else")[0], "assistant_about")
        self.assertEqual(detect_intent("Can you explain that in simpler words?")[0], "clarification")

    def test_information_query_extraction_supports_natural_language(self):
        self.assertEqual(
            _query_after_command("Can you tell me the weather in Hyderabad?", ("weather",)),
            "Hyderabad",
        )
        self.assertEqual(
            _query_after_command("What is the meaning of resilience?", ("meaning",)),
            "resilience",
        )

    def test_followup_does_not_match_one_inside_smartphones_or_headphones(self):
        history = [
            "user: Show me all products",
            "assistant: Here are the products I found for you.",
        ]
        self.assertEqual(
            resolve_followup("Do you have any smartphones?", history),
            "Do you have any smartphones?",
        )
        self.assertEqual(
            resolve_followup("Show me headphones", history),
            "Show me headphones",
        )

    def test_followup_resolves_ordinal_product_reference_from_assistant_list(self):
        history = [
            "user: Show me all products",
            "assistant: Here are the products I found for you.\n- Gaming Laptop Pro — ₹75,000 · Electronics\n- Laptop — ₹55,000",
        ]
        self.assertEqual(
            resolve_followup("Show me the details of the first product.", history),
            "Show me the details of Gaming Laptop Pro.",
        )

    def test_followup_resolves_this_product_from_assistant_list(self):
        history = [
            "assistant: Here are the products I found for you.\n- Gaming Laptop Pro | Price: ₹75,000",
        ]
        self.assertEqual(
            resolve_followup("What is the price of this product?", history),
            "What is the price of Gaming Laptop Pro?",
        )

    def test_followup_only_uses_user_messages_as_context(self):
        history = [
            "user: Show me all products",
            "assistant: Here are the products I found for you.",
        ]
        self.assertEqual(
            resolve_followup("Can you show another one?", history),
            "recommend product",
        )

    def test_hi_is_not_matched_inside_another_word(self):
        self.assertEqual(detect_intent("which laptop is best")[0], "product_category")

    def test_empty_and_unknown_messages(self):
        self.assertEqual(detect_intent("")[0], "unknown")
        self.assertEqual(detect_intent("ff")[0], "unknown")




    def test_short_order_phrases_open_order_centre(self):
        for message in ("orders", "order", "my orders", "my order", "recent orders", "recent order"):
            with self.subTest(message=message):
                intent, _, _ = detect_intent(message)
                self.assertEqual(intent, "show_orders")

    def test_order_status_filters_open_order_centre(self):
        cases = {
            "show my placed orders": "show_orders",
            "cancelled orders": "show_orders",
            "show my shipped orders": "show_orders",
            "show my delivered orders": "show_orders",
            "show my processing orders": "show_orders",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                intent, _, _ = detect_intent(message)
                self.assertEqual(intent, expected)

    def test_short_cancel_and_shipping_phrases_are_recognized(self):
        self.assertEqual(detect_intent("cancel")[0], "cancel_order")
        self.assertEqual(detect_intent("shipping")[0], "track_order")


if __name__ == "__main__":
    unittest.main()