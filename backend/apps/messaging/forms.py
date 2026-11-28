from django import forms

from apps.clubroom.forms import StyledFormMixin


class MessageForm(StyledFormMixin, forms.Form):
    body = forms.CharField(
        label="Nachricht",
        max_length=4000,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "placeholder": "Schreib eine Nachricht …",
                "style": "min-height: 3.25rem;",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
