# SafePath AI - Phase 1 Foundation

SafePath AI is a completely local, privacy-centric AI-powered chatbot and safety resource locator. It is built to help users safely search for support services, local crisis hotlines, and articles regarding:
- Domestic violence
- Emotional abuse
- Harassment
- Cyberbullying
- Stalking
- Toxic relationships
- Personal safety concerns

---

## Architecture & Tech Stack
- **Backend:** Python + FastAPI
- **Frontend:** HTML5 + Jinja2 Templates + HTMX (for dynamic updates without full reloads) + CSS (Glassmorphism design system)
- **Database:** SQLite (SQLAlchemy ORM)
- **Vector Search:** ChromaDB (for local RAG search indexing)
- **Testing:** Pytest
- **Containerization:** Docker & Docker Compose

---

## Directory Structure
```
safepath_ai/
├── app.py                  # Main entry point (logging & db init)
├── config.py               # Global configurations & paths
├── database.py             # SQLite engine & SQLAlchemy Session setup
├── Dockerfile              # Container image config
├── docker-compose.yml      # Local multi-service Orchestrator
├── requirements.txt        # Third-party dependencies
├── project_memory.txt      # Mandatory development history tracker
│
├── models/
│   ├── __init__.py
│   ├── chat.py             # ChatSession & ChatMessage schemas
│   ├── resource.py         # Support Resource schemas
│   └── article.py          # Safety Article schemas
│
├── routes/
│   ├── chat.py             # Main chatbot endpoints
│   ├── resources.py        # Public resource directory endpoints
│   └── admin.py            # Safety manager CRUD control center
│
├── services/
│   ├── ai_service.py       # Intent-matching & Local AI reply synthesis
│   ├── rag_service.py      # ChromaDB client & semantic search helpers
│   └── resource_service.py # Database CRUD logic & ChromaDB sync
│
├── templates/
│   ├── base.html           # Main UI layout shell
│   ├── index.html          # Homepage
│   ├── chat.html           # Chat screen
│   ├── resources.html      # Public resource list
│   ├── articles.html       # Articles list
│   ├── article_detail.html # Article reader
│   └── partials/           # HTMX partial templates
│       ├── chat_bubbles.html
│       ├── sidebar_list.html
│       ├── resource_list.html
│       └── article_list.html
│
├── static/
│   └── style.css           # Premium Custom Glassmorphism Stylesheet
│
├── uploads/                # File storage space
├── chroma_db/              # Vector database storage path
└── tests/
    ├── __init__.py
    └── test_database.py    # Database connection & unit tests
```

---

## Local Installation & Setup

### 1. Prerequisites
- **Python 3.10 or 3.11**
- **pip** and **virtualenv**

### 2. Configure Virtual Environment
Run the following commands in your shell from the root workspace folder:

```bash
# Navigate to project folder
cd safepath_ai

# Create a virtual environment
python -m venv venv

# Activate on Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Running the Server Locally
To start the FastAPI development server:
```bash
uvicorn app:app --reload --port 8000
```
Visit http://127.0.0.1:8000 in your web browser.

---

## Running Tests
To execute the automated Pytest suite:
```bash
pytest
```

---

## Docker Deployment

To run the application inside a persistent container environment:

```bash
# Build and start services
docker-compose up --build -d

