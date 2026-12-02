import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://repoatlas:repoatlas@localhost:5433/repoatlas",
).strip()
# Hosted Postgres (Supabase, Neon) gives "postgres://" or "postgresql://" URLs; use the psycopg 3 driver.
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]

_engine_kwargs = {"pool_pre_ping": True}
# Supabase's transaction pooler (port 6543) doesn't support prepared statements.
if ":6543/" in DATABASE_URL:
    _engine_kwargs["connect_args"] = {"prepare_threshold": None}
# Serverless (Vercel): don't keep connections open between invocations.
if os.getenv("VERCEL"):
    _engine_kwargs["poolclass"] = NullPool

engine = create_engine(DATABASE_URL, **_engine_kwargs)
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
    from backend import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    global _initialized
    _initialized = True


_initialized = False


def get_db():
    # Serverless platforms may skip the app's startup hook, so make sure tables exist on first use.
    global _initialized
    if not _initialized:
        init_db()
        _initialized = True
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
