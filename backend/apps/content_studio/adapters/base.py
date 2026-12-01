import hashlib
import re
import unicodedata

from django.core.exceptions import ValidationError


def clean_text(value, *, field="text", min_length=1, max_length=4000) -> str:
    if value is None:
        raise ValidationError(f"{field} fehlt.")
    text = str(value).strip()
    if len(text) < min_length:
        raise ValidationError(f"{field} ist zu kurz (mindestens {min_length} Zeichen).")
    if len(text) > max_length:
        raise ValidationError(f"{field} ist zu lang (höchstens {max_length} Zeichen).")
    return text


def normalize_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def content_dedupe_key(content_type: str, value: str) -> str:
    normalized = normalize_text(value)
    return hashlib.sha256(f"{content_type}|{normalized}".encode()).hexdigest()


class BaseAdapter:
    key = ""
    module = ""
    label = ""
    target_label = ""
    prompt_version = "v1"
    default_count = 5
    max_count = 10
    requires_explicit_approval = False
    instructions = ""
    schema_description = ""
    text_field = "text"

    def validate(self, payload, options=None):
        if not isinstance(payload, dict):
            raise ValidationError("Der Vorschlag muss ein JSON-Objekt sein.")
        return payload

    def normalize(self, payload) -> str:
        return normalize_text(str(payload.get("text") or payload.get("title") or ""))

    def dedupe_key(self, payload) -> str:
        return content_dedupe_key(self.key, self.normalize(payload))

    def active_queryset(self):
        raise NotImplementedError

    def filter_queryset(self, queryset, filters):
        return queryset

    def all_normalized_texts(self) -> set[str]:
        values = self.active_queryset().values_list(self.text_field, flat=True)
        return {normalize_text(value) for value in values if value}

    def examples(self, limit=10) -> list[str]:
        return list(self.active_queryset().values_list(self.text_field, flat=True)[:limit])

    def preview(self, payload):
        return payload

    def publish(self, payload, actor=None):
        raise NotImplementedError

    def allow_stage3(self, options) -> bool:
        return bool((options or {}).get("allow_stage3"))
