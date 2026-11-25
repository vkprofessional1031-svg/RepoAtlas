import os
from typing import List, Optional, Tuple
import httpx
from dotenv import load_dotenv

load_dotenv()

MODEL_DIMENSIONS = {
    # Ollama models
    "nomic-embed-text": 768,
    "nomic-embed-text:latest": 768,
    "mxbai-embed-large": 1024,
    "all-minilm": 384,
    # OpenAI models
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
    "text-embedding-ada-002": 1536,
    # Voyage models
    "voyage-code-2": 1536,
    "voyage-code-3": 1024,
    "voyage-3": 1024,
    "voyage-3-lite": 512,
    "voyage-2": 1024,
    "voyage-large-2": 1536,
}

_DETECTED_DIMENSION: Optional[int] = None


def get_llm_config() -> dict:
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    model = os.getenv("LLM_MODEL", "").strip()
    if not model:
        if provider == "ollama":
            model = "qwen2.5-coder:7b"
        elif provider == "openai":
            model = "gpt-4o"
        else:
            model = "claude-3-5-sonnet-20241022"
    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "").strip()
    return {
        "provider": provider,
        "model": model,
        "ollama_url": ollama_url,
        "api_key": api_key,
    }


def get_embedding_config() -> dict:
    provider = os.getenv("EMBEDDING_PROVIDER", "ollama").strip().lower()
    model = os.getenv("EMBEDDING_MODEL", "").strip()
    if not model:
        if provider == "ollama":
            model = "nomic-embed-text"
        elif provider == "voyage":
            model = "voyage-code-3"
        else:
            model = "text-embedding-3-small"
    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
    api_key = (
        os.getenv("EMBEDDING_API_KEY", "").strip()
        or (os.getenv("VOYAGE_API_KEY", "").strip() if provider == "voyage" else os.getenv("OPENAI_API_KEY", "").strip())
    )
    dim = _DETECTED_DIMENSION or MODEL_DIMENSIONS.get(model, 768 if provider == "ollama" else 1536)
    enabled = (provider == "ollama") or bool(api_key and provider in ("openai", "voyage"))
    return {
        "provider": provider,
        "model": model,
        "ollama_url": ollama_url,
        "api_key": api_key,
        "dimension": dim,
        "enabled": enabled,
    }


def get_embedding_dimension() -> int:
    return get_embedding_config()["dimension"]


def _apply_nomic_prefix(texts: List[str], model: str, input_type: str) -> List[str]:
    if "nomic" not in model.lower():
        return texts
    prefix = "search_query: " if input_type == "query" else "search_document: "
    out: List[str] = []
    for t in texts:
        if t.startswith("search_document: ") or t.startswith("search_query: "):
            out.append(t)
        else:
            out.append(f"{prefix}{t}")
    return out


def embed_texts(texts: List[str], input_type: str = "document") -> Tuple[Optional[List[List[float]]], int]:
    """
    Embeds a list of texts in batches using the configured provider (ollama, openai, voyage).
    Applies nomic prefixes ('search_document: ' for chunks, 'search_query: ' for queries) when using nomic models.
    Detects the actual vector dimension from the first response and returns (vectors, detected_dim).
    """
    global _DETECTED_DIMENSION
    cfg = get_embedding_config()
    if not cfg["enabled"] or not texts:
        return None, cfg["dimension"]

    provider = cfg["provider"]
    model = cfg["model"]
    api_key = cfg["api_key"]
    ollama_url = cfg["ollama_url"]

    prefixed_texts = _apply_nomic_prefix(texts, model, input_type)
    results: List[List[float]] = []
    detected_dim: int = cfg["dimension"]
    batch_size = 64

    with httpx.Client(timeout=60.0) as client:
        for i in range(0, len(prefixed_texts), batch_size):
            batch = [t[:6000] if t else " " for t in prefixed_texts[i : i + batch_size]]
            if provider == "ollama":
                resp = client.post(
                    f"{ollama_url}/api/embed",
                    json={"model": model, "input": batch},
                )
                resp.raise_for_status()
                embeddings = resp.json().get("embeddings", [])
                if embeddings and len(embeddings[0]) > 0:
                    detected_dim = len(embeddings[0])
                    _DETECTED_DIMENSION = detected_dim
                results.extend(embeddings)
            elif provider == "openai":
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"input": batch, "model": model},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                data_sorted = sorted(data, key=lambda x: x.get("index", 0))
                vecs = [item["embedding"] for item in data_sorted]
                if vecs and len(vecs[0]) > 0:
                    detected_dim = len(vecs[0])
                    _DETECTED_DIMENSION = detected_dim
                results.extend(vecs)
            elif provider == "voyage":
                resp = client.post(
                    "https://api.voyageai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"input": batch, "model": model, "input_type": input_type},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                vecs = [item["embedding"] for item in data]
                if vecs and len(vecs[0]) > 0:
                    detected_dim = len(vecs[0])
                    _DETECTED_DIMENSION = detected_dim
                results.extend(vecs)

    return results, detected_dim
