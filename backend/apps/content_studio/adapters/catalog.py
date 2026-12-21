from django.core.exceptions import ValidationError
from django.db.models import Max
from django.utils.text import slugify

from apps.content_studio.adapters.base import BaseAdapter, clean_text, normalize_text


class RouletteQuestionAdapter(BaseAdapter):
    key = "roulette.question"
    module = "roulette"
    label = "Séparée-Frage"
    target_label = "roulette.question"
    default_count = 8
    max_count = 20
    instructions = (
        "Formuliere eine einzelne, klare Frage für ein Paar. Die Frage muss mit Ja, "
        "Vielleicht oder Nein beantwortbar sein. Kein Druck, keine Bewertung, keine "
        "expliziten Details. Deck D nur zurückhaltend und consent-orientiert."
    )
    schema_description = '{"deck_code": "A|B|C|D", "text": "Frage"}'

    def validate(self, payload, options=None):
        payload = super().validate(payload, options)
        deck_code = str(payload.get("deck_code") or "").strip().upper()
        if deck_code not in {"A", "B", "C", "D"}:
            raise ValidationError("deck_code muss A, B, C oder D sein.")
        return {
            "deck_code": deck_code,
            "text": clean_text(payload.get("text"), field="text", min_length=10, max_length=240),
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["text"])

    def active_queryset(self):
        from apps.roulette.models import Question

        return Question.objects.filter(is_active=True, deck__clubroom__isnull=True).select_related(
            "deck"
        )

    def filter_queryset(self, queryset, filters):
        deck_code = (filters or {}).get("deck_code")
        if deck_code:
            queryset = queryset.filter(deck__code=str(deck_code).upper())
        return queryset

    def publish(self, payload, actor=None):
        from apps.roulette.models import Deck, Question

        deck = Deck.objects.filter(code=payload["deck_code"], clubroom__isnull=True).first()
        if deck is None:
            raise ValidationError(f"Globales Deck {payload['deck_code']} fehlt.")
        next_order = (deck.questions.aggregate(max_order=Max("order"))["max_order"] or 0) + 1
        return Question.objects.create(deck=deck, order=next_order, text=payload["text"])


class PlaybookChallengeAdapter(BaseAdapter):
    key = "playbook.challenge"
    module = "playbook"
    label = "Spielraum-Challenge"
    target_label = "playbook.challenge"
    default_count = 5
    max_count = 12
    requires_explicit_approval = True
    text_field = "title"
    instructions = (
        "Entwirf eine kleine, freiwillige Übung für ein Paar. Jederzeit abbrechbar, "
        "kein Wettkampf, keine Leistungserwartung. Stufe 3 nur mit ausdrücklicher Freigabe."
    )
    schema_description = (
        '{"category": "alltag|naehe|neugier|spiel|kommunikation|abenteuer|erholung|'
        'sinnlichkeit", "title": "Titel", "description": "Beschreibung", '
        '"duration_min": 10, "intensity": 1, "consent_stage": 1, "points": 1}'
    )

    def validate(self, payload, options=None):
        from apps.playbook.models import CATEGORY_CHOICES

        payload = super().validate(payload, options)
        category = str(payload.get("category") or "").strip()
        if category not in dict(CATEGORY_CHOICES):
            raise ValidationError("Unbekannte Kategorie.")
        try:
            duration_min = int(payload.get("duration_min", 10))
            intensity = int(payload.get("intensity", 1))
            consent_stage = int(payload.get("consent_stage", 1))
            points = int(payload.get("points", 1))
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                "Dauer, Intensität, Stufe und Punkte müssen Zahlen sein."
            ) from exc
        if not 3 <= duration_min <= 60:
            raise ValidationError("duration_min muss zwischen 3 und 60 liegen.")
        if intensity not in {1, 2, 3}:
            raise ValidationError("intensity muss 1, 2 oder 3 sein.")
        if consent_stage not in {1, 2, 3}:
            raise ValidationError("consent_stage muss 1, 2 oder 3 sein.")
        if consent_stage >= 3 and not self.allow_stage3(options):
            raise ValidationError("Stufe 3 erfordert eine ausdrückliche Freigabe.")
        if not 1 <= points <= 3:
            raise ValidationError("points muss zwischen 1 und 3 liegen.")
        return {
            "category": category,
            "title": clean_text(payload.get("title"), field="title", min_length=5, max_length=160),
            "description": clean_text(
                payload.get("description"), field="description", min_length=10, max_length=600
            ),
            "duration_min": duration_min,
            "intensity": intensity,
            "consent_stage": consent_stage,
            "points": points,
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["title"])

    def active_queryset(self):
        from apps.playbook.models import Challenge

        return Challenge.objects.filter(is_active=True)

    def filter_queryset(self, queryset, filters):
        category = (filters or {}).get("category")
        if category:
            queryset = queryset.filter(category=category)
        return queryset

    def publish(self, payload, actor=None):
        from apps.playbook.models import Challenge

        return Challenge.objects.create(**payload)


