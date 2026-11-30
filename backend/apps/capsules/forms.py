from django import forms
from django.utils import timezone

from apps.capsules.models import KIND_CHOICES
from apps.clubroom.forms import StyledFormMixin


class TimeCapsuleForm(StyledFormMixin, forms.Form):
    kind = forms.ChoiceField(label="Art", choices=KIND_CHOICES)
    content = forms.CharField(
        label="Deine Nachricht",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "Schreib das, was warten darf …"}),
    )
    unlock_at = forms.DateTimeField(
        label="Öffnen ab",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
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

    def clean_unlock_at(self):
        value = self.cleaned_data["unlock_at"]
        if timezone.is_naive(value):
            value = timezone.make_aware(value)
        if value <= timezone.now():
            raise forms.ValidationError("Das Öffnungsdatum muss in der Zukunft liegen.")
        return value
