from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class SanctionAwareJWTAuthentication(JWTAuthentication):
    """Authentification JWT qui refuse immédiatement un compte étudiant suspendu (sanction « compte entier »)."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        from moderation.services import active_restriction, restriction_payload

        sanction = active_restriction(user, "ACCOUNT")
        if sanction is not None:
            raise AuthenticationFailed(restriction_payload(sanction))
        return user, token
