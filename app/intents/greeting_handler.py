import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import request

from app.intents.base_handler import BaseIntentHandler

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "https://backend-auth-service-ks6f.onrender.com").rstrip("/")


def _india_greeting(now=None):
    current = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    hour = current.hour
    if 5 <= hour < 12:
        return "Good morning ☀️"
    if 12 <= hour < 16:
        return "Good afternoon 🌤"
    if 16 <= hour < 21:
        return "Good evening 🌆"
    return "Good night 🌙"


def _customer_name():
    token = request.headers.get("Authorization")
    if not token:
        return None
    try:
        response = requests.get(f"{AUTH_SERVICE_URL}/api/v1/auth/profile", headers={"Authorization": token}, timeout=3)
        if response.status_code != 200:
            return None
        profile = response.json()
        if not isinstance(profile, dict) or str(profile.get("role") or "user").lower() != "user":
            return None
        return str(profile.get("display_name") or "").strip() or None
    except (requests.RequestException, ValueError, TypeError):
        return None


class GreetingHandler(BaseIntentHandler):
    def handle(self, user_id: int, message: str) -> str:
        msg = (message or "").lower().strip()
        time_greeting = _india_greeting()
        customer_name = _customer_name() if user_id is not None else None
        greeting_name = f", {customer_name}" if customer_name else ""

        if any(word in msg for word in ("hi", "hello", "hey", "hii", "heyy")):
            return f"{time_greeting}{greeting_name}! 👋 How can I assist you today?"

        if any(phrase in msg for phrase in ("who made you", "who built you", "who created you", "who developed you")):
            return "I was created by Raghunadh Barlapudi. ❤️"

        if "who are you" in msg or "your name" in msg:
            return "I'm your AI Assistant 🤖, built to help with products, orders, recommendations, and general information."

        if "simpler words" in msg or "simpler terms" in msg or "explain that" in msg:
            return "Of course! Which part would you like me to explain more simply?"

        if "something else" in msg or "start over" in msg:
            return "Of course! What would you like to explore next?"

        if (
            msg in {"about", "#about", "help", "#help", "features"}
            or "what can you do" in msg
            or "what can you help" in msg
            or "how can you help" in msg
            or "what services do you offer" in msg
            or "what services and features" in msg
            or "tell me about your capabilities" in msg
            or "what capabilities are available" in msg
            or "information about your services" in msg
            or "tell me about your services" in msg
            or "what do you offer" in msg
        ):
            return (
                "I'm your AI Assistant. I can help you browse products, check "
                "catalogue prices, access your orders when you're logged in, "
                "and provide recommendations. I can also look up weather, news, "
                "books, movies, word meanings, synonyms, Wikipedia summaries, "
                "jokes, facts, and quotes. Some commerce actions, including cart "
                "updates and live stock checks, are not yet available in chat."
            )

        if "how are you" in msg:
            return "I'm functioning perfectly! 🚀 How can I help you today?"
        if any(word in msg for word in ("thank you", "thanks", "thx")):
            return "You're welcome! 😊 Let me know if you need anything else."
        if "good night" in msg:
            return f"{time_greeting}{greeting_name}! Feel free to reach out anytime."
        if "good morning" in msg:
            return f"{time_greeting}{greeting_name}! What would you like to explore today?"
        if "good afternoon" in msg:
            return f"{time_greeting}{greeting_name}! How can I help?"
        if "good evening" in msg:
            return f"{time_greeting}{greeting_name}! Need help with something?"
        if msg == "fine":
            return "Nice to hear that! 😊 What can I do for you?"

        return (
            f"{time_greeting}{greeting_name}! 👋 I can help with products, orders, "
            "recommendations, and general information. What would you like to do?"
        )