class PointsRewardAdapter(BaseAdapter):
    key = "points.reward"
    module = "points"
    label = "Belohnung"
    target_label = "points.reward"
    default_count = 4
    max_count = 10
    requires_explicit_approval = True
    text_field = "title"
    instructions = (
        "Formuliere eine kleine, freiwillige Belohnung für ein Paar. Keine Pflicht, "
        "kein Leistungsdruck. Erotische Kategorien nur zurückhaltend und mit Consent."
    )
    schema_description = (
        '{"category": "romantisch|neckisch|erotisch|alltag|erlebnis", "title": "Titel", '
        '"description": "Beschreibung", "cost": 3, "consent_stage": 1}'
    )

    def validate(self, payload, options=None):
        from apps.points.models import REWARD_CATEGORY_CHOICES

        payload = super().validate(payload, options)
        category = str(payload.get("category") or "").strip()
        if category not in dict(REWARD_CATEGORY_CHOICES):
            raise ValidationError("Unbekannte Kategorie.")
        try:
            cost = int(payload.get("cost", 1))
            consent_stage = int(payload.get("consent_stage", 1))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Kosten und Stufe müssen Zahlen sein.") from exc
        if not 1 <= cost <= 10:
            raise ValidationError("cost muss zwischen 1 und 10 liegen.")
        if consent_stage not in {1, 2, 3}:
            raise ValidationError("consent_stage muss 1, 2 oder 3 sein.")
        if consent_stage >= 3 and not self.allow_stage3(options):
            raise ValidationError("Stufe 3 erfordert eine ausdrückliche Freigabe.")
        return {
            "category": category,
            "title": clean_text(payload.get("title"), field="title", min_length=5, max_length=160),
            "description": clean_text(
                payload.get("description"), field="description", min_length=10, max_length=500
            ),
            "cost": cost,
            "consent_stage": consent_stage,
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["title"])

    def active_queryset(self):
        from apps.points.models import Reward

        return Reward.objects.filter(is_active=True)

    def filter_queryset(self, queryset, filters):
        category = (filters or {}).get("category")
        if category:
            queryset = queryset.filter(category=category)
        return queryset

    def publish(self, payload, actor=None):
        from apps.points.models import Reward

        return Reward.objects.create(**payload)


class DailyQuestionAdapter(BaseAdapter):
    key = "moments.daily_question"
    module = "moments"
    label = "Tagesfrage"
    target_label = "moments.dailyquestion"
    default_count = 8
    max_count = 20
    instructions = (
        "Formuliere eine kurze, offene Frage, die ein Paar am selben Tag beantworten kann. "
        "Persönlich, aber nicht aufdringlich. Keine Diagnose, kein Rat."
    )
    schema_description = '{"text": "Frage"}'

    def validate(self, payload, options=None):
        payload = super().validate(payload, options)
        return {
            "text": clean_text(payload.get("text"), field="text", min_length=10, max_length=200)
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["text"])

    def active_queryset(self):
        from apps.moments.models import DailyQuestion

        return DailyQuestion.objects.filter(is_active=True)

    def publish(self, payload, actor=None):
        from apps.moments.models import DailyQuestion

        return DailyQuestion.objects.create(**payload)


