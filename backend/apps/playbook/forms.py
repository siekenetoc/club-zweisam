from django import forms
from django.utils import timezone

from apps.clubroom.forms import StyledFormMixin


class ChallengePlanForm(StyledFormMixin, forms.Form):
    scheduled_for = forms.DateTimeField(
        label="Termin",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_scheduled_for(self):
        value = self.cleaned_data["scheduled_for"]
        if timezone.is_naive(value):
            value = timezone.make_aware(value)
        if value <= timezone.now():
            raise forms.ValidationError("Der Termin muss in der Zukunft liegen.")
        return value


class SecretMissionForm(StyledFormMixin, forms.Form):
    text = forms.CharField(
        label="Dein geheimer Auftrag",
        max_length=500,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Sag mir heute Abend drei Dinge, die du an mir magst …",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if len(text) < 5:
            raise forms.ValidationError("Bitte formuliere den Auftrag etwas konkreter.")
        return text
