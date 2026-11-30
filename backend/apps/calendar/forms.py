from django import forms

from apps.calendar.models import CalendarEntry
from apps.clubroom.forms import StyledFormMixin


class CalendarEntryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = CalendarEntry
        fields = (
            "kind",
            "category",
            "title",
            "description",
            "start_at",
            "end_at",
            "all_day",
        )
        labels = {
            "kind": "Art",
            "category": "Kategorie",
            "title": "Titel",
            "description": "Beschreibung (optional)",
            "start_at": "Beginn",
            "end_at": "Ende (optional)",
            "all_day": "Ganztägig",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "start_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "end_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].required = False
        self._style_fields()

    def clean_category(self):
        return (
            self.cleaned_data.get("category") or CalendarEntry._meta.get_field("category").default
        )

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_at")
        end = cleaned.get("end_at")
        if start and end and end < start:
            self.add_error("end_at", "Das Ende muss nach dem Beginn liegen.")
        return cleaned


class AdventCalendarForm(StyledFormMixin, forms.Form):
    title = forms.CharField(label="Titel", max_length=160)
    start_date = forms.DateField(label="Startdatum", widget=forms.DateInput(attrs={"type": "date"}))
    length = forms.ChoiceField(label="Länge", choices=((7, "7 Türchen"), (24, "24 Türchen")))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
