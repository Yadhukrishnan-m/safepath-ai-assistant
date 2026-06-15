import os
import shutil
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from safepath_ai.app import app
from safepath_ai.database import SessionLocal, Base, engine
from safepath_ai.models.knowledge import KnowledgeDocument
from safepath_ai.config import UPLOAD_DIR
from safepath_ai.services.rag_service import (
    extract_text_from_file,
    clean_text,
    chunk_text,
    index_knowledge_document,
    delete_knowledge_document_from_chroma,
    query_knowledge_base,
    collection
)

client = TestClient(app)

@pytest.fixture(scope="module")
def db():
    # Make sure tables are created
    Base.metadata.create_all(bind=engine)
    db_session = SessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()

def test_text_cleaning():
    messy_text = "  Hello    world!   This   is\na   test   \t string.  "
    cleaned = clean_text(messy_text)
    assert cleaned == "Hello world! This is a test string."

def test_text_chunking():
    text = "abcdefghijklmnopqrstuvwxyz" # 26 chars
    # chunk_size = 10, overlap = 2
    # Chunk 1: indices 0-10 -> "abcdefghij"
    # Chunk 2: indices 8-18 -> "ijklmnopqr"
    # Chunk 3: indices 16-26 -> "qrstuvwxyz"
    chunks = chunk_text(text, chunk_size=10, overlap=2)
    assert len(chunks) >= 2
    assert chunks[0] == "abcdefghij"
    assert chunks[1] == "ijklmnopqr"

def test_extract_text_txt(tmp_path):
    txt_file = tmp_path / "test_extract.txt"
    content = "This is a local offline test file contents."
    txt_file.write_text(content, encoding="utf-8")
    
    extracted = extract_text_from_file(str(txt_file), "txt")
    assert extracted == content

def test_chromadb_storage_and_retrieval(tmp_path, db: Session):
    # Create temp text file
    txt_file = tmp_path / "safety_plan.txt"
    content = "A cyberbullying safety plan involves taking screenshots of the harassment and locking social media accounts."
    txt_file.write_text(content, encoding="utf-8")
    
    # 1. Insert doc metadata in db
    db_doc = KnowledgeDocument(title="Test Plan", filename="safety_plan.txt", file_type="txt")
    db.add(db_doc)
    db.commit()
    db.refresh(db_doc)
    
    # Ensure uploads folder filename mock exists
    saved_filename = f"kdoc_{db_doc.id}_safety_plan.txt"
    mock_upload_path = os.path.join(UPLOAD_DIR, saved_filename)
    shutil.copy(str(txt_file), mock_upload_path)
    
    try:
        # 2. Index in ChromaDB
        num_chunks = index_knowledge_document(
            doc_id=db_doc.id,
            title=db_doc.title,
            filename=db_doc.filename,
            file_path=mock_upload_path,
            file_type="txt"
        )
        assert num_chunks > 0
        
        # 3. Query retrieval
        results = query_knowledge_base("cyberbullying safety plan", n_results=1)
        assert len(results) > 0
        
        # Verify it matched our document chunk
        match = results[0]
        assert match["metadata"]["document_id"] == db_doc.id
        assert "cyberbullying" in match["content"]
        
        # 4. Deletion
        # Remove Chroma entries
        del_chroma_success = delete_knowledge_document_from_chroma(db_doc.id)
        assert del_chroma_success is True
        
        # Verify it's removed from Chroma
        post_del_results = query_knowledge_base("cyberbullying safety plan", n_results=5)
        # Any matches with this document_id should be gone
        doc_matches = [r for r in post_del_results if r["metadata"].get("document_id") == db_doc.id]
        assert len(doc_matches) == 0
        
    finally:
        # Cleanup
        if os.path.exists(mock_upload_path):
            os.remove(mock_upload_path)
        db.delete(db_doc)
        db.commit()

def test_knowledge_upload_and_delete_endpoints(db: Session):
    # Mock txt file upload via client
    file_content = b"Stalking safety guidance: change your daily routines and tell trusted neighbors."
    
    response = client.post(
        "/admin/knowledge",
        data={"title": "Stalking Safety"},
        files={"file": ("stalking.txt", file_content, "text/plain")}
    )
    # Redirect check
    assert response.status_code in [200, 303]
    
    # Retrieve from db
    db_doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.title == "Stalking Safety").first()
    assert db_doc is not None
    assert db_doc.filename == "stalking.txt"
    assert db_doc.file_type == "txt"
    
    # Check that file exists in uploads
    saved_filename = f"kdoc_{db_doc.id}_stalking.txt"
    expected_path = os.path.join(UPLOAD_DIR, saved_filename)
    assert os.path.exists(expected_path)
    
    # Test Diagnostic Search page
    search_response = client.get("/knowledge/search?q=stalking")
    assert search_response.status_code == 200
    assert b"Stalking Safety" in search_response.content
    assert b"change your daily routines" in search_response.content
    
    # Test Chatbot responds using knowledge
    chat_session_resp = client.post("/chat/session/new", follow_redirects=False)
    assert chat_session_resp.status_code in [200, 303]
    
    from safepath_ai.models.chat import ChatSession, ChatMessage
    session = db.query(ChatSession).order_by(ChatSession.created_at.desc()).first()
    assert session is not None
    session_id = session.id
    
    chat_msg_resp = client.post(
        "/chat/message",
        data={"session_id": session_id, "message": "What is the safety guidance for stalking?"}
    )
    assert chat_msg_resp.status_code in [200, 303]
    
    ai_message = db.query(ChatMessage).filter(ChatMessage.session_id == session_id, ChatMessage.role == "assistant").first()
    assert ai_message is not None
    assert "change your daily routines" in ai_message.message
    
    # Delete doc via endpoint
    delete_resp = client.delete(f"/admin/knowledge/{db_doc.id}")
    assert delete_resp.status_code == 200
    
    # Verify file deleted
    assert not os.path.exists(expected_path)
    
    # Verify db record deleted
    deleted_doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == db_doc.id).first()
    assert deleted_doc is None
