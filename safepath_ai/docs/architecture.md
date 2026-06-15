# SafePath AI - Software Architecture

This document describes the software design patterns and architectural structure of SafePath AI.

## Architectural Design Pattern
The project follows a **Service-Oriented Model-View-Controller (MVC) architecture**:
1. **Models (SQLAlchemy):** Represents the data models stored in the SQLite database (`safepath_ai/models/`).
2. **Views (Jinja2 + HTMX):** The web pages rendered to the client (`safepath_ai/templates/`). HTMX serves as a dynamic controller for rendering layout updates without page reloads.
3. **Controllers/Routers (FastAPI Routers):** Maps HTTP request paths to application logic (`safepath_ai/routes/`).
4. **Services (Business Logic Layer):** Separates core algorithm calculations and DB operations from requests (`safepath_ai/services/`).

```mermaid
graph TD
    Client[Browser Client + HTMX] -->|HTTP Requests| Router[FastAPI Routers]
    Router -->|Renders| Jinja[Jinja2 Templates]
    Router -->|Calls| Services[Services Layer]
    Services -->|Queries| SQLite[(SQLite Database)]
    Services -->|Syncs & Search| Chroma[(ChromaDB Vector Store)]
    Jinja -->|Sends HTML| Client
```

## Local Retrieval-Augmented Generation (RAG) Flow
When resources and articles are added through the Admin Panel, the data undergoes dual persistence:
1. **SQLite Database:** The primary system of record for structured relational information.
2. **ChromaDB Vector Store:** The text is transformed into local embeddings and indexed.

When a user chats with the AI Bot:
1. The bot runs a keyword detector to prioritize high-risk crisis keywords.
2. The user query is sent to ChromaDB via the `rag_service`.
3. Closest matching resources or safety guides are retrieved.
4. The chatbot synthesizes an empathetic response formatted in Markdown, incorporating the local resources found.
