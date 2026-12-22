from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.clubroom.forms import StyledFormMixin
from apps.preferences.models import PreferenceAnswer
from apps.profiles.models import (
    CATEGORY_CHOICES,
    MODE_CHOICES,
    MemberProfile,
    TraitCatalogItem,
)
from apps.profiles.services import (
    MAX_CUSTOM_LABEL_LENGTH,
    QUOTE_QUESTIONS,
    _normalize_custom_labels,
    preference_question_for,
)


class ProfileIdentityForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("display_name", "pronouns", "bio")
        labels = {
            "display_name": "Anzeigename",
            "pronouns": "Pronomen (optional)",
            "bio": "Über mich",
        }
        widgets = {
            "bio": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Was sollte dein Gegenüber über dich wissen?",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["display_name"].required = True
        self.fields["bio"].required = True
        self._style_fields()

    def clean_display_name(self):
        name = " ".join((self.cleaned_data.get("display_name") or "").split())
        if len(name) < 2:
            raise ValidationError("Bitte einen Anzeigenamen mit mindestens zwei Zeichen angeben.")
        if len(name) > 80:
            raise ValidationError("Der Anzeigename darf höchstens 80 Zeichen lang sein.")
        return name

    def clean_bio(self):
        bio = (self.cleaned_data.get("bio") or "").strip()
        if len(bio) < 2:
            raise ValidationError("Bitte ergänze ein paar Sätze unter „Über mich“.")
        return bio


class MemberProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = MemberProfile
        fields = (
            "communication_need",
            "conflict_need",
            "closeness_need",
            "current_focus",
            "daily_rhythm",
        )
        labels = {
            "communication_need": "Was hilft dir in Gesprächen?",
            "conflict_need": "Was brauchst du im Konflikt?",
            "closeness_need": "Wie fühlt sich Nähe für dich gut an?",
            "current_focus": "Was wünschst du dir gerade für euch?",
            "daily_rhythm": "Alltag & Rahmen (optional)",
        }
        widgets = {
            "communication_need": forms.Textarea(
                attrs={
                    "rows": 2,
                    "placeholder": "z. B. erst kurz durchatmen, dann in Ruhe sprechen",
                }
            ),
            "conflict_need": forms.Textarea(
                attrs={"rows": 2, "placeholder": "z. B. keine Vorwürfe, sondern konkrete Bitten"}
            ),
            "closeness_need": forms.Textarea(
                attrs={"rows": 2, "placeholder": "z. B. Zeit ohne Handy, Umarmungen"}
            ),
            "current_focus": forms.Textarea(
                attrs={"rows": 2, "placeholder": "z. B. mehr gemeinsame Abende"}
            ),
            "daily_rhythm": forms.Textarea(
                attrs={"rows": 2, "placeholder": "z. B. Frühaufsteher, freie Abende meist Di/Do"}
            ),
        }

    def __init__(
        self,
        *args,
        required_fields=("communication_need", "current_focus"),
        include_fields=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if include_fields is not None:
            for name in list(self.fields):
                if name not in include_fields:
                    del self.fields[name]
        for name, field in self.fields.items():
            field.required = name in required_fields
        self._style_fields()

    def clean_communication_need(self):
        value = (self.cleaned_data.get("communication_need") or "").strip()
        if self.fields["communication_need"].required and len(value) < 2:
            raise ValidationError("Bitte kurz beschreiben, was dir in Gesprächen hilft.")
        return value

    def clean_current_focus(self):
        value = (self.cleaned_data.get("current_focus") or "").strip()
        if self.fields["current_focus"].required and len(value) < 2:
            raise ValidationError("Bitte kurz beschreiben, was du dir gerade wünschst.")
        return value


class TraitSelectionForm(forms.Form):
    catalog_items = forms.ModelMultipleChoiceField(
        queryset=TraitCatalogItem.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    custom = forms.CharField(
        label="Eigene Einträge (einer pro Zeile)",
        required=False,
        max_length=1200,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Eigene Formulierung, eine pro Zeile",
            }
        ),
    )

    def __init__(
        self,
        *args,
        clubroom=None,
        user=None,
        polarity: str = "like",
        min_count: int = 0,
        **kwargs,
    ):
        self.clubroom = clubroom
        self.user = user
        self.polarity = polarity
        self.min_count = min_count
        super().__init__(*args, **kwargs)
        queryset = TraitCatalogItem.objects.filter(polarity=polarity, is_active=True).order_by(
            "category", "order", "label"
        )
        self.fields["catalog_items"].queryset = queryset
        self.fields["catalog_items"].label = ""
        if self.is_bound:
            selected_ids = set()
            raw_values = (
                self.data.getlist("catalog_items")
                if hasattr(self.data, "getlist")
                else self.data.get("catalog_items", [])
            )
            if isinstance(raw_values, str | int):
                raw_values = [raw_values]
            for raw in raw_values:
                try:
                    selected_ids.add(int(raw))
                except (TypeError, ValueError):
                    continue
        else:
            initial_items = self.initial.get("catalog_items") or []
            selected_ids = {item.pk if hasattr(item, "pk") else int(item) for item in initial_items}
            self.fields["custom"].initial = self.initial.get("custom", "")
        selected_ids &= set(queryset.values_list("pk", flat=True))
        self.selected_ids = selected_ids
        self.grouped_items = []
        for category_key, category_label in CATEGORY_CHOICES:
            items = [
                {
                    "item": item,
                    "selected": item.pk in selected_ids,
                }
                for item in queryset
                if item.category == category_key
            ]
            if items:
                self.grouped_items.append(
                    {"key": category_key, "label": category_label, "items": items}
                )
        self.fields["custom"].widget.attrs["id"] = f"{polarity}_custom"
        self.fields["custom"].widget.attrs.setdefault(
            "class",
            "w-full rounded-xl border border-white/10 bg-white/[0.045] px-4 py-3 text-sm text-stone-100",
        )

    def clean_custom(self):
        raw = self.cleaned_data.get("custom") or ""
        try:
            return "\n".join(_normalize_custom_labels(raw))
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc

    def clean(self):
        cleaned = super().clean()
        if self._errors:
            return cleaned
        catalog_items = cleaned.get("catalog_items") or []
        custom_labels = cleaned.get("custom") or ""
        custom_lines = [line for line in custom_labels.splitlines() if line.strip()]
        total = len(catalog_items) + len(custom_lines)
        if total < self.min_count:
            raise forms.ValidationError(
                f"Bitte mindestens {self.min_count} Einträge auswählen oder ergänzen."
            )
        return cleaned


class OnboardingModeForm(forms.Form):
    mode = forms.ChoiceField(
        label="Wie möchtet ihr den Startpunkt ausfüllen?",
        choices=MODE_CHOICES,
        widget=forms.RadioSelect,
    )

    def __init__(self, *args, can_together=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not can_together:
            self.fields["mode"].choices = [
                choice for choice in MODE_CHOICES if choice[0] != "together"
            ]
            self.fields["mode"].help_text = (
                "Gemeinsam am Gerät ist verfügbar, sobald dein Gegenüber im Clubraum ist."
            )


class OnboardingQuotesForm(StyledFormMixin, forms.Form):
    like_answer = forms.CharField(
        label="Was magst du an einem ganz normalen Tag?",
        max_length=400,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    dislike_answer = forms.CharField(
        label="Was magst du auf keinen Fall?",
        max_length=400,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, clubroom=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.clubroom = clubroom
        self.user = user
        for field_name, key, _polarity in QUOTE_QUESTIONS:
            question = preference_question_for(key)
            if question is None:
                continue
            self.fields[field_name].label = question.text
            if self.is_bound:
                continue
            if clubroom is not None and user is not None:
                answer = PreferenceAnswer.objects.filter(
                    clubroom=clubroom, user=user, question=question
                ).first()
                if answer is not None and not self.fields[field_name].initial:
                    self.fields[field_name].initial = answer.answer
        self._style_fields()

    def clean_like_answer(self):
        return self._clean_answer("like_answer", "Was magst du an einem ganz normalen Tag?")

    def clean_dislike_answer(self):
        return self._clean_answer("dislike_answer", "Was magst du auf keinen Fall?")

    def _clean_answer(self, field_name, fallback_label):
        question = preference_question_for(
            "like-alltag" if field_name == "like_answer" else "dislike-no-go"
        )
        if question is not None:
            self.fields[field_name].label = question.text
        value = " ".join((self.cleaned_data.get(field_name) or "").split())
        if len(value) < 2:
            raise ValidationError(f"Bitte „{self.fields[field_name].label}“ kurz beantworten.")
        return value


def catalog_max_length_help() -> str:
    return f"Eigene Einträge: höchstens {MAX_CUSTOM_LABEL_LENGTH} Zeichen pro Zeile."


__all__ = [
    "MemberProfileForm",
    "OnboardingModeForm",
    "OnboardingQuotesForm",
    "ProfileIdentityForm",
    "TraitSelectionForm",
    "catalog_max_length_help",
]
