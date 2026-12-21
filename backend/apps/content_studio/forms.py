import json

from django import forms

from apps.content_studio.registry import CONTENT_TYPES


class GenerateContentForm(forms.Form):
    content_type = forms.ChoiceField(
        label="Content-Typ",
        choices=[(key, adapter.label) for key, adapter in CONTENT_TYPES.items()],
        initial="roulette.question",
    )
    count = forms.IntegerField(label="Anzahl", min_value=1, max_value=20, initial=5)
    category = forms.CharField(
        label="Kategorie (optional)",
        max_length=32,
        required=False,
        help_text="Nur für Spielraum/Belohnungen/Überraschungs-Aufgaben, z. B. naehe oder erinnerung.",
    )
    deck_code = forms.ChoiceField(
        label="Séparée-Deck (optional)",
        required=False,
        choices=(("", "–"), ("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")),
    )
    mode = forms.ChoiceField(
        label="Deep-Talk-Modus (optional)",
        required=False,
        choices=(("", "–"), ("talk", "Gespräch"), ("repair", "Konflikt klären")),
    )
    notes = forms.CharField(
        label="Redaktioneller Hinweis (optional)",
        max_length=300,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    allow_stage3 = forms.BooleanField(
        label="Stufe 3 ausdrücklich erlauben",
        required=False,
    )

    def clean(self):
        cleaned = super().clean()
        adapter = CONTENT_TYPES.get(cleaned.get("content_type"))
        if adapter is not None and cleaned.get("count", 0) > adapter.max_count:
            self.add_error("count", f"Maximal {adapter.max_count} Vorschläge pro Lauf.")
        return cleaned

    def params(self) -> dict:
        keys = ("category", "deck_code", "mode", "notes", "allow_stage3")
        return {key: self.cleaned_data.get(key) for key in keys if self.cleaned_data.get(key)}


class ReviewDraftForm(forms.Form):
    payload_json = forms.CharField(
        label="Felder (JSON)",
        widget=forms.Textarea(attrs={"rows": 14, "class": "font-mono text-xs"}),
    )
    allow_stage3 = forms.BooleanField(
        label="Stufe 3 ausdrücklich erlauben",
        required=False,
    )
    review_note = forms.CharField(
        label="Notiz (optional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean_payload_json(self):
        raw = self.cleaned_data["payload_json"]
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError("Ungültiges JSON.") from exc
        if not isinstance(payload, dict):
            raise forms.ValidationError("Die Felder müssen ein JSON-Objekt sein.")
        return payload

    def payload(self) -> dict:
        return self.cleaned_data["payload_json"]


class RejectDraftForm(forms.Form):
    review_note = forms.CharField(
        label="Begründung",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
