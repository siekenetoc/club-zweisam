import json
import re
import urllib.error
import urllib.request

from django.conf import settings


class AIProviderError(RuntimeError):
    pass


def _parse_json_content(content: str) -> dict:
    if not content:
        raise AIProviderError("Der KI-Provider hat keine Antwort geliefert.")
    cleaned = content.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIProviderError("Die KI-Antwort war kein gültiges JSON.") from exc
    if not isinstance(data, dict):
        raise AIProviderError("Die KI-Antwort muss ein JSON-Objekt sein.")
    return data


class NullProvider:
    name = "null"
    model_name = ""

    def generate_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        raise AIProviderError(
            "Kein KI-Provider konfiguriert. Setze AI_PROVIDER=openai_compatible und "
            "AI_API_KEY/AI_MODEL in der .env."
        )


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout: int):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout = timeout

    def _post(self, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def generate_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        payload = {
            "model": self.model_name,
            "temperature": 0.8,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            data = self._post(payload)
        except urllib.error.HTTPError as exc:
            if exc.code == 400:
                payload.pop("response_format", None)
                try:
                    data = self._post(payload)
                except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as retry_exc:
                    raise AIProviderError(
                        f"KI-Provider nicht erreichbar ({type(retry_exc).__name__})."
                    ) from retry_exc
            else:
                raise AIProviderError(f"KI-Provider-Fehler (HTTP {exc.code}).") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AIProviderError(f"KI-Provider nicht erreichbar ({type(exc).__name__}).") from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Unerwartete Antwortstruktur des KI-Providers.") from exc
        return _parse_json_content(content)


def get_provider():
    provider = (getattr(settings, "AI_PROVIDER", "null") or "null").strip().lower()
    if provider == "openai_compatible":
        api_key = getattr(settings, "AI_API_KEY", "")
        model = getattr(settings, "AI_MODEL", "")
        if api_key and model:
            return OpenAICompatibleProvider(
                base_url=getattr(settings, "AI_BASE_URL", "https://api.openai.com/v1"),
                api_key=api_key,
                model=model,
                timeout=int(getattr(settings, "AI_TIMEOUT_SECONDS", 30)),
            )
    return NullProvider()
