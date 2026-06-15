import logging
from sqlalchemy.orm import Session
from safepath_ai.models.resource import Resource
from safepath_ai.models.article import Article
from safepath_ai.services.rag_service import index_document, delete_document

logger = logging.getLogger("safepath_ai")

# ----------------- Resource CRUD -----------------

def create_resource(db: Session, title: str, category: str, description: str, contact_info: str = None, website: str = None):
    try:
        resource = Resource(
            title=title,
            category=category,
            description=description,
            contact_info=contact_info,
            website=website
        )
        db.add(resource)
        db.commit()
        db.refresh(resource)
        logger.info(f"Resource '{title}' created in SQLite with ID {resource.id}.")
        
        # Index in ChromaDB
        doc_id = f"resource_{resource.id}"
        text = f"Category: {category}\nTitle: {title}\nDescription: {description}"
        metadata = {
            "type": "resource",
            "title": title,
            "category": category,
            "contact_info": contact_info or "N/A",
            "website": website or "N/A"
        }
        index_document(doc_id, text, metadata)
        
        return resource
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating resource: {e}")
        raise e

def get_resources(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Resource).offset(skip).limit(limit).all()

def get_resource_by_id(db: Session, resource_id: int):
    return db.query(Resource).filter(Resource.id == resource_id).first()

def delete_resource_by_id(db: Session, resource_id: int):
    try:
        resource = get_resource_by_id(db, resource_id)
        if resource:
            db.delete(resource)
            db.commit()
            logger.info(f"Resource ID {resource_id} deleted from SQLite.")
            # Delete from ChromaDB
            delete_document(f"resource_{resource_id}")
            return True
        return False
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting resource: {e}")
        raise e


# ----------------- Article CRUD -----------------

def create_article(db: Session, title: str, category: str, content: str):
    try:
        article = Article(
            title=title,
            category=category,
            content=content
        )
        db.add(article)
        db.commit()
        db.refresh(article)
        logger.info(f"Article '{title}' created in SQLite with ID {article.id}.")
        
        # Index in ChromaDB
        doc_id = f"article_{article.id}"
        text = f"Category: {category}\nTitle: {title}\nContent: {content}"
        metadata = {
            "type": "article",
            "title": title,
            "category": category
        }
        index_document(doc_id, text, metadata)
        
        return article
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating article: {e}")
        raise e

def get_articles(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Article).offset(skip).limit(limit).all()

def get_article_by_id(db: Session, article_id: int):
    return db.query(Article).filter(Article.id == article_id).first()

def delete_article_by_id(db: Session, article_id: int):
    try:
        article = get_article_by_id(db, article_id)
        if article:
            db.delete(article)
            db.commit()
            logger.info(f"Article ID {article_id} deleted from SQLite.")
            # Delete from ChromaDB
            delete_document(f"article_{article_id}")
            return True
        return False
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting article: {e}")
        raise e


def update_resource(db: Session, resource_id: int, title: str, category: str, description: str, contact_info: str = None, website: str = None):
    try:
        resource = get_resource_by_id(db, resource_id)
        if not resource:
            return None
        
        resource.title = title
        resource.category = category
        resource.description = description
        resource.contact_info = contact_info
        resource.website = website
        
        db.commit()
        db.refresh(resource)
        logger.info(f"Resource ID {resource_id} updated in SQLite.")
        
        # Update/upsert in ChromaDB
        doc_id = f"resource_{resource.id}"
        text = f"Category: {category}\nTitle: {title}\nDescription: {description}"
        metadata = {
            "type": "resource",
            "title": title,
            "category": category,
            "contact_info": contact_info or "N/A",
            "website": website or "N/A"
        }
        index_document(doc_id, text, metadata)
        
        return resource
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating resource: {e}")
        raise e


def update_article(db: Session, article_id: int, title: str, category: str, content: str):
    try:
        article = get_article_by_id(db, article_id)
        if not article:
            return None
            
        article.title = title
        article.category = category
        article.content = content
        
        db.commit()
        db.refresh(article)
        logger.info(f"Article ID {article_id} updated in SQLite.")
        
        # Update/upsert in ChromaDB
        doc_id = f"article_{article.id}"
        text = f"Category: {category}\nTitle: {title}\nContent: {content}"
        metadata = {
            "type": "article",
            "title": title,
            "category": category
        }
        index_document(doc_id, text, metadata)
        
        return article
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating article: {e}")
        raise e
