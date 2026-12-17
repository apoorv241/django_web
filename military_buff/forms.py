from django import forms
from .models import Suggestion


class SuggestionForm(forms.ModelForm):

    class Meta:
        model = Suggestion

        fields = [
            "name",
            "email",
            "category",
            "title",
            "suggestion",
            "reference_url",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter your name",
            }),

            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "Enter your email address",
            }),

            "category": forms.Select(attrs={
                "class": "form-select",
            }),

            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter a suggestion title",
            }),

            "suggestion": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 6,
                "placeholder": "Describe your suggestion...",
                "maxlength": 5000,
            }),

            "reference_url": forms.URLInput(attrs={
                "class": "form-control",
                "placeholder": "https://example.com",
            }),
        }

    def clean_suggestion(self):
        suggestion = self.cleaned_data["suggestion"].strip()

        if len(suggestion) < 10:
            raise forms.ValidationError(
                "Please provide at least 10 characters."
            )

        if len(suggestion) > 5000:
            raise forms.ValidationError(
                "Suggestion cannot exceed 5000 characters."
            )

        return suggestion