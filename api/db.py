import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://repoatlas:repoatlas@localhost:5433/repoatlas",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        inspector = inspect(conn)
        tables = set(inspector.get_table_names())
        needs_recreate = False
        if "repo_edges" in tables:
            edge_cols = {c["name"] for c in inspector.get_columns("repo_edges")}
            if "evidence" not in edge_cols:
                needs_recreate = True
        if "repositories" in tables:
            repo_cols = {c["name"] for c in inspector.get_columns("repositories")}
            if "embedding_dimension" not in repo_cols:
                needs_recreate = True
        if needs_recreate:
            conn.execute(text("DROP TABLE IF EXISTS repo_chunks CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS repo_edges CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS repo_components CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS repo_files CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS repositories CASCADE"))
    from api import models  # noqa: F401
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
