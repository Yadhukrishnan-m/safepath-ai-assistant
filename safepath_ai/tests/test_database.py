import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from safepath_ai.database import Base
from safepath_ai.models.resource import Resource
from safepath_ai.models.article import Article
from safepath_ai.models.chat import ChatSession, ChatMessage
from safepath_ai.services.resource_service import create_resource, create_article, get_resources, get_articles

# Use in-memory SQLite database for test runs
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

@pytest.fixture(name="db_session")
def fixture_db_session():
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Create tables
    Base.metadata.create_all(bind=engine)
    
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

def test_database_connection_and_table_creation(db_session):
    """
    Test that connection succeeds and all models correspond to created tables.
    """
    assert db_session is not None
    
    # Check table existence by attempting simple queries
    assert db_session.query(Resource).all() == []
    assert db_session.query(Article).all() == []
    assert db_session.query(ChatSession).all() == []
    assert db_session.query(ChatMessage).all() == []

def test_resource_creation(db_session):
    """
    Test resource creation, retrieval, and fields.
    """
    res = create_resource(
        db=db_session,
        title="National Hotline",
        category="Domestic violence",
        description="24/7 confidential safety hotline",
        contact_info="1-800-799-7233",
        website="https://thehotline.org"
    )
    
    assert res.id is not None
    assert res.title == "National Hotline"
    assert res.category == "Domestic violence"
    assert res.description == "24/7 confidential safety hotline"
    assert res.contact_info == "1-800-799-7233"
    assert res.website == "https://thehotline.org"
    
    # Query database to check persistence
    all_res = get_resources(db_session)
    assert len(all_res) == 1
    assert all_res[0].id == res.id

def test_article_creation(db_session):
    """
    Test article publishing, retrieval, and fields.
    """
    art = create_article(
        db=db_session,
        title="Identifying Cyber Harassment",
        category="Cyber bullying",
        content="Cyber harassment includes tracking, sending hateful mail, and online trolling..."
    )
    
    assert art.id is not None
    assert art.title == "Identifying Cyber Harassment"
    assert art.category == "Cyber bullying"
    assert art.content.startswith("Cyber harassment")
    assert art.created_at is not None
    
    # Query database to check persistence
    all_art = get_articles(db_session)
    assert len(all_art) == 1
    assert all_art[0].id == art.id
