import os
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from safepath_ai.app import app
from safepath_ai.database import SessionLocal, Base, engine
from safepath_ai.models.resource import Resource
from safepath_ai.models.article import Article
from safepath_ai.models.bookmark import BookmarkedResource
from safepath_ai.models.assessment import SafetyAssessment
from safepath_ai.models.emergency import EmergencyGuidance
from safepath_ai.models.knowledge import KnowledgeDocument
from safepath_ai.models.chat import ChatSession, ChatMessage

client = TestClient(app)

@pytest.fixture(scope="module")
def db():
    # Setup test tables
    Base.metadata.create_all(bind=engine)
    db_session = SessionLocal()
    try:
        # Clear prior records to isolate test cases
        db_session.query(BookmarkedResource).delete()
        db_session.query(SafetyAssessment).delete()
        db_session.query(Resource).delete()
        db_session.query(Article).delete()
        db_session.query(EmergencyGuidance).delete()
        db_session.query(ChatMessage).delete()
        db_session.query(ChatSession).delete()
        db_session.commit()
        
        # Seed test data
        guidances = [
            EmergencyGuidance(title="Immediate Danger", content="If you are in immediate danger, call local emergency services (like 911) immediately.", step_order=1),
            EmergencyGuidance(title="Connect with Emergency Help", content="Contact trusted friends, family members, or neighbors to alert them of your situation.", step_order=2)
        ]
        db_session.add_all(guidances)
        
        resources = [
            Resource(title="National Domestic Violence Hotline", category="Domestic Violence", description="24/7 support.", contact_info="1-800-799-SAFE", website="https://www.thehotline.org"),
            Resource(title="Crisis Text Line", category="Mental Health", description="Free support.", contact_info="741741", website="https://www.crisistextline.org")
        ]
        db_session.add_all(resources)
        db_session.commit()
        
        yield db_session
    finally:
        db_session.close()

def test_questionnaire_scoring(db):
    # Test scoring: Low concern
    response = client.post("/safety-check", data={
        "q1": "no", "q2": "no", "q3": "no", "q4": "no", "q5": "no"
    })
    assert response.status_code == 200
    assert "Low Concern" in response.text
    assert "0" in response.text
    
    # Test scoring: Moderate concern
    response = client.post("/safety-check", data={
        "q1": "yes", "q2": "yes", "q3": "no", "q4": "no", "q5": "no"
    })
    assert response.status_code == 200
    assert "Moderate Concern" in response.text
    assert "2" in response.text

    # Test scoring: High concern
    response = client.post("/safety-check", data={
        "q1": "yes", "q2": "yes", "q3": "yes", "q4": "yes", "q5": "no"
    })
    assert response.status_code == 200
    assert "High Concern" in response.text
    assert "4" in response.text
    
    # Verify records in db
    assessments = db.query(SafetyAssessment).all()
    assert len(assessments) == 3
    assert assessments[2].score == 4
    assert assessments[2].result_concern == "High Concern"

def test_emergency_guidance(db):
    # Ensure guidance is seeded
    guidance = db.query(EmergencyGuidance).all()
    assert len(guidance) > 0
    
    response = client.get("/emergency")
    assert response.status_code == 200
    for item in guidance:
        assert item.title in response.text

def test_resource_crud_and_search(db):
    # Create
    response = client.post("/admin/resource", data={
        "title": "Stalking Safe Line",
        "category": "Stalking",
        "description": "Safe line for stalking cases",
        "contact_info": "12345",
        "website": "https://stalking.org"
    })
    assert response.status_code in [200, 303]
    
    # Get by ID / verify created in DB
    res = db.query(Resource).filter(Resource.title == "Stalking Safe Line").first()
    assert res is not None
    assert res.category == "Stalking"
    
    # Search by category and keyword
    response = client.get("/resources/search?q=stalking&category=Stalking")
    assert response.status_code == 200
    assert "Stalking Safe Line" in response.text
    
    # Edit / Update resource
    response = client.post(f"/admin/resource/{res.id}/edit", data={
        "title": "Stalking Safe Line Updated",
        "category": "Stalking",
        "description": "Updated description",
        "contact_info": "54321",
        "website": "https://stalking.org/updated"
    })
    assert response.status_code in [200, 303]
    
    db.refresh(res)
    assert res.title == "Stalking Safe Line Updated"
    
    # Delete
    response = client.delete(f"/admin/resource/{res.id}")
    assert response.status_code == 200
    assert db.query(Resource).filter(Resource.id == res.id).first() is None

def test_article_crud(db):
    # Create
    response = client.post("/admin/article", data={
        "title": "Stalking Safety Tips",
        "category": "Stalking",
        "content": "Tips to be safe when stalked"
    })
    assert response.status_code in [200, 303]
    
    art = db.query(Article).filter(Article.title == "Stalking Safety Tips").first()
    assert art is not None
    
    # Edit / Update
    response = client.post(f"/admin/article/{art.id}/edit", data={
        "title": "Stalking Safety Tips Updated",
        "category": "Stalking",
        "content": "Updated content"
    })
    assert response.status_code in [200, 303]
    
    db.refresh(art)
    assert art.title == "Stalking Safety Tips Updated"
    
    # Delete
    response = client.delete(f"/admin/article/{art.id}")
    assert response.status_code == 200
    assert db.query(Article).filter(Article.id == art.id).first() is None

def test_bookmark_operations(db):
    # Create a dummy resource to bookmark
    res = Resource(title="Mock Resource", category="Mental Health", description="Mock description")
    db.add(res)
    db.commit()
    db.refresh(res)
    
    # Add Bookmark
    response = client.post(f"/resources/bookmark/{res.id}")
    assert response.status_code == 200
    assert "Bookmarked" in response.text
    
    bookmark = db.query(BookmarkedResource).filter(BookmarkedResource.resource_id == res.id).first()
    assert bookmark is not None
    
    # View saved resources
    response = client.get("/bookmarks")
    assert response.status_code == 200
    assert "Mock Resource" in response.text
    
    # Remove Bookmark
    response = client.delete(f"/resources/bookmark/{res.id}")
    assert response.status_code == 200
    
    # Cleanup dummy resource
    db.delete(res)
    db.commit()

def test_chat_export_and_search(db):
    # Create mock session and message
    session = ChatSession(title="Online Privacy Concern")
    db.add(session)
    db.commit()
    db.refresh(session)
    
    msg = ChatMessage(session_id=session.id, role="user", message="I think someone is monitoring my laptop.")
    db.add(msg)
    db.commit()
    
    # Test Chat Search
    response = client.get("/chat/search?q=monitoring")
    assert response.status_code == 200
    assert "Online Privacy Concern" in response.text
    
    # Test Chat Export
    response = client.get(f"/chat/export/{session.id}")
    assert response.status_code == 200
    assert "attachment; filename=" in response.headers.get("Content-Disposition", "")
    assert "Online Privacy Concern" in response.text
    assert "someone is monitoring" in response.text
    
    # Cleanup mock chat session
    db.delete(session)
    db.commit()

def test_knowledge_base_chunk_count_update(db):
    # Create a dummy KnowledgeDocument record
    doc = KnowledgeDocument(title="Test Doc", filename="test.txt", file_type="txt", chunk_count=0)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    
    # Set chunk count to verify db column updates and works
    doc.chunk_count = 5
    db.commit()
    db.refresh(doc)
    assert doc.chunk_count == 5
    
    # Delete dummy
    db.delete(doc)
    db.commit()
