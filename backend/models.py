import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Boolean, Text, DateTime, ForeignKey, JSON
from pgvector.sqlalchemy import Vector
from backend.db import Base


class Repository(Base):
    __tablename__ = "repositories"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    url = Column(String(512), nullable=False)
    name = Column(String(255), nullable=False)
    branch = Column(String(128), default="main")
    stage = Column(String(32), default="cloning")  # cloning|parsing|graphing|embedding|skipped|done|error
    embedding_status = Column(String(32), default="pending")  # pending|running|done|skipped
    embedding_dimension = Column(Integer, nullable=True)
    progress = Column(Integer, default=0)
    files_count = Column(Integer, default=0)
    functions_count = Column(Integer, default=0)
    message = Column(Text, default="Queued for indexing")
    error_code = Column(String(64), nullable=True)  # invalid_url|private_repo|too_large|parse_failed
    tech_stack = Column(JSON, default=list)
    graph_data = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class RepoComponent(Base):
    __tablename__ = "repo_components"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    repo_id = Column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    node_id = Column(String(128), nullable=False)
    name = Column(String(255), nullable=False)
    label = Column(String(128), nullable=False)
    node_type = Column(String(64), nullable=False)  # frontend|api|service|database|cache|queue|library
    path = Column(String(512), nullable=True)
    inferred = Column(Boolean, default=False)
    grouped = Column(Boolean, default=False)
    member_files = Column(JSON, default=list)
    evidence = Column(JSON, default=list)
    files_count = Column(Integer, default=0)
    functions_count = Column(Integer, default=0)
    language = Column(String(64), default="TypeScript")
    icon = Column(String(64), default="box")
    color = Column(String(32), default="#a5b4fc")
    top_files = Column(JSON, default=list)
    key_files = Column(JSON, default=list)
    routes = Column(JSON, default=list)
    db_models = Column(JSON, default=list)
    description = Column(Text, default="")


class RepoChunk(Base):
    __tablename__ = "repo_chunks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    repo_id = Column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    component_id = Column(String(128), index=True, nullable=False)
    file_path = Column(String(1024), nullable=False)
    symbol_name = Column(String(255), nullable=False)
    chunk_type = Column(String(64), default="function")  # function|class
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    # Unconstrained pgvector column so any dynamically detected dimension (768, 1024, 1536, 3072) is stored directly
    embedding = Column(Vector(), nullable=True)


class RepoEdge(Base):
    __tablename__ = "repo_edges"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    repo_id = Column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    source = Column(String(128), nullable=False)
    target = Column(String(128), nullable=False)
    label = Column(String(255), nullable=False)
    symbols = Column(JSON, default=list)
    source_file = Column(String(512), default="")
    target_file = Column(String(512), default="")
    evidence = Column(JSON, default=list)  # [{source_file, source_line, target_file, target_line, symbol}]


class RepoFile(Base):
    __tablename__ = "repo_files"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    repo_id = Column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    path = Column(String(1024), nullable=False, index=True)
    is_dir = Column(Integer, default=0)  # 0 or 1
    size = Column(Integer, default=0)
    functions_count = Column(Integer, default=0)
    language = Column(String(64), default="")
    content = Column(Text, nullable=True)
    metadata_json = Column(JSON, default=dict)
