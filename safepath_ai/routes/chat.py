from fastapi import APIRouter, Depends, Request, Form, HTTPException, responses
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path
from datetime import datetime

from safepath_ai.database import get_db
from safepath_ai.models.chat import ChatSession, ChatMessage
from safepath_ai.services.ai_service import generate_ai_response, generate_chat_title
from safepath_ai.config import SAFEPATH_USE_LLM

router = APIRouter(prefix="/chat", tags=["chat"])

templates_dir = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

@router.get("")
@router.get("/")
def get_chat_page(request: Request, session_id: int = None, db: Session = Depends(get_db)):
    # Fetch all sessions for sidebar history
    sessions = db.query(ChatSession).order_by(ChatSession.created_at.desc()).all()
    
    active_session = None
    messages = []
    
    if session_id:
        active_session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if active_session:
            messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()).all()
            
    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={
            "sessions": sessions,
            "active_session": active_session,
            "messages": messages,
            "use_llm": SAFEPATH_USE_LLM
        }
    )

@router.post("/session/new")
def create_new_session(request: Request, db: Session = Depends(get_db)):
    # Create session with placeholder name
    new_sess = ChatSession(title="New Chat Session")
    db.add(new_sess)
    db.commit()
    db.refresh(new_sess)
    
    return responses.RedirectResponse(url=f"/chat?session_id={new_sess.id}", status_code=303)

@router.post("/message")
def send_message(
    request: Request,
    session_id: int = Form(...),
    message: str = Form(...),
    db: Session = Depends(get_db)
):
    message = message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
        
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Save User message
    user_msg = ChatMessage(session_id=session_id, role="user", message=message)
    db.add(user_msg)
    
    # If the session is still named "New Chat Session", update it based on user's first query
    if session.title == "New Chat Session":
        session.title = generate_chat_title(message)
        db.add(session)
        
    db.commit()
    db.refresh(user_msg)
    
    # Generate response from local AI/RAG service
    # We fetch recent messages for conversation context
    recent_messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()).all()
    ai_response_text = generate_ai_response(db, message, recent_messages[:-1])
    
    # Save AI message
    ai_msg = ChatMessage(session_id=session_id, role="assistant", message=ai_response_text)
    db.add(ai_msg)
    db.commit()
    db.refresh(ai_msg)
    
    # Check if HTMX request
    if request.headers.get("HX-Request"):
        # We render both the user message and the AI response bubbles
        # We also trigger a reload of the sidebar to update the session title if it changed
        headers = {}
        if session.title == generate_chat_title(message):
            headers["HX-Trigger"] = "updateSidebar"
            
        return templates.TemplateResponse(
            request=request,
            name="partials/chat_bubbles.html",
            context={
                "user_msg": user_msg,
                "ai_msg": ai_msg
            },
            headers=headers
        )
        
    return responses.RedirectResponse(url=f"/chat?session_id={session_id}", status_code=303)

@router.get("/history")
def get_chat_history_page(request: Request, db: Session = Depends(get_db)):
    sessions = db.query(ChatSession).order_by(ChatSession.created_at.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name="history.html",
        context={
            "sessions": sessions
        }
    )

@router.get("/sidebar")
def get_sidebar_partial(request: Request, active_session_id: int = None, db: Session = Depends(get_db)):
    sessions = db.query(ChatSession).order_by(ChatSession.created_at.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name="partials/sidebar_list.html",
        context={
            "sessions": sessions,
            "active_session_id": active_session_id
        }
    )

@router.delete("/session/{session_id}")
def delete_session(request: Request, session_id: int, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    db.delete(session)
    db.commit()
    
    if request.headers.get("HX-Request"):
        # Return an empty response or trigger redirect
        # If deleted from /chat/history page, we return an empty response so HTMX can remove the table row.
        # Otherwise, redirect back to /chat.
        current_url = request.headers.get("HX-Current-URL", "")
        if "/chat/history" in current_url:
            return responses.Response(status_code=200)
            
        headers = {"HX-Redirect": "/chat"}
        return responses.Response(status_code=200, headers=headers)
        
    return responses.RedirectResponse(url="/chat", status_code=303)

@router.get("/search")
def search_chat_conversations(request: Request, q: str = None, db: Session = Depends(get_db)):
    import logging
    logger = logging.getLogger("safepath_ai")
    sessions = []
    if q and q.strip():
        search_term = f"%{q.strip()}%"
        sessions = db.query(ChatSession).outerjoin(ChatMessage).filter(
            (ChatSession.title.like(search_term)) |
            (ChatMessage.message.like(search_term))
        ).distinct().order_by(ChatSession.created_at.desc()).all()
        
    return templates.TemplateResponse(
        request=request,
        name="chat_search.html",
        context={
            "sessions": sessions,
            "query": q
        }
    )

@router.get("/export/{session_id}")
def export_chat_session(session_id: int, db: Session = Depends(get_db)):
    import logging
    logger = logging.getLogger("safepath_ai")
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
        
    messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()).all()
    logger.info(f"Chat session ID {session_id} ('{session.title}') exported to TXT.")
    
    export_lines = []
    export_lines.append(f"SafePath AI - Chat Export")
    export_lines.append(f"=========================")
    export_lines.append(f"Chat Title: {session.title}")
    export_lines.append(f"Export Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC")
    export_lines.append(f"Session Created: {session.created_at.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    export_lines.append(f"=========================\n")
    
    for msg in messages:
        role_label = "User" if msg.role == "user" else "SafePath Assistant"
        time_str = msg.created_at.strftime('%Y-%m-%d %H:%M:%S')
        export_lines.append(f"[{role_label} - {time_str}]")
        export_lines.append(msg.message)
        export_lines.append("")
        
    file_content = "\n".join(export_lines)
    
    safe_title = "".join(c for c in session.title if c.isalnum() or c in " _-").strip().replace(" ", "_")
    filename = f"safepath_chat_{session_id}_{safe_title}.txt"
    
    return responses.Response(
        content=file_content,
        media_type="text/plain",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )
