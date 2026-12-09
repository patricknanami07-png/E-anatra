import re
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from audit.models import AuditLog

from .models import Role, User

PW = "Str0ng-Passw0rd!x"
NEW_PW = "An0ther-Str0ng-Pass!"


def make_user(email, role=Role.ETUDIANT, password=PW, **extra):
    return User.objects.create_user(email=email, password=password, role=role, first_name="Test", last_name="User", **extra)


class BaseTest(APITestCase):
    def setUp(self):
        cache.clear()

    def login(self, email, password=PW):
        return self.client.post("/api/auth/login/", {"email": email, "password": password})

    def auth_as(self, user, password=PW):
        res = self.login(user.email, password)
        self.assertEqual(res.status_code, 200, res.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        return res.data


class RegistrationTests(BaseTest):
    payload = {"email": "Eleve@Example.com", "first_name": "Eleve", "last_name": "Test", "password": PW, "accept_terms": True}

    def test_register_creates_student_and_ignores_role(self):
        res = self.client.post("/api/auth/register/", {**self.payload, "role": "SUPER_ADMIN", "is_staff": True})
        self.assertEqual(res.status_code, 201, res.data)
        user = User.objects.get(email="eleve@example.com")
        self.assertEqual(user.role, Role.ETUDIANT)
        self.assertFalse(user.is_staff)
        self.assertIsNotNone(user.terms_accepted_at)
        self.assertNotIn("password", res.data)

    def test_register_requires_terms(self):
        res = self.client.post("/api/auth/register/", {**self.payload, "accept_terms": False})
        self.assertEqual(res.status_code, 400)

    def test_register_rejects_weak_password(self):
        res = self.client.post("/api/auth/register/", {**self.payload, "password": "12345678"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)

    def test_register_rejects_duplicate_email_case_insensitive(self):
        make_user("eleve@example.com")
        res = self.client.post("/api/auth/register/", self.payload)
        self.assertEqual(res.status_code, 400)

    def test_register_is_audited(self):
        self.client.post("/api/auth/register/", self.payload)
        self.assertTrue(AuditLog.objects.filter(action="user.registered").exists())


class AuthTests(BaseTest):
    def test_login_success(self):
        make_user("a@example.com")
        res = self.login("A@example.com")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)
        self.assertEqual(res.data["user"]["role"], Role.ETUDIANT)
        self.assertTrue(AuditLog.objects.filter(action="auth.login_success").exists())

    def test_login_wrong_password(self):
        make_user("a@example.com")
        self.assertEqual(self.login("a@example.com", "mauvais").status_code, 401)
        self.assertTrue(AuditLog.objects.filter(action="auth.login_failed").exists())

    def test_account_locks_after_too_many_failures(self):
        user = make_user("a@example.com")
        for _ in range(5):
            self.login("a@example.com", "mauvais")
        user.refresh_from_db()
        self.assertTrue(user.is_locked())
        self.assertEqual(self.login("a@example.com", PW).status_code, 401)

    def test_lock_expires(self):
        user = make_user("a@example.com", failed_login_attempts=5, locked_until=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.login("a@example.com").status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.failed_login_attempts, 0)

    def test_inactive_user_cannot_login(self):
        make_user("a@example.com", is_active=False)
        self.assertEqual(self.login("a@example.com").status_code, 401)

    def test_logout_blacklists_refresh_token(self):
        user = make_user("a@example.com")
        tokens = self.auth_as(user)
        res = self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]})
        self.assertEqual(res.status_code, 204)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_me_requires_authentication(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_me_update_cannot_change_role_or_email(self):
        user = make_user("a@example.com")
        self.auth_as(user)
        res = self.client.patch("/api/auth/me/", {"first_name": "Nouveau", "role": "SUPER_ADMIN", "email": "x@example.com"})
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Nouveau")
        self.assertEqual(user.role, Role.ETUDIANT)
        self.assertEqual(user.email, "a@example.com")

    def test_change_password(self):
        user = make_user("a@example.com")
        tokens = self.auth_as(user)
        bad = self.client.post("/api/auth/change-password/", {"old_password": "faux", "new_password": NEW_PW})
        self.assertEqual(bad.status_code, 400)
        ok = self.client.post("/api/auth/change-password/", {"old_password": PW, "new_password": NEW_PW})
        self.assertEqual(ok.status_code, 200)
        self.client.credentials()
        self.assertEqual(self.login("a@example.com", PW).status_code, 401)
        self.assertEqual(self.login("a@example.com", NEW_PW).status_code, 200)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_password_reset_flow(self):
        make_user("a@example.com")
        res = self.client.post("/api/auth/password-reset/", {"email": "a@example.com"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r"uid=([^&\s]+)&token=(\S+)", mail.outbox[0].body).groups()
        done = self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": NEW_PW})
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(self.login("a@example.com", NEW_PW).status_code, 200)
        # le lien ne peut servir qu'une fois
        again = self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": PW})
        self.assertEqual(again.status_code, 400)

    def test_password_reset_unknown_email_gives_same_answer(self):
        res = self.client.post("/api/auth/password-reset/", {"email": "inconnu@example.com"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_password_reset_invalid_token(self):
        user = make_user("a@example.com")
        res = self.client.post("/api/auth/password-reset/confirm/", {"uid": "abc", "token": "faux", "new_password": NEW_PW})
        self.assertEqual(res.status_code, 400)
        self.assertTrue(user.check_password(PW))

    def test_data_export_and_account_deletion(self):
        user = make_user("a@example.com")
        self.auth_as(user)
        export = self.client.get("/api/auth/me/export/")
        self.assertEqual(export.status_code, 200)
        self.assertEqual(export.data["profil"]["email"], "a@example.com")
        wrong = self.client.post("/api/auth/me/delete/", {"password": "faux"})
        self.assertEqual(wrong.status_code, 400)
        ok = self.client.post("/api/auth/me/delete/", {"password": PW})
        self.assertEqual(ok.status_code, 204)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.email.startswith("supprime-"))

    def test_admin_cannot_delete_own_account_via_self_service(self):
        admin = make_user("admin@example.com", Role.ADMIN)
        self.auth_as(admin)
        self.assertEqual(self.client.post("/api/auth/me/delete/", {"password": PW}).status_code, 403)


class RoleProtectionTests(BaseTest):
    def test_anonymous_gets_401_on_admin_api(self):
        self.assertEqual(self.client.get("/api/admin/users/").status_code, 401)

    def test_student_and_trainer_get_403_on_admin_api(self):
        for role, email in ((Role.ETUDIANT, "s@example.com"), (Role.FORMATEUR, "f@example.com")):
            self.client.credentials()
            self.auth_as(make_user(email, role))
            self.assertEqual(self.client.get("/api/admin/users/").status_code, 403)
            self.assertEqual(self.client.get("/api/admin/audit-logs/").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/users/", {"email": "z@example.com"}).status_code, 403)

    def test_role_changes_are_forbidden_to_student_through_profile(self):
        student = make_user("s@example.com")
        self.auth_as(student)
        self.client.patch("/api/auth/me/", {"role": "ADMIN"})
        student.refresh_from_db()
        self.assertEqual(student.role, Role.ETUDIANT)

    def test_role_property_drives_staff_flags(self):
        user = make_user("x@example.com", Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        user.role = Role.ETUDIANT
        user.save(update_fields=["role"])
        user.refresh_from_db()
        self.assertFalse(user.is_staff)


class AdminUserManagementTests(BaseTest):
    new_user = {"email": "new@example.com", "first_name": "New", "last_name": "User", "password": PW}

    def setUp(self):
        super().setUp()
        self.super_admin = make_user("super@example.com", Role.SUPER_ADMIN)
        self.admin = make_user("admin@example.com", Role.ADMIN)
        self.student = make_user("student@example.com")

    def test_admin_lists_and_filters_users(self):
        self.auth_as(self.admin)
        res = self.client.get("/api/admin/users/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 3)
        res = self.client.get("/api/admin/users/?role=ETUDIANT&q=student")
        self.assertEqual(res.data["count"], 1)

    def test_admin_creates_trainer_but_not_admin(self):
        self.auth_as(self.admin)
        ok = self.client.post("/api/admin/users/", {**self.new_user, "role": "FORMATEUR"})
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertNotIn("password", ok.data)
        bad = self.client.post("/api/admin/users/", {**self.new_user, "email": "n2@example.com", "role": "ADMIN"})
        self.assertEqual(bad.status_code, 400)

    def test_super_admin_creates_admin(self):
        self.auth_as(self.super_admin)
        res = self.client.post("/api/admin/users/", {**self.new_user, "role": "ADMIN"})
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(AuditLog.objects.filter(action="admin.user_created", actor=self.super_admin).exists())

    def test_admin_cannot_touch_super_admin(self):
        self.auth_as(self.admin)
        res = self.client.patch(f"/api/admin/users/{self.super_admin.pk}/", {"first_name": "Hack"})
        self.assertEqual(res.status_code, 403)
        res = self.client.post(f"/api/admin/users/{self.super_admin.pk}/deactivate/")
        self.assertEqual(res.status_code, 403)

    def test_admin_cannot_promote_student_to_admin(self):
        self.auth_as(self.admin)
        res = self.client.patch(f"/api/admin/users/{self.student.pk}/", {"role": "ADMIN"})
        self.assertEqual(res.status_code, 400)

    def test_role_change_is_audited(self):
        self.auth_as(self.admin)
        res = self.client.patch(f"/api/admin/users/{self.student.pk}/", {"role": "FORMATEUR"})
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(AuditLog.objects.filter(action="admin.role_changed", target_id=str(self.student.pk)).exists())

    def test_cannot_change_own_role_or_deactivate_self(self):
        self.auth_as(self.super_admin)
        res = self.client.patch(f"/api/admin/users/{self.super_admin.pk}/", {"role": "ADMIN"})
        self.assertEqual(res.status_code, 400)
        res = self.client.post(f"/api/admin/users/{self.super_admin.pk}/deactivate/")
        self.assertEqual(res.status_code, 400)

    def test_password_cannot_be_set_by_patch(self):
        self.auth_as(self.admin)
        res = self.client.patch(f"/api/admin/users/{self.student.pk}/", {"password": NEW_PW})
        self.assertEqual(res.status_code, 400)

    def test_deactivate_blocks_login_and_activate_restores(self):
        self.auth_as(self.admin)
        res = self.client.post(f"/api/admin/users/{self.student.pk}/deactivate/")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["is_active"])
        probe = self.client_class()
        self.assertEqual(probe.post("/api/auth/login/", {"email": "student@example.com", "password": PW}).status_code, 401)
        self.client.post(f"/api/admin/users/{self.student.pk}/activate/")
        self.assertEqual(probe.post("/api/auth/login/", {"email": "student@example.com", "password": PW}).status_code, 200)

    def test_deactivation_revokes_existing_sessions(self):
        tokens = self.auth_as(self.student)
        self.client.credentials()
        self.auth_as(self.admin)
        self.client.post(f"/api/admin/users/{self.student.pk}/deactivate/")
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_unlock(self):
        self.student.failed_login_attempts = 5
        self.student.locked_until = timezone.now() + timedelta(minutes=10)
        self.student.save()
        self.auth_as(self.admin)
        res = self.client.post(f"/api/admin/users/{self.student.pk}/unlock/")
        self.assertEqual(res.status_code, 200)
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_locked())

    def test_admin_sends_password_reset(self):
        self.auth_as(self.admin)
        res = self.client.post(f"/api/admin/users/{self.student.pk}/send-password-reset/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["student@example.com"])

    def test_audit_logs_visible_to_admin(self):
        self.auth_as(self.admin)
        res = self.client.get("/api/admin/audit-logs/")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.data["count"], 1)


class HealthTests(BaseTest):
    def test_health(self):
        res = self.client.get("/api/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")
