from datetime import timedelta

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class Role(models.TextChoices):
    SUPER_ADMIN = "SUPER_ADMIN", "Super administrateur"
    ADMIN = "ADMIN", "Administrateur"
    FORMATEUR = "FORMATEUR", "Formateur"
    ETUDIANT = "ETUDIANT", "Étudiant"


ADMIN_ROLES = (Role.SUPER_ADMIN, Role.ADMIN)
LANGUAGE_CHOICES = [("fr", "Français"), ("en", "English"), ("mg", "Malagasy")]


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("L'adresse e-mail est obligatoire.")
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("role", Role.ETUDIANT)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra["role"] = Role.SUPER_ADMIN
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Utilisateur identifié par e-mail. Le rôle est la source unique des droits."""

    email = models.EmailField(max_length=254)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ETUDIANT, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, editable=False)
    avatar = models.ImageField(
        upload_to="avatars/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    preferred_language = models.CharField(max_length=5, choices=LANGUAGE_CHOICES, default="fr")
    bio = models.TextField(blank=True)
    show_in_leaderboard = models.BooleanField(default=False)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="uniq_user_email_ci")]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        self.is_staff = self.role in ADMIN_ROLES
        self.is_superuser = self.role == Role.SUPER_ADMIN
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "role" in update_fields:
            kwargs["update_fields"] = list(set(update_fields) | {"is_staff", "is_superuser"})
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.first_name

    # --- Verrouillage après échecs de connexion ---
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def register_failed_login(self):
        if self.locked_until and self.locked_until <= timezone.now():
            self.failed_login_attempts = 0
            self.locked_until = None
        from siteconfig.services import login_limits

        max_attempts, lock_minutes = login_limits()
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = timezone.now() + timedelta(minutes=lock_minutes)
        self.save(update_fields=["failed_login_attempts", "locked_until"])

    def reset_failed_logins(self):
        if self.failed_login_attempts or self.locked_until:
            self.failed_login_attempts = 0
            self.locked_until = None
            self.save(update_fields=["failed_login_attempts", "locked_until"])

    def anonymize(self):
        """Suppression de compte : on retire les données personnelles, on garde l'intégrité."""
        if self.avatar:
            self.avatar.delete(save=False)
        self.email = f"supprime-{self.pk}@anonymise.invalid"
        self.first_name = "Compte"
        self.last_name = "supprimé"
        self.show_in_leaderboard = False
        self.is_active = False
        self.set_unusable_password()
        self.save()
