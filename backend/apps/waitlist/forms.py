from django import forms

from apps.waitlist.models import WaitlistEntry


class WaitlistForm(forms.ModelForm):
    consent = forms.BooleanField(required=True, label="")

    field_order = ["email", "name", "message", "consent"]

    class Meta:
        model = WaitlistEntry
        fields = ["email", "name", "message"]
        widgets = {
            "email": forms.EmailInput(
                attrs={
                    "autocomplete": "email",
                    "placeholder": "du@example.org",
                    "inputmode": "email",
                }
            ),
            "name": forms.TextInput(
                attrs={"autocomplete": "name", "placeholder": "Wie dürfen wir dich ansprechen?"}
            ),
            "message": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Optional: Was möchtest du uns mitgeben?",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault(
                    "class",
                    "mt-1 h-4 w-4 rounded border-stone-600 bg-stone-900 text-amber-500 focus:ring-amber-500",
                )
            else:
                field.widget.attrs.setdefault("class", "w-full")

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()
