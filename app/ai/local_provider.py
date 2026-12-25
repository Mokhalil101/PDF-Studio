"""Ollama runtime on this computer."""
from app.ai.ai_provider import AIProvider, http_json, is_loopback
from app.utils.validators import UserError


class LocalProvider(AIProvider):
    name = "local"

    def __init__(self, url, model, embed_model=""):
        self.url, self.model, self.embed_model = url.rstrip("/"), model, embed_model
        # a remote host or an Ollama "cloud" model sends content off this computer
        self.offline = is_loopback(url) and "cloud" not in model and "cloud" not in embed_model

    def chat(self, system, messages):
        data = http_json(self.url + "/api/chat", {
            "model": self.model, "stream": False, "options": {"temperature": 0.1, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, *messages]})
        try:
            return data["message"]["content"].strip()
        except (KeyError, TypeError, AttributeError):
            raise UserError("The local model returned no answer") from None

    def embed(self, texts):
        if not self.embed_model:
            return None
        data = http_json(self.url + "/api/embed", {"model": self.embed_model, "input": texts})
        return data.get("embeddings")

    def status(self):
        names = [m.get("name", "") for m in http_json(self.url + "/api/tags", timeout=5).get("models", [])]
        if not any(n == self.model or n.split(":")[0] == self.model for n in names):
            raise UserError(f"Ollama is running but the model '{self.model}' is not installed")
        return "Ready"
