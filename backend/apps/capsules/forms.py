from django import forms
from django.utils import timezone

from apps.capsules.models import (
    CONDITION_CHECKIN_LOW,
    CONDITION_CHOICES,
    CONDITION_MANUAL,
    KIND_CHOICES,
    UNLOCK_DATE,
    UNLOCK_MODE_CHOICES,
)
from apps.clubroom.forms import StyledFormMixin


class TimeCapsuleForm(StyledFormMixin, forms.Form):
    kind = forms.ChoiceField(label="Art", choices=KIND_CHOICES)
    content = forms.CharField(
        label="Deine Nachricht",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "Schreib das, was warten darf …"}),
    )
    unlock_mode = forms.ChoiceField(
        label="Öffnungsmodus", choices=UNLOCK_MODE_CHOICES, initial=UNLOCK_DATE
    )
    unlock_at = forms.DateTimeField(
        label="Öffnen ab",
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )
    condition_type = forms.ChoiceField(label="Bedingung", choices=CONDITION_CHOICES, required=False)
    condition_threshold = forms.IntegerField(
        label="Schwelle (1–5)",
        required=False,
        min_value=1,
        max_value=5,
    )
    reason = forms.CharField(
        label="Öffne, wenn … (optional)",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("unlock_mode")
        if mode == UNLOCK_DATE:
            value = cleaned.get("unlock_at")
            if value is None:
                self.add_error("unlock_at", "Bitte ein Öffnungsdatum wählen.")
            else:
                if timezone.is_naive(value):
                    value = timezone.make_aware(value)
                if value <= timezone.now():
                    self.add_error("unlock_at", "Das Öffnungsdatum muss in der Zukunft liegen.")
                cleaned["unlock_at"] = value
            cleaned["condition_type"] = CONDITION_MANUAL
            cleaned["condition_threshold"] = None
        else:
            condition = cleaned.get("condition_type") or CONDITION_MANUAL
            cleaned["condition_type"] = condition
            cleaned["unlock_at"] = None
            if condition == CONDITION_CHECKIN_LOW and not cleaned.get("condition_threshold"):
                self.add_error(
                    "condition_threshold", "Bitte eine Schwelle zwischen 1 und 5 wählen."
                )
            if condition != CONDITION_CHECKIN_LOW:
                cleaned["condition_threshold"] = None
        return cleaned
