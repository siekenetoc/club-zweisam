from django import forms
from django.core.exceptions import ValidationError

from apps.clubroom.forms import StyledFormMixin
from apps.preferences.models import PreferenceQuestion


class PreferenceAnswerForm(StyledFormMixin, forms.Form):
    question_id = forms.IntegerField(widget=forms.HiddenInput)
    answer = forms.CharField(
        label="Deine Antwort",
        max_length=400,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Zum Beispiel: ein Auto auf Reserve",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_question_id(self):
        question = PreferenceQuestion.objects.filter(
            pk=self.cleaned_data["question_id"], is_active=True
        ).first()
        if question is None:
            raise ValidationError("Diese Frage ist nicht mehr verfügbar.")
        return question

    def clean_answer(self):
        answer = self.cleaned_data["answer"].strip()
        if len(answer) < 2:
            raise ValidationError("Bitte schreib mindestens zwei Zeichen.")
        return answer
