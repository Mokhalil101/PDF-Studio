"""Provider interface, HTTP helper and secure API key storage."""
import json
import urllib.error
import urllib.request
from urllib.parse import urlparse

from app.utils.validators import UserError

SERVICE = "PDFStudio"
_session_keys = {}


def is_loopback(url: str) -> bool:
    return (urlparse(url).hostname or "") in ("localhost", "127.0.0.1", "::1")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):     # never forward credentials or content elsewhere
        return None


def http_json(url, payload=None, headers=None, timeout=180):
    if urlparse(url).scheme not in ("http", "https"):
        raise UserError("The AI server address must start with http:// or https://")
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    handlers = [_NoRedirect] + ([urllib.request.ProxyHandler({})] if is_loopback(url) else [])
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        hint = {401: "check the API key", 403: "access denied", 404: "check the address and model name",
                429: "rate limit reached"}.get(exc.code, "server error")
        raise UserError(f"AI request failed: HTTP {exc.code} ({hint})") from None
    except (urllib.error.URLError, OSError):
        raise UserError("Cannot reach the AI server. Check that it is running and the address is correct") from None
    except ValueError:
        raise UserError("The AI server returned an unreadable response") from None


class AIProvider:
    name = "none"
    offline = True

    def chat(self, system: str, messages: list) -> str:
        raise NotImplementedError

    def embed(self, texts: list):
        return None

    def status(self) -> str:
        raise NotImplementedError


def set_api_key(key: str) -> bool:
    """Store in the OS credential vault. Returns False if only kept for this session."""
    _session_keys["cloud"] = key
    try:
        import keyring
        if key:
            keyring.set_password(SERVICE, "cloud", key)
        else:
            keyring.delete_password(SERVICE, "cloud")
        return True
    except Exception:
        return False


def get_api_key() -> str:
    if "cloud" in _session_keys:
        return _session_keys["cloud"]
    try:
        import keyring
        return keyring.get_password(SERVICE, "cloud") or ""
    except Exception:
        return ""


def make_provider(cfg: dict):
    """cfg is a settings dictionary; returns None when AI is turned off."""
    from app.ai.cloud_provider import CloudProvider
    from app.ai.local_provider import LocalProvider
    if cfg.get("ai_mode") == "local":
        return LocalProvider(cfg["local_url"], cfg["local_model"], cfg["local_embed_model"])
    if cfg.get("ai_mode") == "cloud":
        return CloudProvider(cfg["cloud_kind"], cfg["cloud_url"], cfg["cloud_model"],
                             cfg.get("api_key") or get_api_key(), cfg["cloud_embed_model"])
    return None


def status_job(ctx, cfg):
    provider = make_provider(cfg)
    if provider is None:
        raise UserError("AI is turned off")
    ctx.text(provider.status())
    return []
