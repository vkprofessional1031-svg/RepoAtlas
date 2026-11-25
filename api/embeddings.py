import os
from typing import List, Optional
import httpx
from dotenv import load_dotenv

load_dotenv()

MODEL_DIMENSIONS = {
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


def get_embedding_config() -> dict:
    provider = os.getenv("EMBEDDING_PROVIDER", "openai").strip().lower()
    model = os.getenv("EMBEDDING_MODEL", "").strip()
    if not model:
        model = "voyage-code-3" if provider == "voyage" else "text-embedding-3-small"
    api_key = (
        os.getenv("EMBEDDING_API_KEY", "").strip()
        or (os.getenv("VOYAGE_API_KEY", "").strip() if provider == "voyage" else os.getenv("OPENAI_API_KEY", "").strip())
    )
    dim = MODEL_DIMENSIONS.get(model, 1536)
    return {
        "provider": provider,
        "model": model,
        "api_key": api_key,
        "dimension": dim,
        "enabled": bool(api_key and provider in ("openai", "voyage")),
    }


def get_embedding_dimension() -> int:
    return get_embedding_config()["dimension"]


def embed_texts(texts: List[str]) -> Optional[List[List[float]]]:
    cfg = get_embedding_config()
    if not cfg["enabled"] or not texts:
        return None

    provider = cfg["provider"]
    model = cfg["model"]
    api_key = cfg["api_key"]

    results: List[List[float]] = []
    batch_size = 64

    with httpx.Client(timeout=30.0) as client:
        for i in range(0, len(texts), batch_size):
            batch = [t[:8000] if t else " " for t in texts[i : i + batch_size]]
            if provider == "openai":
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
                results.extend(item["embedding"] for item in data_sorted)
            elif provider == "voyage":
                resp = client.post(
                    "https://api.voyageai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"input": batch, "model": model, "input_type": "document"},
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
                results.extend(item["embedding"] for item in data)

    return results
