import os
import logging
from safepath_ai.config import CHROMA_DB_DIR

logger = logging.getLogger("safepath_ai")

# Initialize ChromaDB client and embedding function
chroma_client = None
collection = None
use_fallback = False

chromadb_error = None

try:
    import chromadb
    from chromadb.utils import embedding_functions
    
    chroma_client = chromadb.PersistentClient(path=CHROMA_DB_DIR)
    
    # Configure the local sentence-transformer embedding function
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
    
    try:
        collection = chroma_client.get_or_create_collection(
            name="safepath_knowledge_base",
            embedding_function=emb_fn
        )
    except ValueError as val_err:
        if "embedding function" in str(val_err).lower() or "conflict" in str(val_err).lower():
            try:
                chroma_client.delete_collection(name="safepath_knowledge_base")
            except Exception:
                pass
            collection = chroma_client.get_or_create_collection(
                name="safepath_knowledge_base",
                embedding_function=emb_fn
            )
        else:
            raise val_err
    logger.info("ChromaDB successfully initialized with SentenceTransformer(all-MiniLM-L6-v2).")
except Exception as e:
    chromadb_error = e
    logger.error(f"ChromaDB initialization failed: {e}. Falling back to database keyword matching.")
    use_fallback = True


def extract_text_from_file(file_path: str, file_type: str) -> str:
    """
    Extract text from PDF or TXT files.
    """
    text = ""
    try:
        if file_type.lower() == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            text_parts = []
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            text = "\n".join(text_parts)
            logger.info(f"Extracted {len(reader.pages)} pages from PDF file: {file_path}")
        else:
            # Fallback to plain text
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            logger.info(f"Extracted plain text file: {file_path}")
    except Exception as e:
        logger.error(f"Error extracting text from file {file_path}: {e}")
    return text


def clean_text(text: str) -> str:
    """
    Clean extracted text by removing extra whitespaces.
    """
    if not text:
        return ""
    # Replace multiple spaces/newlines with a single space
    cleaned = " ".join(text.split())
    return cleaned


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list:
    """
    Split text into overlapping chunks.
    """
    chunks = []
    if not text:
        return chunks
    
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunks.append(text[start:end])
        # Move start forward by stride (chunk_size - overlap)
        start += chunk_size - overlap
        if start >= text_len - overlap:
            break
            
    return chunks


def index_knowledge_document(doc_id: int, title: str, filename: str, file_path: str, file_type: str) -> int:
    """
    Extract text, clean, chunk, generate embeddings, and store in ChromaDB.
    Returns the number of chunks indexed.
    """
    if use_fallback or collection is None:
        logger.warning(f"ChromaDB not active, skipping indexing for document {doc_id}.")
        return 0
    
    # 1. Extract
    text = extract_text_from_file(file_path, file_type)
    if not text:
        logger.warning(f"No text extracted from document {doc_id}.")
        return 0
        
    # 2. Clean
    cleaned = clean_text(text)
    
    # 3. Chunk
    chunks = chunk_text(cleaned)
    if not chunks:
        logger.warning(f"No chunks created from document {doc_id}.")
        return 0
        
    # 4. Embeddings & Insertion
    ids = [f"kdoc_{doc_id}_chunk_{i}" for i in range(len(chunks))]
    metadatas = [{
        "document_id": doc_id,
        "title": title,
        "filename": filename,
        "chunk_index": i,
        "type": "knowledge_document"
    } for i in range(len(chunks))]
    
    try:
        # ChromaDB generates embeddings using emb_fn automatically during add()
        collection.add(
            documents=chunks,
            metadatas=metadatas,
            ids=ids
        )
        logger.info(f"Indexed document {doc_id} ('{title}') with {len(chunks)} chunks in ChromaDB.")
        return len(chunks)
    except Exception as e:
        logger.error(f"Error storing document {doc_id} chunks in ChromaDB: {e}")
        return 0


def delete_knowledge_document_from_chroma(doc_id: int) -> bool:
    """
    Delete all chunks matching the document ID from ChromaDB.
    """
    if use_fallback or collection is None:
        return False
    try:
        # Note: ChromaDB supports filtering delete calls by metadata
        collection.delete(where={"document_id": doc_id})
        logger.info(f"Deleted all ChromaDB entries for document_id {doc_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting knowledge document {doc_id} from ChromaDB: {e}")
        return False


def query_knowledge_base(query_text: str, n_results: int = 3):
    """
    Query the ChromaDB collection. Returns a list of dictionaries with content, metadata, and distance.
    """
    if use_fallback or collection is None:
        logger.warning("Querying RAG knowledge base using fallback (empty results).")
        return []
    
    try:
        results = collection.query(
            query_texts=[query_text],
            n_results=n_results
        )
        
        parsed_results = []
        if results and results.get("documents") and len(results["documents"]) > 0:
            docs = results["documents"][0]
            metas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(docs)
            ids = results["ids"][0]
            distances = results["distances"][0] if results.get("distances") else [0.0] * len(docs)
            
            for doc, meta, doc_id, dist in zip(docs, metas, ids, distances):
                parsed_results.append({
                    "id": doc_id,
                    "content": doc,
                    "metadata": meta,
                    "distance": dist
                })
        return parsed_results
    except Exception as e:
        logger.error(f"Error querying ChromaDB: {e}")
        return []


def index_document(doc_id: str, text: str, metadata: dict):
    """
    Index a legacy resources/articles document in ChromaDB.
    """
    if use_fallback or collection is None:
        return False
    try:
        collection.upsert(
            documents=[text],
            metadatas=[metadata],
            ids=[doc_id]
        )
        logger.info(f"Indexed document {doc_id} in ChromaDB.")
        return True
    except Exception as e:
        logger.error(f"Error indexing document {doc_id} in ChromaDB: {e}")
        return False


def delete_document(doc_id: str):
    """
    Delete a legacy resources/articles document from ChromaDB.
    """
    if use_fallback or collection is None:
        return False
    try:
        collection.delete(ids=[doc_id])
        logger.info(f"Deleted document {doc_id} from ChromaDB.")
        return True
    except Exception as e:
        logger.error(f"Error deleting document {doc_id} from ChromaDB: {e}")
        return False
