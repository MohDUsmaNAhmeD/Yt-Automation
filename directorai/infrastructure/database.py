import os
from sqlalchemy import create_engine, Column, String, Text, DateTime, JSON
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.sql import func
from directorai.infrastructure.config import get_settings

Base = declarative_base()

class ProjectState(Base):
    """
    Persists the overall state of a project to allow for resume capability.
    This acts as the 'Project Brain' storage.
    """
    __tablename__ = "project_state"
    
    id = Column(String, primary_key=True, index=True)
    title = Column(String, nullable=True)
    status = Column(String, default="initialized") # initialized, analyzing, planning, searching, downloading, completed
    data = Column(JSON, comment="JSON payload of the current progress (beats, plans, etc.)")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

def get_engine(db_path: str):
    """Returns an SQLAlchemy engine for the given SQLite path."""
    return create_engine(f"sqlite:///{db_path}", echo=False)

def setup_database(project_id: str) -> sessionmaker:
    """
    Initializes a SQLite database specific to a project inside the workspace.
    Returns a configured sessionmaker.
    """
    settings = get_settings()
    project_dir = os.path.join(settings.workspace_dir, project_id)
    os.makedirs(project_dir, exist_ok=True)
    
    db_path = os.path.join(project_dir, f"{project_id}.db")
    engine = get_engine(db_path)
    
    # Create tables if they don't exist
    Base.metadata.create_all(engine)
    
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionLocal
