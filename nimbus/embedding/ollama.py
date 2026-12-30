import httpx
import numpy as np


class ModelError(RuntimeError):
    pass


class Ollama:
    def __init__(self, settings):
        self.settings = settings

    def request(self, endpoint, payload):
        try:
            response = httpx.post(f"{self.settings.model_url}/api/{endpoint}", json=payload, timeout=120)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelError("Ollama is unavailable. Start it and check that both configured models are installed.") from exc

    def embed(self, texts, *, query=False):
        prefix = "search_query: " if query else "search_document: "
        batches = []
        for start in range(0, len(texts), 24):
            data = self.request("embed", {"model": self.settings.embed_model,
                                         "input": [prefix + item for item in texts[start:start + 24]]})
            batch = np.asarray(data.get("embeddings"), dtype=np.float32)
            if batch.ndim != 2 or len(batch) != min(24, len(texts) - start) or not np.isfinite(batch).all():
                raise ModelError("Ollama returned invalid embeddings.")
            norms = np.linalg.norm(batch, axis=1, keepdims=True)
            if (norms == 0).any():
                raise ModelError("Ollama returned an empty embedding.")
            batches.append(batch / norms)
        return np.concatenate(batches)

    def answer(self, messages):
        result = self.request("chat", {"model": self.settings.chat_model, "messages": messages,
                                      "format": "json", "stream": False,
                                      "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 320}})
        return result.get("message", {}).get("content", "")
