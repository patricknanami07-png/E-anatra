from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from audit.models import AuditLog
from audit.services import log_action

from .models import Role, User
from .services import active_super_admin_count, can_assign_role, can_manage_user

GENERIC_LOGIN_ERROR = "Identifiants invalides ou compte temporairement verrouillé."


def check_password_strength(password, user=None):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "role", "avatar",
            "preferred_language", "show_in_leaderboard", "bio", "date_joined",
        ]
        read_only_fields = ["id", "email", "role", "date_joined"]

    def validate_bio(self, value):
        if len(value) > 1000:
            raise serializers.ValidationError("1000 caractères maximum.")
        return value

    def validate_avatar(self, value):
        if value and value.size > settings.AVATAR_MAX_BYTES:
            raise serializers.ValidationError("Image trop lourde (2 Mo maximum).")
        return value


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    accept_terms = serializers.BooleanField()

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Un compte existe déjà avec cette adresse e-mail.")
        return value

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError("Vous devez accepter les conditions générales.")
        return value

    def validate(self, attrs):
        candidate = User(email=attrs["email"], first_name=attrs["first_name"], last_name=attrs["last_name"])
        try:
            check_password_strength(attrs["password"], candidate)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"password": exc.detail})
        return attrs

    def create(self, validated_data):
        validated_data.pop("accept_terms")
        # Le rôle n'est jamais lu depuis la requête : une inscription publique = ÉTUDIANT.
        return User.objects.create_user(
            role=Role.ETUDIANT, terms_accepted_at=timezone.now(), **validated_data
        )


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        request = self.context.get("request")
        email = (attrs.get("email") or "").strip().lower()
        attrs["email"] = email
        user = User.objects.filter(email__iexact=email).first()

        if user and user.is_locked():
            log_action("auth.login_blocked", request, actor_email=email, metadata={"reason": "locked"})
            raise AuthenticationFailed(GENERIC_LOGIN_ERROR)

        try:
            data = super().validate(attrs)
        except AuthenticationFailed:
            if user:
                user.register_failed_login()
            log_action("auth.login_failed", request, actor_email=email)
            raise AuthenticationFailed(GENERIC_LOGIN_ERROR)

        from moderation.services import active_restriction, restriction_payload

        sanction = active_restriction(self.user, "ACCOUNT")
        if sanction is not None:
            log_action("auth.login_blocked", request, actor=self.user, metadata={"reason": "suspended"})
            raise AuthenticationFailed(restriction_payload(sanction))
        self.user.reset_failed_logins()
        log_action("auth.login_success", request, actor=self.user)
        data["user"] = UserSerializer(self.user, context=self.context).data
        return data


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mot de passe actuel incorrect.")
        return value

    def validate_new_password(self, value):
        check_password_strength(value, self.context["request"].user)
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        invalid = serializers.ValidationError({"detail": "Lien invalide ou expiré."})
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(attrs["uid"])))
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise invalid
        if not user.is_active or not default_token_generator.check_token(user, attrs["token"]):
            raise invalid
        try:
            check_password_strength(attrs["new_password"], user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.detail})
        attrs["user"] = user
        return attrs


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mot de passe incorrect.")
        return value


class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "role", "is_active", "password",
            "date_joined", "last_login", "locked_until", "failed_login_attempts",
        ]
        read_only_fields = ["id", "is_active", "date_joined", "last_login", "locked_until", "failed_login_attempts"]

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Un compte existe déjà avec cette adresse e-mail.")
        return value

    def validate_role(self, value):
        if not can_assign_role(self.context["request"].user, value):
            raise serializers.ValidationError("Vous ne pouvez pas attribuer ce rôle.")
        return value

    def validate(self, attrs):
        actor = self.context["request"].user
        if self.instance is None:
            if "password" not in attrs:
                raise serializers.ValidationError({"password": "Ce champ est obligatoire."})
            candidate = User(email=attrs.get("email", ""), first_name=attrs.get("first_name", ""), last_name=attrs.get("last_name", ""))
            try:
                check_password_strength(attrs["password"], candidate)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"password": exc.detail})
            return attrs

        if "password" in attrs:
            raise serializers.ValidationError(
                {"password": "Utilisez la procédure de réinitialisation par e-mail pour changer un mot de passe."}
            )
        if not can_manage_user(actor, self.instance):
            raise PermissionDenied("Vous ne pouvez pas modifier cet utilisateur.")
        new_role = attrs.get("role")
        if new_role and new_role != self.instance.role:
            if self.instance.pk == actor.pk:
                raise serializers.ValidationError({"role": "Vous ne pouvez pas modifier votre propre rôle."})
            if self.instance.role == Role.SUPER_ADMIN and active_super_admin_count() <= 1:
                raise serializers.ValidationError(
                    {"role": "Impossible de rétrograder le dernier Super administrateur actif."}
                )
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "action", "actor_email", "target_type", "target_id", "target_label", "metadata", "ip_address"]
