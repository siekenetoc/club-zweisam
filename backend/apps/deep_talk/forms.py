from django import forms
from django.utils import timezone

from apps.clubroom.forms import StyledFormMixin
from apps.deep_talk.models import INVITATION_MODE_CHOICES
from apps.deep_talk.services import eligible_accompanists


class StartTalkForm(StyledFormMixin, forms.Form):
    mode = forms.ChoiceField(label="Art des Gesprächs", choices=INVITATION_MODE_CHOICES)
    accompanists = forms.ModelMultipleChoiceField(
        label="Begleitung (optional)",
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Mehrfachauswahl möglich. Begleitungen werden benachrichtigt.",
    )

    def __init__(self, *args, clubroom, **kwargs):
        self.clubroom = clubroom
        super().__init__(*args, **kwargs)
        self.fields["accompanists"].queryset = eligible_accompanists(clubroom)
        self._style_fields()


class TalkInvitationForm(StyledFormMixin, forms.Form):
    field_order = ["mode", "scheduled_for", "accompanists", "note"]

    mode = forms.ChoiceField(label="Art des Gesprächs", choices=INVITATION_MODE_CHOICES)
    scheduled_for = forms.DateTimeField(
        label="Termin",
        input_formats=[
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%d %H:%M",
        ],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )
    note = forms.CharField(
        label="Notiz (optional)",
        required=False,
        max_length=2000,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Was möchtest du vorab festhalten? Bleibt verschlüsselt.",
            }
        ),
    )
    accompanists = forms.ModelMultipleChoiceField(
        label="Begleitung (optional)",
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Mehrfachauswahl möglich. Begleitungen werden benachrichtigt.",
    )

    def __init__(self, *args, clubroom, **kwargs):
        self.clubroom = clubroom
        super().__init__(*args, **kwargs)
        self.fields["accompanists"].queryset = eligible_accompanists(clubroom)
        self._style_fields()

    def clean_scheduled_for(self):
        scheduled_for = self.cleaned_data["scheduled_for"]
        if scheduled_for < timezone.now():
            raise forms.ValidationError("Der Termin muss in der Zukunft liegen.")
        return scheduled_for
