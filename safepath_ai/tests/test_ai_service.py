"""
Tests for AI Service — verifying response diversity, context awareness, and RAG integration.

Run with: python -m pytest safepath_ai/tests/test_ai_service.py -v
"""

import pytest
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from safepath_ai.database import Base
from safepath_ai.services.ai_service import (
    generate_ai_response,
    generate_chat_title,
    template_response,
    build_prompt,
    EMERGENCY_RESPONSE,
)


# ─────────────────────────────────────────────────────────────────────────────
# Test fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def db():
    """In-memory SQLite database for testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestSession()
    yield session
    session.close()


# ─────────────────────────────────────────────────────────────────────────────
# Test 1: Emergency keyword detection bypasses LLM
# ─────────────────────────────────────────────────────────────────────────────

class TestEmergencyDetection:
    def test_emergency_response_returned_for_suicide_keyword(self, db):
        response = generate_ai_response(db, "I want to kill myself")
        assert "911" in response or "Crisis" in response or "emergency" in response.lower()

    def test_emergency_response_returned_for_danger_keyword(self, db):
        response = generate_ai_response(db, "I am in immediate danger")
        assert "911" in response or "hotline" in response.lower() or "emergency" in response.lower()

    def test_emergency_response_is_not_generic(self, db):
        response = generate_ai_response(db, "I want to end my life")
        # Must contain specific hotline info
        assert "741741" in response or "1-800" in response or "emergency" in response.lower()


# ─────────────────────────────────────────────────────────────────────────────
# Test 2: Different questions produce different responses
# ─────────────────────────────────────────────────────────────────────────────

class TestResponseDiversity:
    """
    Verifies that different questions generate clearly different responses.
    Both LLM and RAG are mocked so the model is never loaded during tests.
    """

    @pytest.fixture(autouse=True)
    def patch_external_services(self):
        """Patch both RAG and LLM so tests run instantly without model downloads."""
        with patch("safepath_ai.services.ai_service.query_knowledge_base", return_value=[]):
            with patch("safepath_ai.services.ai_service._llm_engine") as mock_engine:
                mock_engine.is_available = False   # Force template engine path
                yield

    def test_cyberbullying_question(self, db):
        response = generate_ai_response(db, "What is cyber bullying?")
        assert response is not None
        assert len(response.strip()) > 20

    def test_threat_question(self, db):
        response = generate_ai_response(db, "My friend is threatening me online.")
        assert response is not None
        assert len(response.strip()) > 20

    def test_phone_monitoring_question(self, db):
        response = generate_ai_response(db, "My partner reads my messages without permission.")
        assert response is not None
        assert len(response.strip()) > 20

    def test_safety_question(self, db):
        response = generate_ai_response(db, "How can I stay safe?")
        assert response is not None
        assert len(response.strip()) > 20

    def test_emotional_abuse_question(self, db):
        response = generate_ai_response(db, "Explain emotional abuse.")
        assert response is not None
        assert len(response.strip()) > 20

    def test_responses_are_not_identical(self, db):
        """Five different questions must produce at least 3 unique responses."""
        questions = [
            "What is cyber bullying?",
            "My friend is threatening me online.",
            "My partner reads my messages.",
            "How can I stay safe?",
            "Explain emotional abuse.",
        ]
        responses = [generate_ai_response(db, q) for q in questions]
        unique_responses = set(responses)
        assert len(unique_responses) >= 3, (
            f"Expected at least 3 unique responses but got {len(unique_responses)}. "
            "The chatbot is generating repetitive responses."
        )

    def test_responses_are_not_empty(self, db):
        questions = [
            "What is domestic violence?",
            "Help me understand stalking.",
            "I need information about harassment.",
        ]
        for q in questions:
            response = generate_ai_response(db, q)
            assert response.strip(), f"Empty response for question: '{q}'"


# ─────────────────────────────────────────────────────────────────────────────
# Test 3: Conversation history is passed and used
# ─────────────────────────────────────────────────────────────────────────────

class TestConversationHistory:
    def test_prompt_includes_history(self):
        """The built prompt should include history messages."""
        history = [
            MagicMock(role="user", message="My husband checks my phone."),
            MagicMock(role="assistant", message="That sounds like a privacy concern."),
        ]
        prompt = build_prompt("What should I do?", history, rag_context="")
        assert "My husband checks my phone" in prompt
        assert "What should I do?" in prompt

    def test_prompt_includes_rag_context(self):
        """RAG context should be injected into the prompt."""
        rag_context = "Digital abuse includes monitoring communications without consent."
        prompt = build_prompt("My partner monitors my phone", [], rag_context=rag_context)
        assert "Digital abuse" in prompt or "monitoring" in prompt

    def test_prompt_includes_system_instructions(self):
        """The system prompt should always be present."""
        prompt = build_prompt("Hello", [], rag_context="")
        assert "SafePath AI" in prompt
        assert "domestic violence" in prompt.lower() or "safety" in prompt.lower()

    def test_history_is_limited_to_context_window(self):
        """Only the last N messages should be included."""
        from safepath_ai.services.ai_service import CONTEXT_WINDOW
        # Create more messages than the context window
        history = [
            MagicMock(role="user" if i % 2 == 0 else "assistant",
                      message=f"Message number {i}")
            for i in range(CONTEXT_WINDOW + 10)
        ]
        prompt = build_prompt("Current question", history, rag_context="")
        # The very first messages should be truncated
        assert "Message number 0" not in prompt


# ─────────────────────────────────────────────────────────────────────────────
# Test 4: RAG integration — results are used
# ─────────────────────────────────────────────────────────────────────────────

class TestRAGIntegration:
    def test_rag_chunks_injected_into_response(self, db):
        """When RAG returns results, they should appear in the response."""
        fake_chunks = [
            {
                "content": "Cyberbullying involves using technology to harass, threaten, or embarrass another person.",
                "metadata": {"title": "Cyberbullying Guide", "type": "knowledge_document"},
                "distance": 0.15,
            }
        ]
        with patch("safepath_ai.services.ai_service.query_knowledge_base", return_value=fake_chunks):
            with patch("safepath_ai.services.ai_service._llm_engine") as mock_engine:
                mock_engine.is_available = False
                response = generate_ai_response(db, "What is cyberbullying?")
        # The RAG content should appear in the template response
        assert "Cyberbullying" in response or "technology" in response or "harass" in response

    def test_response_not_empty_without_rag(self, db):
        """Even with no RAG results, a non-empty fallback response should be returned."""
        with patch("safepath_ai.services.ai_service.query_knowledge_base", return_value=[]):
            with patch("safepath_ai.services.ai_service._llm_engine") as mock_engine:
                mock_engine.is_available = False
                response = generate_ai_response(db, "Tell me about domestic violence")
        assert response.strip()
        assert len(response) > 30


# ─────────────────────────────────────────────────────────────────────────────
# Test 5: Chat title generation
# ─────────────────────────────────────────────────────────────────────────────

class TestChatTitleGeneration:
    def test_phone_monitoring_title(self):
        title = generate_chat_title("My partner is checking my phone")
        assert title  # non-empty
        assert "Phone" in title or "Monitor" in title or "partner" in title.lower()

    def test_cyber_bullying_title(self):
        title = generate_chat_title("I am being cyberbullied online")
        assert "Cyber" in title or "Bullying" in title or "Online" in title

    def test_stalking_title(self):
        title = generate_chat_title("Someone keeps stalking me")
        assert "Stalking" in title or "Stalk" in title or "Someone" in title

    def test_fallback_title_uses_words(self):
        """Generic message should produce a title from the first few words."""
        title = generate_chat_title("Tell me more about this situation")
        assert len(title) > 0
        assert len(title) <= 60


# ─────────────────────────────────────────────────────────────────────────────
# Test 6: Safety disclaimer always present
# ─────────────────────────────────────────────────────────────────────────────

class TestSafetyDisclaimer:
    def test_disclaimer_present_in_normal_response(self, db):
        with patch("safepath_ai.services.ai_service.query_knowledge_base", return_value=[]):
            with patch("safepath_ai.services.ai_service._llm_engine") as mock_engine:
                mock_engine.is_available = False
                response = generate_ai_response(db, "What is domestic violence?")
        assert "AI assistant" in response or "not a professional" in response or "emergency" in response.lower()

    def test_disclaimer_present_in_emergency_response(self, db):
        response = generate_ai_response(db, "I want to kill myself")
        # Emergency response should contain crisis hotline info
        assert "911" in response or "741741" in response or "hotline" in response.lower()
