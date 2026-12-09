from rest_framework.permissions import BasePermission

from .models import Role


def role_required(*roles):
    """Fabrique une permission DRF : l'utilisateur doit être connecté, actif et avoir l'un des rôles."""

    class _RolePermission(BasePermission):
        message = "Vous n'avez pas les droits nécessaires pour cette action."

        def has_permission(self, request, view):
            user = request.user
            return bool(user and user.is_authenticated and user.is_active and user.role in roles)

    return _RolePermission


IsSuperAdmin = role_required(Role.SUPER_ADMIN)
IsAdminRole = role_required(Role.SUPER_ADMIN, Role.ADMIN)
IsFormateur = role_required(Role.FORMATEUR)
IsEtudiant = role_required(Role.ETUDIANT)
IsFormateurOrAdmin = role_required(Role.SUPER_ADMIN, Role.ADMIN, Role.FORMATEUR)
