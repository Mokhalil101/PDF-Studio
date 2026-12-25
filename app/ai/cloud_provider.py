"""Optional cloud APIs: OpenAI-compatible or Anthropic. Content leaves this computer."""
from app.ai.ai_provider import AIProvider, http_json, is_loopback
from app.utils.validators import UserError

DEFAULT_URL = {"openai": "https://api.openai.com/v1", "anthropic": "https://api.anthropic.com/v1"}


class CloudProvider(AIProvider):
    name = "cloud"
    offline = False

    def __init__(self, kind, url, model, key, embed_model=""):
        self.kind = kind
        self.url = (url or DEFAULT_URL[kind]).rstrip("/")
        self.model, self.key, self.embed_model = model, key, embed_model

    def _headers(self):
        if not self.key:
            raise UserError("Add your API key in Settings")
        if not self.model:
            raise UserError("Enter the cloud model name in Settings")
        if not self.url.startswith("https://") and not is_loopback(self.url):
            raise UserError("Cloud addresses must use https://")
        if self.kind == "anthropic":
            return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        return {"Authorization": f"Bearer {self.key}"}

    def chat(self, system, messages):
        headers = self._headers()
        try:
            if self.kind == "anthropic":
                data = http_json(self.url + "/messages", {"model": self.model, "max_tokens": 4096,
                                 "system": system, "messages": messages}, headers)
                return "".join(b.get("text", "") for b in data["content"]).strip()
            data = http_json(self.url + "/chat/completions", {
                "model": self.model, "messages": [{"role": "system", "content": system}, *messages]}, headers)
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError):
            raise UserError("The cloud model returned no answer") from None

    def embed(self, texts):
        if not self.embed_model or self.kind != "openai":
            return None
        data = http_json(self.url + "/embeddings", {"model": self.embed_model, "input": texts}, self._headers())
        return [d["embedding"] for d in data["data"]]

    def status(self):
        self.chat("Reply with OK.", [{"role": "user", "content": "OK?"}])
        return "Ready"
