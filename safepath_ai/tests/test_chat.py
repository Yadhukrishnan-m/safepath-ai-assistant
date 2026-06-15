import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from safepath_ai.database import Base
from safepath_ai.models.chat import ChatSession, ChatMessage
from safepath_ai.services.ai_service import generate_chat_title, generate_ai_response

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

@pytest.fixture(name="db_session")
def fixture_db_session():
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

def test_chat_session_and_message_operations(db_session):
    # 1. Chat creation
    session = ChatSession(title="New Chat Session")
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)
    
    assert session.id is not None
    assert session.title == "New Chat Session"
    
    # 2. Message creation
    user_msg = ChatMessage(session_id=session.id, role="user", message="Hello help me")
    ai_msg = ChatMessage(session_id=session.id, role="assistant", message="Sure, I can help.")
    db_session.add_all([user_msg, ai_msg])
    db_session.commit()
    
    # 3. Session retrieval
    retrieved_session = db_session.query(ChatSession).filter(ChatSession.id == session.id).first()
    assert retrieved_session is not None
    assert len(retrieved_session.messages) == 2
    assert retrieved_session.messages[0].message == "Hello help me"
    assert retrieved_session.messages[1].role == "assistant"
    
    # 4. Session deletion
    db_session.delete(retrieved_session)
    db_session.commit()
    
    # Verify both session and messages are deleted (cascade)
    assert db_session.query(ChatSession).filter(ChatSession.id == session.id).first() is None
    assert db_session.query(ChatMessage).filter(ChatMessage.session_id == session.id).all() == []

def test_title_generation():
    assert generate_chat_title("My partner keeps checking my phone") == "Phone Privacy Concern"
    assert generate_chat_title("Is there domestic violence protection?") == "Domestic Abuse Info"
    assert generate_chat_title("I feel unsafe at home") == "Safety Guidance Request"
    assert generate_chat_title("Someone is threatening me online") == "Threat Response Plan"
    assert generate_chat_title("What is cyberbullying?") == "Cyberbullying Support"
    assert generate_chat_title("Someone is following me home") == "Stalking Awareness"
    assert generate_chat_title("This is a random question") == "This is a random..."

def test_response_generation(db_session):
    resp_violence = generate_ai_response(db_session, "what is domestic violence")
    assert "pattern of behaviors" in resp_violence
    assert "National Domestic Violence Hotline" in resp_violence
    
    resp_unsafe = generate_ai_response(db_session, "i feel unsafe")
    assert "Find a Safe Space" in resp_unsafe
    assert "Connect with Emergency Help" in resp_unsafe
    
    resp_threat = generate_ai_response(db_session, "someone is threatening me")
    assert "Document Everything" in resp_threat
    assert "Do Not Engage" in resp_threat
