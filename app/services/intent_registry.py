from app.intents.product_handler import ProductHandler
from app.intents.order_handler import OrderHandler
from app.intents.checkout_handler import CheckoutHandler
from app.intents.recommendation_handler import RecommendationHandler
from app.intents.greeting_handler import GreetingHandler
from app.intents.information_handler import InformationHandler
from app.intents.cart_handler import CartHandler
from app.intents.unknown_handler import UnknownHandler


INTENT_HANDLER_MAP = {
    "product": ProductHandler,
    "show_products": ProductHandler,
    "cheaper_product": ProductHandler,
    "costliest_product": ProductHandler,
    "product_category": ProductHandler,
    "product_detail": ProductHandler,
    "product_price": ProductHandler,
    "product_stock": ProductHandler,
    "product_compare": ProductHandler,
    "product_alternatives": ProductHandler,
    "product_advice": ProductHandler,
    "order": OrderHandler,
    "show_orders": OrderHandler,
    "track_order": OrderHandler,
    "order_status": OrderHandler,
    "payment_status": OrderHandler,
    "show_order_details": OrderHandler,
    "cancel_order": OrderHandler,
    "checkout": CheckoutHandler,
    "checkout_confirm": CheckoutHandler,
    "recommendation": RecommendationHandler,
    "recommend_product": RecommendationHandler,
    "add_to_cart": CartHandler,
    "view_cart": CartHandler,
    "calculate_cart_discount": CartHandler,
    "update_cart_quantity": CartHandler,
    "remove_from_cart": CartHandler,
    "login": GreetingHandler,
    "greeting": GreetingHandler,
    "assistant_identity": GreetingHandler,
    "assistant_about": GreetingHandler,
    "clarification": GreetingHandler,
    "weather": InformationHandler,
    "wikipedia": InformationHandler,
    "movie": InformationHandler,
    "book": InformationHandler,
    "synonym": InformationHandler,
    "meaning": InformationHandler,
    "news": InformationHandler,
    "joke": InformationHandler,
    "random_fact": InformationHandler,
    "quote": InformationHandler,
    "covid_stats": InformationHandler,
    "general_knowledge": InformationHandler,
    "unknown": UnknownHandler,
}


def get_intent_handler(intent):
    handler_class = INTENT_HANDLER_MAP.get(intent, UnknownHandler)
    return handler_class()
