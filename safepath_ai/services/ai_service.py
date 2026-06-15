"""
SafePath AI — Intelligent Response Engine
==========================================
Implements context-aware, RAG-augmented local AI responses.
Replaces all rule-based keyword matching with a real pipeline:

    1. Load recent conversation history
    2. Retrieve relevant knowledge chunks from ChromaDB (RAG)
    3. Build a rich, structured prompt
    4. Generate response via local Transformers model (TinyLlama/Phi-3/Gemma)
    5. Post-process and return

No cloud APIs. No OpenAI/Claude/Gemini. 100% local.
"""

import logging
import time
import os
from typing import Optional
from sqlalchemy.orm import Session

from safepath_ai.services.rag_service import query_knowledge_base
from safepath_ai.models.resource import Resource
from safepath_ai.models.article import Article
from safepath_ai.config import (
    SAFEPATH_MODEL as MODEL_NAME,
    SAFEPATH_TEMPERATURE as TEMPERATURE,
    SAFEPATH_MAX_TOKENS as MAX_NEW_TOKENS,
    SAFEPATH_TOP_P as TOP_P,
    SAFEPATH_TOP_K as TOP_K,
    SAFEPATH_CONTEXT_WINDOW as CONTEXT_WINDOW,
    SAFEPATH_RAG_TOP_K as RAG_TOP_K,
    SAFEPATH_USE_LLM,
)

logger = logging.getLogger("safepath_ai")


# Safety disclaimer appended to every response
SAFETY_DISCLAIMER = (
    "\n\n---\n*I am an AI assistant providing general guidance. "
    "I am not a professional counsellor, legal adviser, or emergency service. "
    "If you are in immediate danger, please call 911 or your local emergency number immediately.*"
)

# Emergency keywords — bypass LLM, reply instantly
EMERGENCY_KEYWORDS = [
    "kill myself", "suicide", "end my life", "want to die",
    "in immediate danger", "he is going to kill", "she is going to kill",
    "call 911", "call police now", "help me now", "emergency",
]

EMERGENCY_RESPONSE = (
    "🚨 **This sounds like an emergency.**\n\n"
    "Please **call 911** (or your local emergency number) immediately if you are in danger.\n\n"
    "**Crisis Text Line:** Text HOME to 741741\n"
    "**National Domestic Violence Hotline:** 1-800-799-7233 (available 24/7)\n\n"
    "If you are not in immediate danger but need support, I am still here to help you."
    + SAFETY_DISCLAIMER
)

