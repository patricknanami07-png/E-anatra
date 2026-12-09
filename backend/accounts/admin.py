from django import forms
from django.contrib import admin
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User


class UserCreateForm(forms.ModelForm):
    password1 = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmation du mot de passe", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "role")

    def clean(self):
        data = super().clean()
        if data.get("password1") != data.get("password2"):
            raise ValidationError("Les mots de passe ne correspondent pas.")
        if data.get("password1"):
            validate_password(data["password1"], User(email=data.get("email", ""), first_name=data.get("first_name", "")))
        return data

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Un compte existe déjà avec cette adresse e-mail.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserChangeForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "role", "is_active", "preferred_language", "bio")


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """Comptes : créer un formateur ou un administrateur, changer un rôle, activer/désactiver, débloquer."""

    list_display = ("email", "first_name", "last_name", "role", "is_active", "date_joined")
    list_filter = ("role", "is_active")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("-date_joined",)
    actions = ["unlock"]
    readonly_fields = ("email", "last_login", "date_joined", "failed_login_attempts", "locked_until")
    change_fieldsets = (
        (None, {"fields": ("email", "first_name", "last_name", "role", "is_active")}),
        ("Profil", {"fields": ("preferred_language", "bio")}),
        ("Sécurité", {"fields": ("failed_login_attempts", "locked_until", "last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"fields": ("email", "first_name", "last_name", "role", "password1", "password2")}),)

    def get_fieldsets(self, request, obj=None):
        return self.add_fieldsets if obj is None else self.change_fieldsets

    def get_readonly_fields(self, request, obj=None):
        return () if obj is None else self.readonly_fields

    def get_form(self, request, obj=None, **kwargs):
        kwargs["form"] = UserCreateForm if obj is None else UserChangeForm
        return super().get_form(request, obj, **kwargs)

    def has_delete_permission(self, request, obj=None):
        return False  # un compte se désactive ou s'anonymise, il ne se supprime pas

    @admin.action(description="Débloquer les comptes (échecs de connexion)")
    def unlock(self, request, queryset):
        for user in queryset:
            user.reset_failed_logins()
        self.message_user(request, f"{queryset.count()} compte(s) débloqué(s).")
