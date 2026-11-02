from datetime import date

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.text import slugify

from .models import Message, Profile


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    username = forms.CharField(label="Email or username", widget=forms.TextInput(attrs={"autofocus": True}))

    def clean(self):
        username = self.data.get("username", "").strip()
        if "@" in username:
            user = User.objects.filter(email__iexact=username).first()
            if user:
                self.cleaned_data["username"] = user.get_username()
        cleaned_data = super().clean()
        authenticated_user = self.get_user()
        if (
            settings.PUBLIC_DEMO_MODE
            and authenticated_user
            and not authenticated_user.username.startswith("sample_")
        ):
            raise ValidationError("Only fictional sample accounts can access this demonstration.")
        return cleaned_data


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    username = forms.CharField(required=False, widget=forms.HiddenInput)
    display_name = forms.CharField(label="Full Name", max_length=80)
    gender = forms.ChoiceField(choices=Profile.GENDER_CHOICES)
    date_of_birth = forms.DateField(
        label="Date of Birth",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("An account with this username already exists.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("username"):
            return cleaned_data
        email = cleaned_data.get("email", "")
        display_name = cleaned_data.get("display_name", "")
        base_username = slugify(email.partition("@")[0] or display_name)[:140] or "member"
        username = base_username
        suffix = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f"{base_username[:140 - len(str(suffix))]}{suffix}"
            suffix += 1
        cleaned_data["username"] = username
        return cleaned_data

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if dob >= today:
            raise forms.ValidationError("Please enter a valid date of birth.")
        if age < 18:
            raise forms.ValidationError("This demonstration portal is for adults aged 18 and above.")
        return dob


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = (
            "display_name", "date_of_birth", "gender", "city", "education", "profession",
            "interests", "about", "lifestyle_preferences", "languages", "avatar", "photo", "is_visible",
        )
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "about": forms.Textarea(attrs={"rows": 4}),
            "interests": forms.TextInput(attrs={"placeholder": "Cooking, hiking, music"}),
            "lifestyle_preferences": forms.TextInput(
                attrs={"placeholder": "Vegetarian, non-smoker, enjoys travel"}
            ),
            "languages": forms.TextInput(attrs={"placeholder": "Telugu"}),
            "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if dob >= today:
            raise forms.ValidationError("Please enter a valid date of birth.")
        if age < 18:
            raise forms.ValidationError("This demonstration portal is for adults aged 18 and above.")
        return dob

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo:
            extension = photo.name.rsplit(".", 1)[-1].lower() if "." in photo.name else ""
            if extension not in {"jpg", "jpeg", "png", "webp"}:
                raise forms.ValidationError("Choose a JPG, PNG or WebP profile photo.")
            if photo.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Profile photos must be 5 MB or smaller.")
        return photo


class MessageForm(forms.ModelForm):
    body = forms.CharField(
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={
            "rows": 2,
            "maxlength": 4000,
            "placeholder": "Write a thoughtful message...",
        }),
    )

    class Meta:
        model = Message
        fields = ("body",)

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write a message before sending.")
        return body
