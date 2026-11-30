from django import forms

from apps.calendar.models import DateNight
from apps.clubroom.forms import StyledFormMixin


class DateNightForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = DateNight
        fields = ("scheduled_for", "motto", "category", "note")
        labels = {
            "scheduled_for": "Wann?",
            "motto": "Motto",
            "category": "Kategorie",
            "note": "Was schwebt euch vor?",
        }
        widgets = {
            "scheduled_for": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "note": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].required = False
        self._style_fields()

    def clean_category(self):
        return self.cleaned_data.get("category") or DateNight._meta.get_field("category").default