class SyncPromptAdapter(BaseAdapter):
    key = "moments.sync_prompt"
    module = "moments"
    label = "Gleichklang-Frage"
    target_label = "moments.syncprompt"
    default_count = 6
    max_count = 20
    instructions = (
        "Entwirf eine leichte Entweder-oder-Frage für ein Paar. Beide Optionen sollen "
        "gleichwertig und alltagstauglich sein, ohne Wertung."
    )
    schema_description = '{"text": "Frage", "option_a": "Option A", "option_b": "Option B"}'

    def validate(self, payload, options=None):
        payload = super().validate(payload, options)
        text = clean_text(payload.get("text"), field="text", min_length=5, max_length=200)
        option_a = clean_text(
            payload.get("option_a"), field="option_a", min_length=1, max_length=80
        )
        option_b = clean_text(
            payload.get("option_b"), field="option_b", min_length=1, max_length=80
        )
        if normalize_text(option_a) == normalize_text(option_b):
            raise ValidationError("Die beiden Optionen müssen unterschiedlich sein.")
        return {"text": text, "option_a": option_a, "option_b": option_b}

    def active_queryset(self):
        from apps.moments.models import SyncPrompt

        return SyncPrompt.objects.filter(is_active=True)

    def publish(self, payload, actor=None):
        from apps.moments.models import SyncPrompt

        return SyncPrompt.objects.create(is_active=True, **payload)


class PreferenceQuestionAdapter(BaseAdapter):
    key = "preferences.question"
    module = "preferences"
    label = "Vorlieben-Frage"
    target_label = "preferences.preferencequestion"
    default_count = 8
    max_count = 20
    instructions = (
        "Formuliere eine konkrete Vorlieben-Frage, die man mit 'Mag ich' oder "
        "'Mag ich nicht' beantworten kann. Alltagstauglich und respektvoll."
    )
    schema_description = '{"text": "Frage", "polarity": "like|dislike", "key": "optional-slug"}'

    def validate(self, payload, options=None):
        payload = super().validate(payload, options)
        polarity = str(payload.get("polarity") or "like").strip().lower()
        if polarity not in {"like", "dislike"}:
            raise ValidationError("polarity muss like oder dislike sein.")
        result = {
            "text": clean_text(payload.get("text"), field="text", min_length=5, max_length=200),
            "polarity": polarity,
        }
        key = str(payload.get("key") or "").strip()
        if key:
            result["key"] = slugify(key)[:64]
        return result

    def normalize(self, payload) -> str:
        return normalize_text(payload["text"])

    def active_queryset(self):
        from apps.preferences.models import PreferenceQuestion

        return PreferenceQuestion.objects.filter(is_active=True, clubroom__isnull=True)

    def publish(self, payload, actor=None):
        from apps.preferences.models import PreferenceQuestion

        base_key = payload.get("key") or slugify(payload["text"])[:48] or "frage"
        key = base_key
        suffix = 2
        while PreferenceQuestion.objects.filter(key=key).exists():
            key = f"{base_key[:58]}-{suffix}"
            suffix += 1
        return PreferenceQuestion.objects.create(
            key=key,
            text=payload["text"],
            polarity=payload["polarity"],
            is_active=True,
            clubroom=None,
        )


class DeepTalkPromptAdapter(BaseAdapter):
    key = "deep_talk.prompt"
    module = "deep_talk"
    label = "Deep-Talk-Leitfrage"
    target_label = "deep_talk.deeptalkprompt"
    default_count = 6
    max_count = 12
    instructions = (
        "Formuliere eine ruhige Leitfrage für ein Gespräch oder eine Konfliktklärung. "
        "Keine Schuldzuweisung, kein Rat, keine Diagnose, keine Krisenintervention."
    )
    schema_description = '{"mode": "talk|repair", "text": "Leitfrage"}'

    def validate(self, payload, options=None):
        payload = super().validate(payload, options)
        mode = str(payload.get("mode") or "").strip().lower()
        if mode not in {"talk", "repair"}:
            raise ValidationError("mode muss talk oder repair sein.")
        return {
            "mode": mode,
            "text": clean_text(payload.get("text"), field="text", min_length=10, max_length=200),
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["text"])

    def active_queryset(self):
        from apps.deep_talk.models import DeepTalkPrompt

        return DeepTalkPrompt.objects.filter(is_active=True)

    def filter_queryset(self, queryset, filters):
        mode = (filters or {}).get("mode")
        if mode:
            queryset = queryset.filter(mode=mode)
        return queryset

    def publish(self, payload, actor=None):
        from apps.deep_talk.models import DeepTalkPrompt

        return DeepTalkPrompt.objects.create(is_active=True, **payload)


