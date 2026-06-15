from fastapi import APIRouter, Depends, Request, Form, HTTPException, responses
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path
import json
import logging

from safepath_ai.database import get_db
from safepath_ai.models.resource import Resource
from safepath_ai.models.article import Article
from safepath_ai.models.emergency import EmergencyGuidance
from safepath_ai.models.bookmark import BookmarkedResource
from safepath_ai.models.assessment import SafetyAssessment
from safepath_ai.services.resource_service import get_resources, get_articles, get_article_by_id
from safepath_ai.services.rag_service import query_knowledge_base

logger = logging.getLogger("safepath_ai")
router = APIRouter(tags=["public"])

templates_dir = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

@router.get("/resources")
def list_resources(request: Request, db: Session = Depends(get_db)):
    resources = get_resources(db)
    categories = sorted(list(set(r.category for r in resources)))
    bookmarked_ids = [b.resource_id for b in db.query(BookmarkedResource).all()]
    return templates.TemplateResponse(
        request=request,
        name="resources.html",
        context={
            "resources": resources,
            "categories": categories,
            "bookmarked_ids": bookmarked_ids
        }
    )

@router.get("/resources/search")
def search_resources(request: Request, q: str = None, category: str = None, db: Session = Depends(get_db)):
    query = db.query(Resource)
    
    if category and category.strip():
        query = query.filter(Resource.category == category.strip())
        
    if q and q.strip():
        search_term = f"%{q.strip()}%"
        query = query.filter(
            (Resource.title.like(search_term)) | 
            (Resource.description.like(search_term))
        )
        
    resources = query.all()
    logger.info(f"Resource search performed. Query: '{q}', Category: '{category}'")
    
    all_categories = ["Domestic Violence", "Cyber Bullying", "Harassment", "Stalking", "Mental Health", "Legal Aid", "Emergency Support"]
    bookmarked_ids = [b.resource_id for b in db.query(BookmarkedResource).all()]
    
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(
            request=request,
            name="partials/resource_search_results.html",
            context={
                "resources": resources,
                "bookmarked_ids": bookmarked_ids
            }
        )
        
    return templates.TemplateResponse(
        request=request,
        name="resources_search.html",
        context={
            "resources": resources,
            "categories": all_categories,
            "selected_category": category,
            "query": q,
            "bookmarked_ids": bookmarked_ids
        }
    )

@router.post("/resources/bookmark/{resource_id}")
def bookmark_resource(resource_id: int, db: Session = Depends(get_db)):
    resource = db.query(Resource).filter(Resource.id == resource_id).first()
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
        
    existing = db.query(BookmarkedResource).filter(BookmarkedResource.resource_id == resource_id).first()
    if not existing:
        bookmark = BookmarkedResource(resource_id=resource_id)
        db.add(bookmark)
        db.commit()
        logger.info(f"Resource ID {resource_id} ('{resource.title}') successfully bookmarked.")
        
    return responses.HTMLResponse(
        content=f'<button class="btn btn-secondary btn-sm" hx-delete="/resources/bookmark/{resource_id}" hx-swap="outerHTML">⭐ Bookmarked</button>'
    )

@router.delete("/resources/bookmark/{resource_id}")
@router.post("/resources/bookmark/{resource_id}/delete")
def remove_bookmark(request: Request, resource_id: int, db: Session = Depends(get_db)):
    bookmark = db.query(BookmarkedResource).filter(BookmarkedResource.resource_id == resource_id).first()
    if bookmark:
        db.delete(bookmark)
        db.commit()
        logger.info(f"Resource ID {resource_id} removed from bookmarks.")
        
    current_url = request.headers.get("HX-Current-URL", "")
    if "/bookmarks" in current_url:
        return responses.Response(status_code=200)
        
    return responses.HTMLResponse(
        content=f'<button class="btn btn-outline btn-sm" hx-post="/resources/bookmark/{resource_id}" hx-swap="outerHTML">☆ Bookmark</button>'
    )

