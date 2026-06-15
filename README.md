# SafePath AI - Privacy-Centric Personal Safety Assistant

SafePath AI is a completely local, privacy-first AI-powered chatbot and safety resource locator. It is built to help users safely search for support services, local crisis hotlines, and articles regarding domestic violence, emotional abuse, harassment, cyberbullying, stalking, toxic relationships, and personal safety concerns.

Conversations about safety are deeply personal and sensitive. By running **100% offline**, SafePath AI guarantees that no conversation data, personal questions, or uploaded documents are sent to external cloud servers, preventing tracking, profiling, or privacy leaks.

---

## 🚀 Key Value Propositions

1. **Absolute Privacy**: No cloud APIs, no tracking cookies, and no internet connection required. All user query logs, chat history, and safety assessment results reside strictly on the user's host machine.
2. **Zero Operating Cost**: Zero third-party LLM API subscription or licensing fees. It runs on local CPU hardware.
3. **Resilience & Offline Availability**: Provides access to critical safety guides and emergency contacts even in remote areas or during connectivity outages.
4. **High-Fidelity RAG Pipeline**: Combines semantic search via ChromaDB vector database with an offline LLM (TinyLlama) and intelligent fallback templates.

---

## 🛠️ Technology Stack

- **Backend Framework**: [FastAPI](https://fastapi.tiangolo.com/) (Python 3.10 / 3.11) - Handles asynchronous API routing and server-side templates.
- **Frontend Layer**: HTML5 + Vanilla CSS3 (Custom Glassmorphism UI) + [Jinja2 Templates](https://jinja.palletsprojects.com/) + [HTMX](https://htmx.org/) (for single-page feel AJAX updates without writing complex JavaScript).
- **Relational Storage**: SQLite + [SQLAlchemy ORM](https://www.sqlalchemy.org/) - Handles structured records (chat history, bookmarks, emergency steps, assessments, resources, and articles).
- **Vector Storage**: [ChromaDB](https://www.trychroma.com/) - Serves as the offline semantic search database for the RAG pipeline.
- **Local AI Embedding Engine**: PyTorch + Sentence-Transformers (`all-MiniLM-L6-v2` model generating 384-dimensional dense vectors).
- **Local Text Generation**: HuggingFace Transformers (`TinyLlama-1.1B-Chat-v1.0` loading directly into RAM, running locally on CPU).
- **Document Parsing**: `pypdf` (extracts text from uploaded PDF files safely).
- **Testing**: `pytest` for unit/integration tests.
- **Containerization**: Docker & Docker Compose.

---

## 📐 System Architecture & Workflow

### Component Architecture
The following diagram illustrates how the frontend templates, FastAPI server, local AI frameworks, SQLite database, and ChromaDB vector store interact:

```mermaid
graph TD
    subgraph Client [Client Browser]
        A[Glassmorphic HTML5 / CSS UI]
        B[HTMX AJAX Actions]
    end

    subgraph Backend [FastAPI Server]
        C[FastAPI Routes & Middlewares]
        D[AI Intent & Text Generation Service]
        E[RAG Embedding & Vector Service]
        F[Database CRUD Services]
    end

    subgraph Storage [Local Storage Layer]
        G[(SQLite DB: relational tables)]
        H[(ChromaDB: Vector database)]
        I[FileSystem Uploads folder]
    end

    subgraph AI [Local ML Models]
        J[TinyLlama-1.1B-Chat LLM]
        K[all-MiniLM-L6-v2 Embeddings]
    end

    A <-->|HTTP Requests / HTML Fragments| C
    C <--> F
    C <--> D
    D <--> E
    E <--> H
    F <--> G
    D <--> J
    E <--> K
    C --> I
```

### Chatbot Message Processing Pipeline
When a user sends a message to the chatbot, the backend executes the following logic step-by-step:

```mermaid
graph TD
    A[User Types Message] --> B[POST request to /chat/message]
    B --> C{Contains Emergency Keywords?}
    
    C -- Yes (Crisis Triggered) --> D[Bypasses LLM/RAG. Returns Crisis Helpline Info instantly]
    C -- No --> E[Load last 15 conversation messages from SQLite]
    
    E --> F[Convert current query to embedding vector]
    F --> G[Query ChromaDB for top 2 relevant documents]
    G --> H{Is LLM Generation Mode Enabled?}
    
    H -- Yes --> I[Construct chat prompt: Context + History + Query]
    I --> J[Generate response using TinyLlama model on CPU]
    J --> K[Format markdown text response]
    
    H -- No (Presentation Mode) --> L[Use Fallback Template: Format retrieved chunks directly]
    L --> K
    
    K --> M[Append safety disclaimer & save chat message to SQLite]
    M --> N[Return final response HTML bubble to browser via HTMX]
```

### Document Ingestion & RAG Ingestion Pipeline
When an administrator uploads documents through the Control Center, they are processed offline as follows:

```mermaid
graph TD
    A[Admin uploads PDF or TXT metadata] --> B{Check File Format}
    B -- .pdf --> C[Extract text contents using pypdf]
    B -- .txt --> D[Read plain text contents]
    
    C --> E[Clean text: collapse extra whitespace/newlines]
    D --> E
    
    E --> F[Split text: sliding window 500-char chunks, 100-char overlap]
    F --> G[Generate embeddings using local sentence-transformers]
    G --> H[Upload chunks and vectors to ChromaDB collection]
    H --> I[Store file meta, chunk count, and filepath in SQLite]
```

---

## 🗄️ Database Relational Schema

SQLite maintains the structured relational database of the system. The schema consists of eight distinct models:

```mermaid
erDiagram
    chat_sessions ||--o{ chat_messages : "contains (1:N, cascade delete)"
    resources ||--o{ bookmarked_resources : "bookmarked (1:N, cascade delete)"
    
    chat_sessions {
        int id PK
        string title
        datetime created_at
    }
    chat_messages {
        int id PK
        int session_id FK
        string role
        text message
        datetime created_at
    }
    resources {
        int id PK
        string title
        string category
        text description
        string contact_info
        string website
    }
    bookmarked_resources {
        int id PK
        int resource_id FK
        datetime created_at
    }
    articles {
        int id PK
        string title
        string category
        text content
        datetime created_at
    }
    knowledge_documents {
        int id PK
        string title
        string filename
        string file_type
        int chunk_count
        datetime upload_date
    }
    safety_assessments {
        int id PK
        text answers_json
        int score
        string result_concern
        datetime created_at
    }
    emergency_guidance {
        int id PK
        string title
        text content
        int step_order
    }
```

1. **`chat_sessions`**: Tracks active chat instances. Automatically generates a session title from the first message.
2. **`chat_messages`**: Stores individual text bubbles in a session. Linked via `session_id` using **`ON DELETE CASCADE`** so that deleting a chat session automatically purges its entire message history.
3. **`resources`**: Stores helpline catalogs, local community shelters, counseling services, and support phone numbers categorized by threat type (e.g. domestic violence, harassment).
4. **`bookmarked_resources`**: Relational join table mapping bookmarks. When resources are deleted, bookmarks are removed automatically via cascade paths.
5. **`articles`**: Contains static safety education articles, advice, and tips.
6. **`knowledge_documents`**: Records files parsed and indexed in the vector store. Deleting a document from SQLite triggers a file-delete command in the local filesystem and deletes all associated vectors inside ChromaDB.
7. **`safety_assessments`**: Stores the score, concern levels (Low, Moderate, High), and answers to the anonymous 5-question safety screener questionnaire.
8. **`emergency_guidance`**: Stores immediate safety checklist steps, sorted dynamically by order.

---

## 📂 Directory Structure

```
chat_bot/
├── README.md                  # Main root documentation (this file)
├── how_to_run.txt             # Setup guidelines for clean environments
├── presentation_guide.txt     # Study materials & examiners cheat sheet
├── .gitignore                 # Target file extensions and directory filters
│
└── safepath_ai/               # Application folder
    ├── app.py                  # Main initialization (database seeds, configs, logging)
    ├── config.py               # Paths, thread setups, and LLM configuration keys
    ├── database.py             # SQLite setup, Session Local config, Base model class
    ├── Dockerfile              # Docker container setup
    ├── docker-compose.yml      # Multi-service setup config
    ├── requirements.txt        # Backend dependencies
    ├── project_memory.txt      # Chronological developer log
    │
    ├── models/                 # Database schema models
    │   ├── __init__.py         # Aggregate models export
    │   ├── chat.py             # ChatSession & ChatMessage
    │   ├── resource.py         # Resource directory
    │   ├── article.py          # Articles & information content
    │   ├── knowledge.py        # Uploaded knowledge files details
    │   ├── bookmark.py         # BookmarkedResource join table
    │   ├── assessment.py       # Safety Assessment results
    │   └── emergency.py        # Emergency Guidance checklist steps
    │
    ├── routes/                 # FastAPI controllers (HTML & HTMX routers)
    │   ├── admin.py            # Upload parser, document deletion, editor dashboard
    │   ├── chat.py             # Chat creation, history, deletes, search, export
    │   └── resources.py        # Directory search, article reader, bookmarks, safety checks
    │
    ├── services/               # Application services
    │   ├── ai_service.py       # Intent-matching, prompt formatting, LLM/Template outputs
    │   ├── rag_service.py      # ChromaDB collections management & embedding generation
    │   └── resource_service.py # SQLite CRUD operations and helpers
    │
    ├── templates/              # Jinja2 HTML Pages (Glassmorphic style)
    │   ├── base.html           # Base layout containing header, styles, and navbar
    │   ├── index.html          # Homepage
    │   ├── chat.html           # Conversation screen with sidebar & active message panel
    │   ├── chat_search.html    # Archive search for past discussions
    │   ├── history.html        # Centralized Chat Sessions manager dashboard
    │   ├── resources.html      # Community helpline/agency directory
    │   ├── resources_search.html # HTMX search wrapper for resource items
    │   ├── bookmarks.html      # Bookmarks control board
    │   ├── articles.html       # Educational articles library
    │   ├── article_detail.html # Article viewing layout
    │   ├── emergency.html      # Immediate safety tips checklist
    │   ├── safety_check.html   # Assessment questionnaire form
    │   ├── safety_check_result.html # Questionnaire score reporting
    │   ├── admin.html          # Upload control board & document tracker
    │   ├── admin_ai_debug.html # Model diagnostics controller
    │   ├── admin_edit_article.html # Article editor CRUD form
    │   ├── admin_edit_resource.html # Resource editor CRUD form
    │   ├── knowledge_search.html # Semantic query diagnostic test interface
    │   └── partials/           # Tiny partial snippets swapped dynamically via HTMX
    │       ├── chat_bubbles.html
    │       ├── sidebar_list.html
    │       ├── resource_list.html
    │       ├── resource_search_results.html
    │       ├── article_list.html
    │       ├── knowledge_list.html
    │       └── search_results.html
    │
    ├── static/
    │   └── style.css           # CSS design rules (gradients, glowing lights, glassmorphism)
    │
    ├── tests/                  # Automated Pytest suite
    │   ├── __init__.py
    │   ├── test_database.py    # Database connection test
    │   ├── test_ai_service.py  # Intent bypass, disclaimer rendering, local runners
    │   ├── test_chat.py        # Session title generation, exports, deletes
    │   ├── test_rag.py         # Reading overlapping chunks, collection rebuild, file deletes
    │   └── test_features.py    # Assessment scoring, emergency seeding, resource search, bookmarks
    │
    ├── chroma_db/              # Persistent local vector collection files
    ├── uploads/                # Physical PDF and TXT file storage directory
    └── logs/                   # System audit logs
```

---

## 📥 Local Installation & Setup

Follow these steps to set up and run SafePath AI locally.

### 1. Prerequisites
- **Python**: Version **3.10** or **3.11** installed. (Ensure you check the box **"Add Python to PATH"** during installation).
- **pip** (usually bundled with Python).

### 2. Configure Your Environment
Open your shell (PowerShell on Windows, Terminal on Mac/Linux) and run the following:

```bash
# Navigate into the project folder
cd "C:\Users\YourName\Documents\chat_bot"

# Create a virtual environment
python -m venv venv

# Activate the virtual environment
# Windows (PowerShell):
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\venv\Scripts\Activate.ps1

# Windows (Command Prompt):
.\venv\Scripts\activate.bat

# Mac / Linux:
source venv/bin/activate
```
*(Once activated, you will see `(venv)` prefixed on your terminal prompt).*

### 3. Install Dependencies
```bash
# Navigate to the safepath_ai folder
cd safepath_ai

# Install Python modules
pip install -r requirements.txt
```
*Note: Installing dependencies downloads machine-learning models and frameworks (like PyTorch, transformers, sentence-transformers, and ChromaDB), which can take several minutes depending on your internet connection.*

---

## 🏃 Running the Application

### 1. Run the Development Server
From the `safepath_ai` folder, start the uvicorn development server:
```bash
python -m uvicorn app:app --reload --port 8000
```
Open your browser and navigate to **`http://127.0.0.1:8000`** to view the app.

### 2. Run in CPU-Friendly Mode (Instant Response Mode)
Large Language Models running locally on standard computer processors (CPUs) can take 30–60 seconds per response. During presentations or viva sessions, you can run the app in **Instant Fallback Mode**, which bypasses LLM text generation and constructs accurate template answers from RAG chunks in <0.2 seconds.

- **Windows (PowerShell)**:
  ```powershell
  $env:SAFEPATH_USE_LLM="False"
  python -m uvicorn app:app --reload --port 8000
  ```
- **Windows (Command Prompt)**:
  ```cmd
  set SAFEPATH_USE_LLM=False
  python -m uvicorn app:app --reload --port 8000
  ```
- **Mac / Linux**:
  ```bash
  export SAFEPATH_USE_LLM=False
  python -m uvicorn app:app --reload --port 8000
  ```

---

## 🧪 Testing

To run the full suite of automated unit and integration tests:
```bash
# Ensure virtualenv is active and navigate to the application folder
cd safepath_ai
pytest
```

---

## 🐳 Docker Deployment

To deploy SafePath AI inside a persistent container environment:

```bash
# Navigate to the safepath_ai folder (where docker-compose.yml resides)
cd safepath_ai

# Build and start services in detached mode
docker-compose up --build -d

# Check running status
docker-compose ps

# Stop the services
docker-compose down
```
When running via Docker, the database states, logs, file uploads, and ChromaDB collections are preserved across restarts via Docker volumes.

---

## ⚙️ Under-the-Hood Optimizations

- **Max Generation Tokens (150)**: Reduced from 400. LLM text generation on CPU is slow. Restricting responses to 150 tokens speeds up generation speed by 60% while returning concise, focused safety advice.
- **RAG Chunk Limit (2)**: Prompt lengths are constrained by retrieving only the top 2 matching document segments, reducing memory consumption.
- **Thread Tuning**: FastAPI automatically configures PyTorch's internal CPU computation thread limits to match the computer's physical core count. This ensures optimal vector mathematics execution without overloading the host CPU.
- **Embedding Conflict Solver**: If the vector database's embedding dimensions mismatch (e.g., if you swap embedding model versions), the application automatically catches the initialization exception, safely purges the local database collection, and regenerates embeddings from scratch to prevent application crashes.

---

## 💬 Examiner Q&A Cheat Sheet (Presentation Prep)

### Q1: What is the main difference between SQLite and ChromaDB?
* **SQLite** is a relational database. It stores structured information such as chat histories, settings, bookmarks, and emergency lists.
* **ChromaDB** is a vector database. It stores numerical vectors (embeddings) generated from document chunks. It is used to perform semantic search to find matching safety context for chatbot prompts.

### Q2: How does Retrieval-Augmented Generation (RAG) work in this app?
1. The user asks a question, e.g., *"How do I stop someone from cyberbullying me?"*
2. The system converts the text into a 384-dimensional mathematical vector (embedding) using `all-MiniLM-L6-v2`.
3. ChromaDB performs semantic similarity search to find matching articles or uploaded documents.
4. The system injects these retrieved snippets into the prompt sent to the LLM (TinyLlama) as factual reference material.
5. The LLM generates a response based on this injected context rather than fabricating/hallucinating a response.

### Q3: How is the chat history handled?
The system queries SQLite for the last 15 messages matching the current chat session. These messages are appended to the prompt as historic interaction context so the LLM remembers what was previously discussed during the session.

### Q4: Why did you choose HTMX over frameworks like React or Vue?
HTMX enables AJAX updates, dynamic insertions, and partial deletions directly from HTML markup (e.g., `<button hx-delete="...">`) without compiling JavaScript bundles, installing massive node_modules packages, or configuring routing engines.

### Q5: What is the purpose of the fallback engine?
If a local computer lacks GPU acceleration and LLM text generation is too slow or CPU-bound, turning off LLM generation via environment variables instructs the chatbot to format the matching RAG document chunks directly into structured, responsive markdown templates. This generates a safe, helpful response in less than 0.2 seconds.

---

## 📄 License
This project is licensed under the MIT License - see the project details for licensing rights.
