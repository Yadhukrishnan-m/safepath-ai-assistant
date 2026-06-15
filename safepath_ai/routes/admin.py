from fastapi import APIRouter, Depends, Request, Form, HTTPException, responses, UploadFile, File
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path
import os
import shutil
import logging

logger = logging.getLogger("safepath_ai")

from safepath_ai.database import get_db
from safepath_ai.config import UPLOAD_DIR
from safepath_ai.models.knowledge import KnowledgeDocument
from safepath_ai.services.rag_service import index_knowledge_document, delete_knowledge_document_from_chroma
from safepath_ai.services.resource_service import (
    create_resource,
    get_resources,
    delete_resource_by_id,
    create_article,
    get_articles,
    delete_article_by_id
)

router = APIRouter(prefix="/admin", tags=["admin"])

# Set templates directory relative to base dir
templates_dir = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

@router.get("")
@router.get("/")
def get_admin_dashboard(request: Request, db: Session = Depends(get_db)):
    resources = get_resources(db)
    articles = get_articles(db)
    knowledge_docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.upload_date.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "resources": resources,
            "articles": articles,
            "knowledge_docs": knowledge_docs
        }
    )

@router.post("/resource")
def add_resource(
    request: Request,
    title: str = Form(...),
    category: str = Form(...),
    description: str = Form(...),
    contact_info: str = Form(None),
    website: str = Form(None),
    db: Session = Depends(get_db)
):
    title = title.strip()
    category = category.strip()
    description = description.strip()
    if contact_info:
        contact_info = contact_info.strip()
    if website:
        website = website.strip()
        
    create_resource(db, title, category, description, contact_info, website)
    logger.info(f"Admin created resource '{title}' under category '{category}'.")
    
    if request.headers.get("HX-Request"):
        resources = get_resources(db)
        return templates.TemplateResponse(
            request=request,
            name="partials/resource_list.html",
            context={
                "resources": resources
            }
        )
        
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.post("/article")
def add_article(
    request: Request,
    title: str = Form(...),
    category: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db)
):
    title = title.strip()
    category = category.strip()
    content = content.strip()
    
    create_article(db, title, category, content)
    logger.info(f"Admin created article '{title}' under category '{category}'.")
    
    if request.headers.get("HX-Request"):
        articles = get_articles(db)
        return templates.TemplateResponse(
            request=request,
            name="partials/article_list.html",
            context={
                "articles": articles
            }
        )
        
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.delete("/resource/{resource_id}")
def delete_resource(request: Request, resource_id: int, db: Session = Depends(get_db)):
    success = delete_resource_by_id(db, resource_id)
    if not success:
        raise HTTPException(status_code=404, detail="Resource not found")
        
    logger.info(f"Admin deleted resource ID {resource_id}.")
    
    if request.headers.get("HX-Request"):
        return responses.Response(status_code=200)
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.delete("/article/{article_id}")
def delete_article(request: Request, article_id: int, db: Session = Depends(get_db)):
    success = delete_article_by_id(db, article_id)
    if not success:
        raise HTTPException(status_code=404, detail="Article not found")
        
    logger.info(f"Admin deleted article ID {article_id}.")
    
    if request.headers.get("HX-Request"):
        return responses.Response(status_code=200)
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.get("/resource/{resource_id}/edit")
def edit_resource_page(request: Request, resource_id: int, db: Session = Depends(get_db)):
    from safepath_ai.services.resource_service import get_resource_by_id
    resource = get_resource_by_id(db, resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
    categories = ["Domestic Violence", "Cyber Bullying", "Harassment", "Stalking", "Mental Health", "Legal Aid", "Emergency Support"]
    return templates.TemplateResponse(
        request=request,
        name="admin_edit_resource.html",
        context={
            "resource": resource,
            "categories": categories
        }
    )

@router.post("/resource/{resource_id}/edit")
def do_edit_resource(
    request: Request,
    resource_id: int,
    title: str = Form(...),
    category: str = Form(...),
    description: str = Form(...),
    contact_info: str = Form(None),
    website: str = Form(None),
    db: Session = Depends(get_db)
):
    from safepath_ai.services.resource_service import update_resource
    title = title.strip()
    category = category.strip()
    description = description.strip()
    if contact_info:
        contact_info = contact_info.strip()
    if website:
        website = website.strip()
        
    resource = update_resource(db, resource_id, title, category, description, contact_info, website)
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
        
    logger.info(f"Admin updated resource ID {resource_id} ('{title}').")
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.get("/article/{article_id}/edit")
def edit_article_page(request: Request, article_id: int, db: Session = Depends(get_db)):
    from safepath_ai.services.resource_service import get_article_by_id
    article = get_article_by_id(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    categories = ["Domestic Violence", "Cyber Bullying", "Harassment", "Stalking", "Mental Health", "Legal Aid", "Emergency Support"]
    return templates.TemplateResponse(
        request=request,
        name="admin_edit_article.html",
        context={
            "article": article,
            "categories": categories
        }
    )

@router.post("/article/{article_id}/edit")
def do_edit_article(
    request: Request,
    article_id: int,
    title: str = Form(...),
    category: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db)
):
    from safepath_ai.services.resource_service import update_article
    title = title.strip()
    category = category.strip()
    content = content.strip()
    
    article = update_article(db, article_id, title, category, content)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
        
    logger.info(f"Admin updated article ID {article_id} ('{title}').")
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.post("/knowledge")
async def add_knowledge_document(
    request: Request,
    title: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    title = title.strip()
    filename = os.path.basename(file.filename)
    ext = filename.split(".")[-1].lower() if "." in filename else ""
    
    if ext not in ["txt", "pdf"]:
        raise HTTPException(status_code=400, detail="Only PDF and TXT files are supported.")
        
    # Save document metadata in database
    db_doc = KnowledgeDocument(
        title=title,
        filename=filename,
        file_type=ext
    )
    db.add(db_doc)
    db.commit()
    db.refresh(db_doc)
    
    # Save file to uploads folder
    saved_filename = f"kdoc_{db_doc.id}_{filename}"
    file_path = os.path.join(UPLOAD_DIR, saved_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        db.delete(db_doc)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")
        
    # Generate embeddings and store chunks in ChromaDB
    num_chunks = index_knowledge_document(
        doc_id=db_doc.id,
        title=title,
        filename=filename,
        file_path=file_path,
        file_type=ext
    )
    
    # Check if indexing succeeded
    if num_chunks == 0:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
        db.delete(db_doc)
        db.commit()
        raise HTTPException(status_code=400, detail="Failed to extract or vectorize text from the document. Please ensure it is not empty or corrupted.")
    
    # Save chunk count and log change
    db_doc.chunk_count = num_chunks
    db.commit()
    logger.info(f"Knowledge document '{title}' uploaded and indexed with {num_chunks} chunks.")
    
    if request.headers.get("HX-Request"):
        knowledge_docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.upload_date.desc()).all()
        return templates.TemplateResponse(
            request=request,
            name="partials/knowledge_list.html",
            context={
                "knowledge_docs": knowledge_docs
            }
        )
        
    return responses.RedirectResponse(url="/admin", status_code=303)

@router.get("/ai-debug")
def ai_debug_page(request: Request):
    """
    Development-only page showing the AI engine internals:
    current model, last RAG chunks, prompt, response, timing.
    """
    from safepath_ai.services.ai_service import get_last_debug_info, get_llm_status
    debug_info = get_last_debug_info()
    llm_status = get_llm_status()
    return templates.TemplateResponse(
        request=request,
        name="admin_ai_debug.html",
        context={
            "debug_info": debug_info,
            "llm_status": llm_status,
        }
    )

@router.delete("/knowledge/{doc_id}")
def delete_knowledge_document(request: Request, doc_id: int, db: Session = Depends(get_db)):
    doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    # 1. Remove file from disk
    saved_filename = f"kdoc_{doc.id}_{os.path.basename(doc.filename)}"
    file_path = os.path.join(UPLOAD_DIR, saved_filename)
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            pass
            
    # Log knowledge base change
    logger.info(f"Knowledge document ID {doc_id} ('{doc.title}') deleted from database, disk, and vector index.")
            
    # 2. Remove entries from ChromaDB
    delete_knowledge_document_from_chroma(doc.id)
    
    # 3. Remove database record
    db.delete(doc)
    db.commit()
    
    if request.headers.get("HX-Request"):
        return responses.Response(status_code=200)
        
    return responses.RedirectResponse(url="/admin", status_code=303)
