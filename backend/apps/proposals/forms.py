from django import forms
from django.core.exceptions import ValidationError

from apps.clubroom.forms import StyledFormMixin
from apps.preferences.models import POLARITY_CHOICES


class QuestionProposalForm(StyledFormMixin, forms.Form):
    text = forms.CharField(
        label="Deine Frage",
        max_length=300,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "Formuliere eine offene, respektvolle Frage …"}
        ),
    )
    polarity = forms.ChoiceField(
        label="Richtung",
        choices=POLARITY_CHOICES,
        required=False,
        help_text="Nur für Vorlieben: Handelt es sich um etwas, das gemocht oder nicht gemocht wird?",
    )

    def __init__(self, *args, target=None, **kwargs):
        self.target = target
        super().__init__(*args, **kwargs)
        if target != "preferences":
            self.fields.pop("polarity")
        self._style_fields()

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if len(text) < 5:
            raise ValidationError("Bitte formuliere eine etwas längere Frage.")
        return text

    def clean(self):
        cleaned = super().clean()
        if self.target == "preferences" and not cleaned.get("polarity"):
            self.add_error("polarity", "Bitte wähle „Mag ich“ oder „Mag ich nicht“.")
        return cleaned
