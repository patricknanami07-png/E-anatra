import logging

from django.db.models import Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from audit.models import AuditLog
from audit.services import log_action

from .models import ADMIN_ROLES, Role, User
from .permissions import IsAdminRole
from .serializers import (
    AdminUserSerializer,
    AuditLogSerializer,
    ChangePasswordSerializer,
    DeleteAccountSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .services import (
    active_super_admin_count,
    can_manage_user,
    revoke_all_tokens,
    send_password_reset_email,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- Authentification
class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "register"

    def post(self, request):
        from siteconfig.services import registrations_open

        if not registrations_open():
            return Response(
                {"detail": "Les inscriptions sont temporairement fermées.", "code": "registrations_closed"}, status=403
            )
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action("user.registered", request, actor=user, target=user)
        return Response(UserSerializer(user, context={"request": request}).data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_scope = "login"


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response({"detail": "Jeton de rafraîchissement requis."}, status=400)
        try:
            token = RefreshToken(refresh)
            if str(token.get("user_id")) != str(request.user.pk):
                raise TokenError("Jeton d'un autre utilisateur.")
            token.blacklist()
        except TokenError:
            return Response({"detail": "Jeton invalide ou déjà révoqué."}, status=400)
        log_action("auth.logout", request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class MeExportView(APIView):
    """Export des données personnelles (droit d'accès)."""

    def get(self, request):
        user = request.user
        journal = list(
            AuditLog.objects.filter(actor=user).values("created_at", "action", "ip_address", "metadata")
        )
        log_action("user.data_exported", request, target=user)
        return Response(
            {
                "profil": UserSerializer(user, context={"request": request}).data,
                "conditions_acceptees_le": user.terms_accepted_at,
                "journal_activite": journal,
            }
        )


class MeDeleteView(APIView):
    """Suppression du compte (anonymisation) après confirmation du mot de passe."""

    def post(self, request):
        user = request.user
        if user.role in ADMIN_ROLES:
            return Response(
                {"detail": "Un compte administrateur doit être supprimé par un Super administrateur."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = DeleteAccountSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        log_action("user.account_deleted", request, target=user)
        revoke_all_tokens(user)
        user.anonymize()
        AuditLog.objects.filter(actor=user).update(actor_email="")
        AuditLog.objects.filter(target_id=str(user.pk), target_type="User").update(target_label=user.email)
        logger.info("Compte anonymisé (id=%s)", user.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChangePasswordView(APIView):
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        revoke_all_tokens(user)
        log_action("auth.password_changed", request)
        return Response({"detail": "Mot de passe modifié. Veuillez vous reconnecter."})


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            try:
                send_password_reset_email(user)
                log_action("auth.password_reset_requested", request, actor=user)
            except Exception:
                logger.exception("Envoi de l'e-mail de réinitialisation impossible")
        # Réponse identique que le compte existe ou non (pas d'énumération).
        return Response({"detail": "Si un compte existe pour cette adresse, un e-mail vient d'être envoyé."})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        user.reset_failed_logins()
        revoke_all_tokens(user)
        log_action("auth.password_reset_done", request, actor=user)
        return Response({"detail": "Mot de passe réinitialisé. Vous pouvez vous connecter."})


# ---------------------------------------------------------------- Administration
class AdminUserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Gestion des utilisateurs (ADMIN et SUPER ADMIN). Pas de suppression physique ici."""

    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminRole]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = User.objects.all().order_by("-date_joined")
        params = self.request.query_params
        if params.get("role") in Role.values:
            qs = qs.filter(role=params["role"])
        if params.get("is_active") in ("true", "false"):
            qs = qs.filter(is_active=params["is_active"] == "true")
        q = params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        return qs

    def perform_create(self, serializer):
        user = serializer.save()
        log_action("admin.user_created", self.request, target=user, metadata={"role": user.role})

    def perform_update(self, serializer):
        old_role = serializer.instance.role
        user = serializer.save()
        log_action("admin.user_updated", self.request, target=user)
        if user.role != old_role:
            log_action(
                "admin.role_changed", self.request, target=user,
                metadata={"from": old_role, "to": user.role},
            )

    def _manageable_target(self):
        target = self.get_object()
        if not can_manage_user(self.request.user, target):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Vous ne pouvez pas gérer cet utilisateur.")
        return target

    def _response(self, user):
        return Response(AdminUserSerializer(user, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        target = self._manageable_target()
        if target.pk == request.user.pk:
            raise ValidationError({"detail": "Vous ne pouvez pas désactiver votre propre compte."})
        if target.role == Role.SUPER_ADMIN and target.is_active and active_super_admin_count() <= 1:
            raise ValidationError({"detail": "Impossible de désactiver le dernier Super administrateur actif."})
        target.is_active = False
        target.save(update_fields=["is_active"])
        revoke_all_tokens(target)
        log_action("admin.user_deactivated", request, target=target)
        return self._response(target)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        target = self._manageable_target()
        target.is_active = True
        target.save(update_fields=["is_active"])
        log_action("admin.user_activated", request, target=target)
        return self._response(target)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        target = self._manageable_target()
        target.reset_failed_logins()
        log_action("admin.user_unlocked", request, target=target)
        return self._response(target)

    @action(detail=True, methods=["post"], url_path="send-password-reset")
    def send_password_reset(self, request, pk=None):
        target = self._manageable_target()
        if not target.is_active:
            raise ValidationError({"detail": "Le compte est désactivé."})
        try:
            send_password_reset_email(target)
        except Exception:
            logger.exception("Envoi de l'e-mail de réinitialisation impossible")
            return Response({"detail": "Échec de l'envoi de l'e-mail."}, status=status.HTTP_502_BAD_GATEWAY)
        log_action("admin.password_reset_sent", request, target=target)
        return Response({"detail": "E-mail de réinitialisation envoyé."})


class AuditLogListView(ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = AuditLog.objects.all()
        params = self.request.query_params
        if params.get("action"):
            qs = qs.filter(action=params["action"])
        q = params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(actor_email__icontains=q) | Q(target_label__icontains=q))
        return qs
