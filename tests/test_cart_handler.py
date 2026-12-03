import unittest
from unittest.mock import Mock, patch

from flask import Flask

from app.intents.cart_handler import CartHandler


class CartHandlerTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.catalogue = [
            {
                "id": 21,
                "name": "Item-21",
                "price": 21000,
                "variants": [
                    {"variant_id": 211, "color": "Black", "stock": 10},
                    {"variant_id": 212, "color": "White", "stock": 10},
                ],
            },
            {
                "id": 10,
                "name": "Gaming Laptop Pro",
                "price": 75000,
                "variants": [
                    {"variant_id": 101, "color": "Silver", "stock": 5},
                ],
            },
        ]

    @patch("app.intents.cart_handler.requests.post")
    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.cart_handler.PRODUCT_SERVICE_URL", "https://products.example.com/list")
    def test_add_to_cart_resolves_product_variant_and_forwards_jwt(
        self, mock_get, mock_post
    ):
        catalogue_response = Mock()
        catalogue_response.json.return_value = self.catalogue
        catalogue_response.raise_for_status.return_value = None
        mock_get.return_value = catalogue_response
        cart_response = Mock(status_code=201)
        mock_post.return_value = cart_response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(
                user_id=7,
                message="Add 2 units of Item-21 in black to my cart",
            )

        self.assertIn("Added 2", result)
        self.assertEqual(mock_post.call_args.kwargs["headers"]["Authorization"], "Bearer test-access-token")
        self.assertEqual(
            mock_post.call_args.kwargs["json"],
            {
                "product_id": 21,
                "variant_id": 211,
                "name": "Item-21",
                "color": "Black",
                "price": 21000,
                "quantity": 2,
            },
        )

    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.cart_handler.PRODUCT_SERVICE_URL", "https://products.example.com/list")
    def test_multiple_variants_require_customer_color_choice(self, mock_get):
        response = Mock()
        response.json.return_value = self.catalogue
        response.raise_for_status.return_value = None
        mock_get.return_value = response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(7, "Add Item-21 to my cart")

        self.assertIn("Which color", result)
        self.assertIn("Black, White", result)

    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.cart_handler.PRODUCT_SERVICE_URL", "https://products.example.com/list")
    def test_quantity_cannot_exceed_available_variant_stock(self, mock_get):
        response = Mock()
        response.json.return_value = self.catalogue
        response.raise_for_status.return_value = None
        mock_get.return_value = response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(
                7, "Add 11 units of Item-21 in Black to my cart"
            )

        self.assertIn("Only 10 unit(s)", result)

    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    def test_view_cart_formats_items_and_forwards_jwt(self, mock_get):
        response = Mock(status_code=200)
        response.json.return_value = [
            {
                "name": "Gaming Laptop Pro",
                "color": "Silver",
                "quantity": 1,
                "price": 75000,
            }
        ]
        mock_get.return_value = response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(7, "How many items are in my cart?")

        self.assertIn("Gaming Laptop Pro (Silver)", result)
        self.assertIn("Cart total: ₹75,000", result)
        self.assertEqual(mock_get.call_args.kwargs["headers"]["Authorization"], "Bearer test-access-token")

    @patch("app.intents.cart_handler.requests.patch")
    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    def test_chatbot_updates_quantity_using_cart_item_id(self, mock_get, mock_patch):
        cart_response = Mock(status_code=200)
        cart_response.json.return_value = [
            {
                "cart_item_id": 501,
                "product_id": 10,
                "variant_id": 101,
                "name": "Gaming Laptop Pro",
                "color": "Silver",
                "price": 75000,
                "quantity": 2,
            }
        ]
        mock_get.return_value = cart_response
        update_response = Mock(status_code=200)
        update_response.json.return_value = {"item": {"quantity": 3}}
        mock_patch.return_value = update_response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(
                7, "Increase Gaming Laptop Pro quantity to 3 in my cart"
            )

        self.assertIn("quantity to 3", result)
        self.assertEqual(mock_patch.call_args.args[0], "https://cart.example.com/api/cart/501")
        self.assertEqual(mock_patch.call_args.kwargs["json"], {"quantity": 3})
        self.assertEqual(
            mock_patch.call_args.kwargs["headers"]["Authorization"],
            "Bearer test-access-token",
        )

    @patch("app.intents.cart_handler.requests.delete")
    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    def test_chatbot_removes_item_from_shared_cart(self, mock_get, mock_delete):
        cart_response = Mock(status_code=200)
        cart_response.json.return_value = [
            {
                "cart_item_id": 501,
                "product_id": 10,
                "variant_id": 101,
                "name": "Gaming Laptop Pro",
                "color": "Silver",
                "price": 75000,
                "quantity": 2,
            }
        ]
        mock_get.return_value = cart_response
        mock_delete.return_value = Mock(status_code=200)

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(
                7, "Remove Gaming Laptop Pro from my cart"
            )

        self.assertIn("Removed Gaming Laptop Pro", result)
        self.assertEqual(mock_delete.call_args.args[0], "https://cart.example.com/api/cart/501")

    @patch("app.intents.cart_handler.requests.post")
    @patch("app.intents.cart_handler.requests.patch")
    @patch("app.intents.cart_handler.requests.delete")
    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    def test_percentage_discount_is_temporary_and_does_not_mutate_cart(
        self, mock_get, mock_delete, mock_patch, mock_post
    ):
        response = Mock(status_code=200)
        response.json.return_value = [
            {"name": "Gaming Laptop Pro", "color": "Silver", "quantity": 2, "price": 75000}
        ]
        mock_get.return_value = response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(7, "Calculate 10% discount on my cart")

        self.assertIn("Current cart subtotal: ₹150,000", result)
        self.assertIn("Estimated savings: ₹15,000", result)
        self.assertIn("Estimated payable: ₹135,000", result)
        self.assertIn("cart and checkout prices are unchanged", result)
        mock_get.assert_called_once()
        mock_post.assert_not_called()
        mock_patch.assert_not_called()
        mock_delete.assert_not_called()

    @patch("app.intents.cart_handler.requests.get")
    @patch("app.intents.cart_handler.CART_SERVICE_URL", "https://cart.example.com")
    def test_fixed_discount_is_capped_at_cart_subtotal(self, mock_get):
        response = Mock(status_code=200)
        response.json.return_value = [
            {"name": "Item", "quantity": 1, "price": 2000}
        ]
        mock_get.return_value = response

        with self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        ):
            result = CartHandler().handle(7, "What if I get ₹5,000 off my cart?")

        self.assertIn("Estimated savings: ₹2,000", result)
        self.assertIn("Estimated payable: ₹0", result)

    def test_guest_cannot_access_cart_handler(self):
        with self.app.test_request_context("/api/assistant/chat"):
            result = CartHandler().handle(None, "Show my cart")

        self.assertIn("Please log in", result)


if __name__ == "__main__":
    unittest.main()