DEFAULT_THEME_BY_CATEGORY = {
    "geheimnis": "neugier",
    "erinnerung": "erinnerung",
    "grenze": "grenzen",
    "wertschaetzung": "naehe",
    "neugier": "neugier",
    "ritual": "gesten",
    "dankbarkeit": "gesten",
    "leichtigkeit": "gesten",
}


class SurprisePromptAdapter(BaseAdapter):
    key = "calendar.surprise_prompt"
    module = "calendar"
    label = "Überraschungs-Aufgabe"
    target_label = "calendar.surpriseprompt"
    default_count = 8
    max_count = 20
    requires_explicit_approval = True
    instructions = (
        "Formuliere eine kurze, freiwillige Aufgabe für ein Paar, die zu einem gemeinsamen "
        "Gespräch oder einer kleinen Geste einlädt. Immer als Einladung formulieren, nie als "
        "Pflicht oder Test. Besonders bei Geheimnis und Grenze nur so viel abfragen, wie sich "
        "gut anfühlt; keine Diagnosen, keine Schuldzuweisung, kein Druck. Varianten derselben "
        "family_key sollen dieselbe Grundidee anders formulieren, nicht identisch sein."
    )
    schema_description = (
        '{"family_key": "slug", "category": "geheimnis|erinnerung|grenze|wertschaetzung|'
        'neugier|ritual|dankbarkeit|leichtigkeit", "themes": ["naehe|erinnerung|neugier|'
        'grenzen|gesten"], "title": "Kurzer Titel", "text": "Aufgabe"}'
    )

    def validate(self, payload, options=None):
        from apps.calendar.models import PROMPT_CATEGORY_KEYS, THEME_KEYS

        payload = super().validate(payload, options)
        category = str(payload.get("category") or "").strip().lower()
        if category not in PROMPT_CATEGORY_KEYS:
            raise ValidationError("Unbekannte Kategorie.")
        title = clean_text(payload.get("title"), field="title", min_length=2, max_length=120)
        text = clean_text(payload.get("text"), field="text", min_length=15, max_length=400)
        raw_themes = payload.get("themes")
        if isinstance(raw_themes, str):
            raw_themes = [part.strip() for part in raw_themes.split(",") if part.strip()]
        if raw_themes is None:
            raw_themes = []
        if not isinstance(raw_themes, list):
            raise ValidationError("themes muss eine Liste sein.")
        themes = []
        for raw_theme in raw_themes:
            theme = str(raw_theme or "").strip().lower()
            if not theme:
                continue
            if theme not in THEME_KEYS:
                raise ValidationError(f"Unbekanntes Thema: {theme}.")
            if theme not in themes:
                themes.append(theme)
        if not themes:
            themes = [DEFAULT_THEME_BY_CATEGORY[category]]
        family_source = str(payload.get("family_key") or "").strip().lower()
        family_key = slugify(family_source)[:80]
        if not family_key:
            family_key = slugify(title)[:80] or category
        return {
            "family_key": family_key,
            "category": category,
            "themes": themes,
            "title": title,
            "text": text,
        }

    def normalize(self, payload) -> str:
        return normalize_text(payload["text"])

    def active_queryset(self):
        from apps.calendar.models import SurprisePrompt

        return SurprisePrompt.objects.filter(is_active=True)

    def filter_queryset(self, queryset, filters):
        category = (filters or {}).get("category")
        if category:
            queryset = queryset.filter(category=category)
        return queryset

    def publish(self, payload, actor=None):
        from apps.calendar.models import SurprisePrompt

        return SurprisePrompt.objects.create(is_active=True, **payload)
