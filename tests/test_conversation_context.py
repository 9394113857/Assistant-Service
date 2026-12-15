from app.services import conversation_context


def setup_function():
    conversation_context._contexts.clear()


def test_greeting_uses_local_response_without_llm():
    reply = conversation_context.handle_small_talk("hello", "guest-session-1")
    assert reply == "Hey there! 😊 How can I help you today?"


def test_name_is_remembered_within_conversation_only():
    first = conversation_context.handle_small_talk("My name is Rahul", "guest-session-1")
    follow_up = conversation_context.handle_small_talk("hi", "guest-session-1")
    other_conversation = conversation_context.handle_small_talk("hi", "guest-session-2")

    assert "Rahul" in first
    assert "Rahul" in follow_up
    assert "Rahul" not in other_conversation


def test_non_small_talk_is_left_for_existing_intent_router():
    assert conversation_context.handle_small_talk(
        "Show me laptops under 60000", "guest-session-1"
    ) is None


def test_name_introduction_is_bounded_to_conversation_cache():
    conversation_context.handle_small_talk("Call me Rahul", "session-a")
    conversation_context.handle_small_talk("Call me Priya", "session-b")

    assert "Rahul" in conversation_context.handle_small_talk("thanks", "session-a")
    assert "Priya" in conversation_context.handle_small_talk("thanks", "session-b")