@router.get("/bookmarks")
def list_bookmarks(request: Request, db: Session = Depends(get_db)):
    bookmarks = db.query(BookmarkedResource).all()
    logger.info("Viewed saved resources/bookmarks.")
    return templates.TemplateResponse(
        request=request,
        name="bookmarks.html",
        context={
            "bookmarks": bookmarks
        }
    )

@router.get("/emergency")
def get_emergency_page(request: Request, db: Session = Depends(get_db)):
    guidance_items = db.query(EmergencyGuidance).order_by(EmergencyGuidance.step_order.asc()).all()
    return templates.TemplateResponse(
        request=request,
        name="emergency.html",
        context={
            "guidance_items": guidance_items
        }
    )

@router.get("/safety-check")
def get_safety_check_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="safety_check.html",
        context={}
    )

@router.post("/safety-check")
def submit_safety_check(
    request: Request,
    q1: str = Form("no"),
    q2: str = Form("no"),
    q3: str = Form("no"),
    q4: str = Form("no"),
    q5: str = Form("no"),
    db: Session = Depends(get_db)
):
    answers = {
        "q1": q1,
        "q2": q2,
        "q3": q3,
        "q4": q4,
        "q5": q5
    }
    score = sum(1 for v in answers.values() if v.lower() == "yes")
    
    if score <= 1:
        result_concern = "Low Concern"
    elif score <= 3:
        result_concern = "Moderate Concern"
    else:
        result_concern = "High Concern"
        
    logger.info(f"Safety check questionnaire submitted. Score: {score}, Concern: {result_concern}")
    
    assessment = SafetyAssessment(
        answers_json=json.dumps(answers),
        score=score,
        result_concern=result_concern
    )
    db.add(assessment)
    db.commit()
    
    recommended_categories = []
    if q3.lower() == "yes" or q4.lower() == "yes":
        recommended_categories.extend(["Stalking", "Cyber Bullying"])
    if q1.lower() == "yes" or q5.lower() == "yes":
        recommended_categories.extend(["Domestic Violence", "Emergency Support"])
    if score >= 4:
        recommended_categories.extend(["Emergency Support", "Legal Aid", "Mental Health"])
        
    recommended_categories = list(set(recommended_categories))
    if not recommended_categories:
        recommended_categories = ["Mental Health", "Harassment"]
        
    recommended_resources = db.query(Resource).filter(Resource.category.in_(recommended_categories)).all()
    
    return templates.TemplateResponse(
        request=request,
        name="safety_check_result.html",
        context={
            "score": score,
            "result_concern": result_concern,
            "recommended_resources": recommended_resources,
            "disclaimer": "This questionnaire is a simple safety screening tool. It does NOT constitute professional medical, clinical, psychiatric, or legal advice. If you are in immediate danger, please call 911 or your local emergency services."
        }
    )

@router.get("/articles")
def list_articles(request: Request, db: Session = Depends(get_db)):
    articles = get_articles(db)
    categories = sorted(list(set(a.category for a in articles)))
    return templates.TemplateResponse(
        request=request,
        name="articles.html",
        context={
            "articles": articles,
            "categories": categories
        }
    )

@router.get("/articles/{article_id}")
def view_article(request: Request, article_id: int, db: Session = Depends(get_db)):
    article = get_article_by_id(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return templates.TemplateResponse(
        request=request,
        name="article_detail.html",
        context={
            "article": article
        }
    )

@router.get("/knowledge/search")
def knowledge_search_page(request: Request, q: str = None):
    results = []
    if q:
        q = q.strip()
        results = query_knowledge_base(q, n_results=5)
        
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(
            request=request,
            name="partials/search_results.html",
            context={
                "results": results,
                "query": q
            }
        )
        
    return templates.TemplateResponse(
        request=request,
        name="knowledge_search.html",
        context={
            "results": results,
            "query": q
        }
    )
