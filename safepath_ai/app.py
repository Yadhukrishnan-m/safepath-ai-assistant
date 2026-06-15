import logging
import os
from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path

from contextlib import asynccontextmanager

# Import configuration first to ensure folders exist
from safepath_ai.config import LOG_FILE, BASE_DIR
from safepath_ai.database import engine, Base, get_db, SessionLocal
from safepath_ai.models import ChatSession, ChatMessage, Resource, Article, KnowledgeDocument
from safepath_ai.routes.admin import router as admin_router
from safepath_ai.routes.chat import router as chat_router
from safepath_ai.routes.resources import router as resources_router

# Configure Logging
log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
logging.basicConfig(
    level=logging.INFO,
    format=log_format,
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("safepath_ai")
logger.info("Initializing SafePath AI Application...")

# Initialize Database tables
try:
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created/verified successfully.")
    
    from sqlalchemy import text
    with engine.begin() as conn:
        res = conn.execute(text("PRAGMA table_info(knowledge_documents)")).fetchall()
        columns = [row[1] for row in res]
        if columns and "chunk_count" not in columns:
            conn.execute(text("ALTER TABLE knowledge_documents ADD COLUMN chunk_count INTEGER NOT NULL DEFAULT 0"))
            logger.info("Successfully added chunk_count column to knowledge_documents table.")
except Exception as e:
    logger.error(f"Failed to create database tables: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("SafePath AI Server started and listening for requests.")
    
    # Seed default data
    db = SessionLocal()
    try:
        from safepath_ai.models.emergency import EmergencyGuidance
        from safepath_ai.models.resource import Resource
        
        # Seed Emergency Guidance
        if db.query(EmergencyGuidance).count() == 0:
            logger.info("Seeding default emergency guidance...")
            items = [
                EmergencyGuidance(title="Immediate Danger", content="If you are in immediate danger, call local emergency services (like 911) immediately.", step_order=1),
                EmergencyGuidance(title="Connect with Emergency Help", content="Contact trusted friends, family members, or neighbors to alert them of your situation.", step_order=2),
                EmergencyGuidance(title="Find a Safe Space", content="Move to a safe location if possible, such as a police station, public library, or shelter.", step_order=3),
                EmergencyGuidance(title="Preserve Evidence", content="Preserve evidence of harassment, threats, or stalking by taking screenshots, saving emails, or keeping a log if safe to do so.", step_order=4)
            ]
            db.add_all(items)
            db.commit()
            
        # Seed Resources
        if db.query(Resource).count() == 0:
            logger.info("Seeding default resources...")
            resources = [
                Resource(title="National Domestic Violence Hotline", category="Domestic Violence", description="24/7 confidential support for anyone experiencing domestic violence or relationship abuse.", contact_info="1-800-799-SAFE (7233)", website="https://www.thehotline.org"),
                Resource(title="StopBullying.gov", category="Cyber Bullying", description="Provides information from various government agencies on how kids, teens, parents, and educators can prevent and address bullying.", contact_info="N/A", website="https://www.stopbullying.gov"),
                Resource(title="Anti-Harassment Advice Line", category="Harassment", description="Support and legal information for individuals experiencing street, workplace, or online harassment.", contact_info="1-800-555-0199", website="https://www.harassmentadvice.org"),
                Resource(title="National Center for Victims of Crime (Stalking)", category="Stalking", description="Provides support, information, and resources for victims of stalking and harassment.", contact_info="1-855-4-VICTIM", website="https://victimsofcrime.org"),
                Resource(title="Crisis Text Line", category="Mental Health", description="Free, 24/7 crisis support via text message for mental health and emotional concerns.", contact_info="Text HOME to 741741", website="https://www.crisistextline.org"),
                Resource(title="Legal Aid Society", category="Legal Aid", description="Free legal services for low-income individuals facing civil legal issues, including family safety.", contact_info="1-800-555-0150", website="https://www.legalaid.org"),
                Resource(title="Local Emergency Services", category="Emergency Support", description="Call 911 or visit your local police station if you require immediate physical protection.", contact_info="911", website="N/A")
            ]
            db.add_all(resources)
            db.commit()
    except Exception as e:
        logger.error(f"Error seeding database default records: {e}")
    finally:
        db.close()
        
    yield
    
    logger.info("SafePath AI Server shutting down.")

# Initialize FastAPI app
app = FastAPI(
    title="SafePath AI",
    description="A local AI-powered chatbot and safety resource locator.",
    version="1.0.0",
    lifespan=lifespan
)

# Setup Templates & Static directories
templates_dir = BASE_DIR / "templates"
static_dir = BASE_DIR / "static"
static_dir.mkdir(parents=True, exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Jinja2 templates
templates = Jinja2Templates(directory=str(templates_dir))

# Include Routers
app.include_router(chat_router)
app.include_router(admin_router)
app.include_router(resources_router)

# Event handlers migrated to lifespan context manager

@app.get("/")
def home_page(request: Request, db: Session = Depends(get_db)):
    # Fetch some counts to show status of the local safety hub
    resource_count = db.query(Resource).count()
    article_count = db.query(Article).count()
    chat_count = db.query(ChatSession).count()
    
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "resource_count": resource_count,
            "article_count": article_count,
            "chat_count": chat_count
        }
    )