# ─────────────────────────────────────────────────────────────────────────────
# LOCAL LLM ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class LocalLLMEngine:
    """
    Wraps a HuggingFace Transformers text-generation pipeline.
    Lazily loaded on first use to keep startup fast.
    Falls back gracefully to a template engine if the model cannot be loaded.
    """

    def __init__(self):
        self._pipe = None
        self._model_loaded = False
        self._model_error: Optional[str] = None
        self._model_name = MODEL_NAME

    def _load_model(self):
        if self._model_loaded:
            return
        try:
            logger.info(f"Loading local LLM: {self._model_name} …")
            from transformers import pipeline, AutoTokenizer
            import torch

            device = 0 if torch.cuda.is_available() else -1  # GPU if available, else CPU
            device_label = "GPU" if device == 0 else "CPU"
            logger.info(f"Running model on {device_label}")

            if device == -1:
                # Set optimal CPU threads to physical cores count to speed up inference
                cores = os.cpu_count() or 4
                threads = max(1, cores // 2)
                torch.set_num_threads(threads)
                logger.info(f"Optimized CPU threads: Set PyTorch to run on {threads} physical cores")


            self._pipe = pipeline(
                "text-generation",
                model=self._model_name,
                device=device,
                dtype=torch.float16 if device == 0 else torch.float32,
                truncation=True,
            )
            self._model_loaded = True
            logger.info(f"Local LLM loaded successfully: {self._model_name}")
        except Exception as e:
            self._model_error = str(e)
            self._model_loaded = True   # Mark as attempted so we don't retry on every request
            logger.error(f"Could not load local LLM '{self._model_name}': {e}")
            logger.warning("Falling back to RAG-only template response engine.")

    def generate(self, prompt: str) -> Optional[str]:
        """
        Generate text from a prompt. Returns None if model not available.
        """
        self._load_model()
        if self._pipe is None:
            return None
        try:
            start = time.time()
            outputs = self._pipe(
                prompt,
                max_new_tokens=MAX_NEW_TOKENS,
                temperature=TEMPERATURE,
                top_p=TOP_P,
                top_k=TOP_K,
                do_sample=True,
                pad_token_id=self._pipe.tokenizer.eos_token_id,
                return_full_text=False,   # Return ONLY the newly generated text
            )
            elapsed = time.time() - start
            generated = outputs[0]["generated_text"].strip()
            logger.info(f"LLM generated {len(generated)} chars in {elapsed:.2f}s")
            return generated
        except Exception as e:
            logger.error(f"LLM generation error: {e}")
            return None

    @property
    def is_available(self) -> bool:
        if not SAFEPATH_USE_LLM:
            return False
        self._load_model()
        return self._pipe is not None


    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def error(self) -> Optional[str]:
        return self._model_error


# Global singleton — loaded lazily on first chat request
_llm_engine = LocalLLMEngine()


# ─────────────────────────────────────────────────────────────────────────────
# PROMPT BUILDER
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are SafePath AI, a knowledgeable and compassionate support assistant.

Your purpose is to provide helpful, specific, and actionable information about:
- Domestic violence and intimate partner abuse
- Emotional and psychological abuse
- Harassment (workplace, street, or online)
- Cyberbullying and digital abuse
- Stalking and unwanted surveillance
- Toxic or controlling relationships
- Personal safety planning

RULES:
- Always base your answer on the provided context and conversation history.
- Give specific, practical advice rather than vague reassurances.
- Do NOT invent hotline numbers or legal advice you don't have in the context.
- If the context doesn't cover the question, say so clearly and suggest the user seek professional help.
- Be warm, non-judgmental, and empowering.
- Keep responses concise (3-5 paragraphs maximum).
- Never repeat the same content you already said earlier in the conversation."""


def build_prompt(user_message: str, history: list, rag_context: str) -> str:
    """
    Constructs the full prompt for TinyLlama chat format:
        <|system|>...</s><|user|>...</s><|assistant|>
    Also works for other models as a plain instruction block.
    """
    # Build conversation history section
    history_text = ""
    if history:
        history_lines = []
        for msg in history[-CONTEXT_WINDOW:]:
            role = msg.role if hasattr(msg, "role") else msg.get("role", "user")
            content = msg.message if hasattr(msg, "message") else msg.get("message", "")
            if role == "user":
                history_lines.append(f"User: {content}")
            else:
                history_lines.append(f"SafePath AI: {content}")
        history_text = "\n".join(history_lines)

    # Build full prompt in TinyLlama chat format
    prompt_parts = [f"<|system|>\n{SYSTEM_PROMPT}"]

    if rag_context:
        prompt_parts.append(f"\n\nRELEVANT KNOWLEDGE BASE INFORMATION:\n{rag_context}")

    prompt_parts.append("</s>")

    if history_text:
        # Inject history as prior turns
        prompt_parts.append(f"<|user|>\n[Previous conversation for context]\n{history_text}</s>")
        prompt_parts.append(f"<|user|>\n{user_message}</s>")
    else:
        prompt_parts.append(f"<|user|>\n{user_message}</s>")

    prompt_parts.append("<|assistant|>")

    return "\n".join(prompt_parts)


# ─────────────────────────────────────────────────────────────────────────────
# RAG TEMPLATE FALLBACK (used when LLM unavailable)
# ─────────────────────────────────────────────────────────────────────────────

def template_response(user_message: str, rag_chunks: list, db: Session) -> str:
    """
    Intelligent template-based response engine.
    Uses RAG chunks and database lookups to produce a contextual response
    when the LLM model is not available.
    Unlike the old rule-based system, this dynamically incorporates
    retrieved content relevant to the user's actual question.
    """
    msg_lower = user_message.lower()
    response_parts = []

    # Check for emergency keywords first
    if any(kw in msg_lower for kw in ["i feel unsafe", "in danger", "he hit", "she hit",
                                       "being abused", "please help me", "i need help now"]):
        response_parts.append(
            "I hear you — your safety is the most important thing right now.\n\n"
            "**Immediate steps you can take:**\n"
            "1. If you are in immediate danger, call **911** (or your local emergency number) now.\n"
            "2. Move to a safe location — a public place, police station, or a trusted person's home.\n"
            "3. Contact the **National Domestic Violence Hotline** at **1-800-799-7233** (24/7 confidential support).\n"
            "4. Text HOME to **741741** for the Crisis Text Line.\n\n"
        )

    # Use RAG chunks as the primary content source
    kdoc_chunks = [r for r in rag_chunks if r.get("metadata", {}).get("type") == "knowledge_document"]
    other_chunks = [r for r in rag_chunks if r.get("metadata", {}).get("type") != "knowledge_document"]

    if kdoc_chunks:
        response_parts.append("Based on our knowledge base, here is relevant information for your situation:\n\n")
        for chunk in kdoc_chunks[:2]:
            title = chunk.get("metadata", {}).get("title", "Knowledge Base")
            content = chunk.get("content", "").strip()
            # Use first 600 chars of content for readability
            if len(content) > 600:
                content = content[:600] + "…"
            response_parts.append(f"**From '{title}':**\n{content}\n\n")
    elif other_chunks:
        response_parts.append("Here is relevant information I found:\n\n")
        for chunk in other_chunks[:2]:
            meta = chunk.get("metadata", {})
            title = meta.get("title", "Resource")
            content = chunk.get("content", "").strip()
            contact = meta.get("contact_info", "")
            website = meta.get("website", "")
            response_parts.append(f"**{title}**\n{content[:400]}\n")
            if contact and contact != "N/A":
                response_parts.append(f"📞 Contact: {contact}\n")
            if website and website != "N/A":
                response_parts.append(f"🌐 Website: {website}\n")
            response_parts.append("\n")
    else:
        # No RAG results — use DB fallback and construct a topic-aware response
        db_resources, db_articles = _get_fallback_db_results(db, user_message)

        if db_resources or db_articles:
            response_parts.append("I found resources and information that may be relevant to your question:\n\n")
            for r in db_resources[:2]:
                response_parts.append(f"**{r.title}** ({r.category})\n{r.description}\n")
                if r.contact_info:
                    response_parts.append(f"📞 {r.contact_info}\n")
                if r.website:
                    response_parts.append(f"🌐 {r.website}\n")
                response_parts.append("\n")
            for a in db_articles[:1]:
                response_parts.append(f"**Article: {a.title}**\n{a.content[:400]}…\n\n")
        else:
            # Completely generic but still specific
            response_parts.append(
                f"Thank you for reaching out about '{user_message[:80]}'. "
                "While I don't have specific knowledge base entries matching your question right now, "
                "I can share that situations involving personal safety, abuse, or harassment deserve "
                "to be taken seriously.\n\n"
                "I recommend:\n"
                "- Speaking with a trained counsellor via the **Crisis Text Line** (Text HOME to 741741)\n"
                "- Visiting our [Resources](/resources) page for local support contacts\n"
                "- Reviewing our [Articles](/articles) section for educational content\n\n"
                "Is there a specific aspect of your situation you would like to know more about?"
            )

    if not response_parts:
        response_parts.append(
            "Hello! I am SafePath AI. I am here to provide information and support "
            "about personal safety, domestic violence, harassment, cyberbullying, "
            "and related concerns. How can I help you today?"
        )

    return "".join(response_parts)


def _get_fallback_db_results(db: Session, query: str):
    """Search database directly for resources and articles matching the query."""
    keywords = query.lower().split()
    resources = []
    articles = []

    for word in keywords:
        if len(word) < 3:
            continue
        db_res = db.query(Resource).filter(
            Resource.title.ilike(f"%{word}%") |
            Resource.category.ilike(f"%{word}%") |
            Resource.description.ilike(f"%{word}%")
        ).all()
        for r in db_res:
            if r not in resources:
                resources.append(r)

        db_art = db.query(Article).filter(
            Article.title.ilike(f"%{word}%") |
            Article.category.ilike(f"%{word}%") |
            Article.content.ilike(f"%{word}%")
        ).all()
        for a in db_art:
            if a not in articles:
                articles.append(a)

    return resources[:3], articles[:2]


# ─────────────────────────────────────────────────────────────────────────────
# MAIN RESPONSE GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

# Store last debug info for the /admin/ai-debug page
_last_debug_info = {}


def generate_ai_response(db: Session, user_message: str, chat_history: list = None) -> str:
    """
    Main entry point for generating AI responses.

    Pipeline:
        1. Emergency keyword check → instant safety response
        2. RAG retrieval from ChromaDB
        3. Attempt LLM generation with full context
        4. Fall back to intelligent template engine if LLM unavailable
        5. Append safety disclaimer
    """
    global _last_debug_info
    start_time = time.time()
    msg_lower = user_message.lower()

    # ── Step 1: Emergency check ──────────────────────────────────────────────
    if any(kw in msg_lower for kw in EMERGENCY_KEYWORDS):
        logger.warning(f"Emergency keywords detected in message: '{user_message[:60]}'")
        _last_debug_info = {
            "model": "EMERGENCY_BYPASS",
            "rag_chunks": [],
            "prompt": "(emergency bypass — no LLM called)",
            "response": EMERGENCY_RESPONSE,
            "generation_time": 0,
            "token_count": len(EMERGENCY_RESPONSE.split()),
        }
        return EMERGENCY_RESPONSE

    # ── Step 2: RAG retrieval ────────────────────────────────────────────────
    rag_results = query_knowledge_base(user_message, n_results=RAG_TOP_K)
    logger.info(f"RAG retrieved {len(rag_results)} chunks for query: '{user_message[:60]}'")

    # Build context string from RAG results
    rag_context_parts = []
    for res in rag_results:
        meta = res.get("metadata", {})
        title = meta.get("title", "Knowledge Base")
        content = res.get("content", "").strip()
        rag_context_parts.append(f"[{title}]: {content}")
    rag_context = "\n\n".join(rag_context_parts)

    # ── Step 3: Build prompt ─────────────────────────────────────────────────
    prompt = build_prompt(user_message, chat_history or [], rag_context)

    # ── Step 4: LLM generation ───────────────────────────────────────────────
    response_text = None
    model_used = "template_engine"

    if _llm_engine.is_available:
        response_text = _llm_engine.generate(prompt)
        if response_text:
            model_used = _llm_engine.model_name
            # Clean up any leftover prompt tokens that the model may echo
            for prefix in ["<|assistant|>", "<|user|>", "<|system|>", "SafePath AI:"]:
                if response_text.startswith(prefix):
                    response_text = response_text[len(prefix):].strip()
    
    # ── Step 5: Template fallback ────────────────────────────────────────────
    if not response_text or len(response_text.strip()) < 10:
        logger.info("Using intelligent template engine (LLM not available or returned empty)")
        response_text = template_response(user_message, rag_results, db)
        model_used = "template_engine"

    elapsed = time.time() - start_time
    logger.info(f"Response generated in {elapsed:.2f}s via {model_used}")

    # ── Debug info ───────────────────────────────────────────────────────────
    _last_debug_info = {
        "model": model_used,
        "rag_chunks": rag_results,
        "prompt": prompt,
        "response": response_text,
        "generation_time": round(elapsed, 3),
        "token_count": len(response_text.split()),
    }

    # ── Final response ───────────────────────────────────────────────────────
    final = response_text.strip()
    if not final.endswith(SAFETY_DISCLAIMER):
        final += SAFETY_DISCLAIMER

    return final


def get_last_debug_info() -> dict:
    """Return debug info from the last response generation (for /admin/ai-debug)."""
    return _last_debug_info.copy()


# ─────────────────────────────────────────────────────────────────────────────
# CHAT TITLE GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

def generate_chat_title(message: str) -> str:
    """
    Generate a concise and meaningful chat title from the first user message.
    Uses keyword extraction instead of hardcoded string matching.
    """
    topic_keywords = {
        "domestic violence": ["domestic", "violence", "intimate partner", "abuse at home"],
        "cyber bullying": ["cyber", "online bullying", "cyberbully", "internet harassment"],
        "stalking": ["stalk", "stalker", "following me", "tracking me", "gps", "location"],
        "phone monitoring": ["check my phone", "phone", "monitoring", "tracking device"],
        "threats": ["threatening", "threatened", "threat", "intimidat"],
        "harassment": ["harass", "workplace", "boss", "colleague"],
        "safety planning": ["safe", "unsafe", "plan", "escape", "leave"],
        "emotional abuse": ["emotional", "gaslighting", "gaslight", "manipulat", "controlling"],
        "toxic relationship": ["toxic", "relationship", "partner", "boyfriend", "girlfriend"],
    }

    msg_lower = message.lower()
    for title, keywords in topic_keywords.items():
        if any(kw in msg_lower for kw in keywords):
            return title.title()

    # Fallback: first few words
    words = message.split()
    if len(words) > 5:
        return " ".join(words[:5]) + "…"
    return message[:40] + ("…" if len(message) > 40 else "")


# ─────────────────────────────────────────────────────────────────────────────
# LLM STATUS — for admin debug page
# ─────────────────────────────────────────────────────────────────────────────

def get_llm_status() -> dict:
    """Return current LLM engine status."""
    return {
        "model_name": _llm_engine.model_name,
        "is_available": _llm_engine.is_available,
        "error": _llm_engine.error,
    }