# Stop services
docker-compose down
```
Once started, the application runs on port `8000`. Database states, vector storage, and logs persist inside the local mounts.

---

## Chatbot & Chat History (Phase 2 Updates)

### 1. Chat Functionality
- **Local Response Engine:** The chatbot processes queries entirely offline through `ai_service.py` to match safety intents (emergency threats, stalking, cyberbullying) and query the local vector store (ChromaDB RAG) with SQLite fallbacks.
- **Rule-based Triggers:** Pre-programmed expert responses are active for queries like *"what is domestic violence"*, *"i feel unsafe"*, and *"someone is threatening me"* to guarantee safety.
- **Smart Title Generation:** Chat session titles are automatically set from the user's initial message. If the user mentions checking a phone, the title is automatically named `"Phone Privacy Concern"`.

### 2. Database Design Updates
The system registers two relational entities with cascading deletes:
- **`chat_sessions` (ChatSession):** Stores `id`, `title`, and `created_at` timestamp.
- **`chat_messages` (ChatMessage):** Stores individual messages linked to their session. Columns: `id`, `session_id` (foreign key with cascade delete), `role` (`user` or `assistant`), `message` (content), and `created_at`.

### 3. How Chat History Works
- **Sidebar Integration:** A sidebar on the chat screen displays recent chats.
- **Dedicated History Dashboard (`/chat/history`):** Lists all previous conversations with their creation times and total message count.
- **HTMX Dynamic Swaps:** Deleting a chat triggers an AJAX request. If executed from the chat history dashboard, HTMX deletes the row directly in the DOM using `outerHTML` swapping, preventing unnecessary page reloads.

---

## Local Knowledge Base & RAG Pipeline (Phase 3 Updates)

### 1. Vector Database & Local Embedding
- **ChromaDB:** A persistent, 100% offline vector database that indexes safety document chunks.
- **Local Embeddings:** Generates embeddings using PyTorch and Sentence Transformers (`all-MiniLM-L6-v2`) locally. No cloud APIs are used, maintaining full offline operation.
- **Embedding Conflict Safeguard:** Solves persistent collections conflicts by identifying mismatching embedding functions, purging the conflictive collection, and automatically rebuilding it.

### 2. Document Parsing & Text Pipeline
- **TXT/PDF Extraction:** Supports uploading plain text `.txt` and PDF `.pdf` files. PDFs are parsed using `pypdf`.
- **Cleaning & Overlapping Chunking:** Text is cleaned (collapsing excessive spaces/tabs/newlines) and split using an overlapping sliding window (default 500 characters, 100 characters overlap) to preserve semantic transition across chunks.
- **Cascading Index Deletions:** When a document metadata record is deleted in SQLite or via the Admin Panel, the associated file is scrubbed from the filesystem and all vectorized chunks are deleted from ChromaDB.

### 3. Retrieval-Augmented Generation (RAG) & Chatbot
- **Retrieved Knowledge First:** The chatbot prioritizes answering using exact semantic chunks retrieved from the offline vector database.
- **Model-Agnostic Local Runner:** Integrates `LocalModelRunner` supporting plug-and-play selection of model runners (TinyLlama, Phi-3 Mini, Gemma, Mistral Small) to delegate prompt completion.
- **Anti-Hallucination Safe State:** If a safety question is asked and no matching info is found in either ChromaDB or database fallbacks, the system outputs: *"I couldn't find relevant information in the current knowledge base."* preventing misleading hallucinated advice.

### 4. Admin Management & Search Tester
- **Knowledge Upload Tab:** Upload document metadata and files to `uploads/` dynamically and index them instantly.
- **Diagnostic Vector Search Tester (`/knowledge/search`):** Real-time keypress lookup testing semantic query results, ChromaDB distances, and chunk metadata details.

---

## Safety & Management Features (Phase 4 Updates)

### 1. Safety Check Questionnaire (`/safety-check`)
- **Anonymous 5-Question Screener:** Evaluates indicators of domestic violence, online monitoring, stalking, and physical risk.
- **Classification:** Categorizes concern as Low Concern (0-1), Moderate Concern (2-3), or High Concern (4-5).
- **Dynamic Category Recommendations:** Matches user answers directly to support categories (e.g. Q3/Q4 yes recommends "Stalking" and "Cyber Bullying" resources).
- **Disclaimer Warning:** Clearly states the screening tool is educational and does not replace professional legal or clinical advice.

### 2. Emergency Guidance (`/emergency`)
- **Actionable Emergency Steps:** Renders immediate safety steps loaded directly from the SQLite database.
- **Auto-Seeding:** Automatically seeds standard emergency advice steps and representative categorized local resource records upon initial database boot.

### 3. Advanced Resource Search & Bookmarks
- **Advanced Directory Search (`/resources/search`):** Keyword text search matching titles/descriptions combined with category filters. Updates results dynamically via HTMX.
- **Bookmarked Resources (`/bookmarks`):** Saves resources to a bookmark list saved inside SQLite. Includes HTMX toggle buttons to add/remove saved resources from lists without page refreshes.

### 4. Chat Search & Transcript Export
- **Chat Search (`/chat/search`):** Full-text keyword search locating past conversation sessions by session title or user/assistant messages.
- **TXT Transcript Export (`/chat/export/{session_id}`):** Generates a clean text file attachment download detailing the session title, timestamps, and message log.

### 5. Admin Edit Control & Logging
- **CRUD Edits:** Adds GET/POST edit interfaces for resources and articles to correct details.
- **System Activity Logging:** Generates audit trail logs (`logger.info`) capturing safety assessment scores, admin updates, file exports, and directory searches.
- **Unified Test Suite:** 18 comprehensive tests verifying RAG pipeline, database schemas, and safety features.

