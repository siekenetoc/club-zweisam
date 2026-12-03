from django import forms
from django.forms import modelformset_factory

from apps.gratitude.models import GratitudeEntry


class GratitudeEntryForm(forms.ModelForm):
    class Meta:
        model = GratitudeEntry
        fields = ["text"]
        widgets = {
            "text": forms.Textarea(
                attrs={
                    "rows": 2,
                    "maxlength": 400,
                    "placeholder": "Danke für …",
                }
            )
        }

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if len(text) < 2:
            raise forms.ValidationError("Bitte schreib mindestens zwei Zeichen.")
        return text


GratitudeEntryFormSet = modelformset_factory(
    GratitudeEntry,
    form=GratitudeEntryForm,
    extra=3,
    can_delete=True,
)
GratitudeEditFormSet = modelformset_factory(
    GratitudeEntry,
    form=GratitudeEntryForm,
    extra=1,
    can_delete=True,
)
