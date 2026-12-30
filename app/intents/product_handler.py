import re

from app.intents.base_handler import BaseIntentHandler
from app.intents.product_detail_handler import handle_product_detail_request
from app.services.intent_service import detect_intent
from app.services.tool_router import handle_product_request


class ProductHandler(BaseIntentHandler):

    @staticmethod
    def _catalogue_product_rows(catalogue_reply: str) -> list[dict[str, str]]:
        products = []
        for line in (catalogue_reply or "").splitlines():
            match = re.match(
                r"^\s*-\s*(.+?)\s*\|\s*Price\s*:\s*([^|]+?)(?:\s*\|\s*Category\s*:\s*([^|]+))?(?:\s*\|.*)?$",
                line,
                re.IGNORECASE,
            )
            if not match:
                continue
            name = match.group(1).strip().strip("*").strip()
            price = match.group(2).strip()
            category = (match.group(3) or "").strip()
            if name:
                products.append({"name": name, "price": price, "category": category})
        return products

    @staticmethod
    def _detail_fields(product: dict[str, str]) -> dict[str, str]:
        fields = {
            "Price": product.get("price") or "Not listed",
            "Category": product.get("category") or "Not listed",
        }
        details = handle_product_detail_request(product["name"])
        if not details or details.lower().startswith("i couldn't find"):
            return fields

        allowed_labels = {
            "description", "processor", "ram", "memory", "storage", "graphics",
            "gpu", "display", "screen", "battery", "weight", "warranty",
            "available colors", "available colours", "total available stock",
        }
        for line in details.splitlines():
            if ":" not in line:
                continue
            label, value = line.split(":", 1)
            label = label.strip()
            if label.casefold() in allowed_labels and value.strip():
                fields[label] = value.strip()
        return fields

    def _compare_products(self, catalogue_reply: str) -> str:
        products = self._catalogue_product_rows(catalogue_reply)[:2]
        if len(products) < 2:
            if products:
                return (
                    f"I found {products[0]['name']} but no second matching product to compare "
                    "in the current catalogue. Tell me the other product name and I can compare them."
                )
            return catalogue_reply or "I couldn't find two matching products to compare."

        left = self._detail_fields(products[0])
        right = self._detail_fields(products[1])
        preferred_order = [
            "Price", "Category", "Description", "Processor", "RAM", "Memory",
            "Storage", "Graphics", "GPU", "Display", "Screen", "Battery",
            "Weight", "Warranty", "Available colors", "Available colours",
            "Total available stock",
        ]
        attributes = [
            label for label in preferred_order
            if label in left or label in right
        ]
        table_rows = [
            "| Attribute | " + products[0]["name"] + " | " + products[1]["name"] + " |",
            "|---|---|---|",
        ]
        for label in attributes:
            left_value = left.get(label, "Not listed in catalogue")
            right_value = right.get(label, "Not listed in catalogue")
            left_value = re.sub(r"\s+", " ", left_value).replace("|", "/")
            right_value = re.sub(r"\s+", " ", right_value).replace("|", "/")
            table_rows.append(f"| {label} | {left_value} | {right_value} |")
        return "Here's a catalogue-backed comparison. Missing specifications are marked as not listed:\n" + "\n".join(table_rows)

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
            return self._compare_products(catalogue_reply)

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
