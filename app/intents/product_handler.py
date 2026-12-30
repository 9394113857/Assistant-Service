import re

from app.intents.base_handler import BaseIntentHandler
from app.intents.product_detail_handler import handle_product_detail_request
from app.services.intent_service import detect_intent
from app.services.tool_router import handle_product_request


class ProductHandler(BaseIntentHandler):

    def handle(self, user_id: int, message: str) -> str:
        intent, _, _ = detect_intent(message)
        normalized = (message or "").lower()

        if intent == "product_compare":
            if re.search(r"\b(?:it|this one|that one)\b", normalized):
                return (
                    "Which product are you referring to? Please name it and the other "
                    "product you would like me to compare."
                )
            if re.search(r"\bbetter\b", normalized) and not re.search(
                r"\b(and|versus|vs\.?|compared with|against)\b",
                normalized,
            ):
                return (
                    "I can help compare that product. Which other product would you like "
                    "to compare it with?"
                )
            # A request contrasting gaming and regular laptops should retrieve
            # the full laptop category, not apply the remembered gaming filter.
            if re.search(
                r"\bregular\s+laptops?\b|\bstandard\s+laptops?\b|\bnon[- ]gaming\s+laptops?\b",
                normalized,
            ):
                catalogue_reply = handle_product_request("show me laptops")
            else:
                catalogue_reply = handle_product_request(message)
            return (
                "Side-by-side product comparison is not available in chat yet. "
                "I can still show the relevant catalogue options so you can choose products to compare:\n"
                f"{catalogue_reply}"
            )

        if intent == "product_alternatives":
            excluded_match = re.search(
                r"\bexclude product\s*:\s*(.+?)(?:[.!?]|$)",
                message or "",
                re.IGNORECASE,
            )
            search_message = (
                (message or "")[:excluded_match.start()].strip()
                if excluded_match
                else message
            )
            catalogue_reply = handle_product_request(search_message)
            if excluded_match and catalogue_reply:
                excluded_name = excluded_match.group(1).strip().casefold()
                product_lines = [
                    line for line in catalogue_reply.splitlines()
                    if re.match(r"^\s*-\s*.+?\s*\|\s*Price\s*:", line)
                    and re.match(r"^\s*-\s*(.+?)\s*\|\s*Price\s*:", line).group(1).strip().casefold() != excluded_name
                ]
                if not product_lines:
                    return (
                        f"I couldn't find another matching product after excluding "
                        f"{excluded_match.group(1).strip()}. I won't repeat it as an alternative."
                    )
                heading = "Here are other matching catalogue options:\n"
                return heading + "\n".join(product_lines)
            if catalogue_reply:
                return (
                    "Here are the available catalogue options related to your request. "
                    "I’ll only label an item as an alternative when it is a distinct product:\n"
                    f"{catalogue_reply}"
                )
            return "I couldn't find another matching option in the current catalogue."

        if intent == "product_advice":
            # A concrete discovery request with a category and price limit is
            # still a public catalogue search, not an onboarding request.
            has_search_target = bool(re.search(
                r"\b(laptop|phone|mobile|smartphone|tablet|camera|tv|monitor|headphone|earbud)\b",
                normalized,
            ))
            has_price_limit = bool(re.search(
                r"\b(under|below|within|budget|up to|less than|maximum)\b",
                normalized,
            ))
            has_search_action = bool(re.search(r"\b(find|show|search|browse|list|get)\b", normalized))
            if has_search_target and has_price_limit and has_search_action:
                return handle_product_request(message)

            product_match = re.search(
                r"\b(?:choosing|buying|considering)\s+(?:the\s+)?(.+?)(?:[?.!]|$)",
                message or "",
                re.IGNORECASE,
            )
            product_name = product_match.group(1).strip() if product_match else None
            subject = f"Before choosing {product_name}, " if product_name else "Before choosing a laptop, "
            return (
                subject
                + "check the processor and graphics performance, RAM capacity, SSD storage, "
                "display quality, cooling, battery life, warranty, and upgrade options. "
                "For gaming, give particular attention to the dedicated GPU, cooling, and display refresh rate. "
                "I can confirm specific specifications only when they are present in the product catalogue."
            )

        if intent in {"product_detail", "product_price", "product_stock"}:
            if re.search(
                r"\b(?:it|this one|that one|this product|that product|this laptop|that laptop)\b",
                normalized,
            ):
                return "Which product are you referring to? Please mention its name so I can check the correct details."
            # The detail endpoint includes catalogue description, variants and
            # per-variant stock, so it is the source for colour and availability
            # questions as well as ordinary specification/price questions.
            details = handle_product_detail_request(message)
            requested_fields = (
                ("storage", "Storage"),
                ("ram", "RAM"),
                ("memory", "Memory"),
                ("processor", "Processor"),
                ("graphics", "Graphics"),
                ("gpu", "GPU"),
                ("display", "Display"),
                ("battery", "Battery"),
                ("weight", "Weight"),
            )
            for keyword, label in requested_fields:
                if keyword in normalized and not re.search(
                    r"(?im)^" + re.escape(label) + r"\s*:",
                    details,
                ) and not details.lower().startswith("i couldn't find"):
                    details += f"\n{label} information is not provided in the current product catalogue."
            return details

        try:
            response = handle_product_request(message=message)
            if not response:
                return "Sorry, I couldn't find any products right now."
            return response
        except Exception:
            return "Product service is temporarily unavailable. Please try again later."
