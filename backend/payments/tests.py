import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from accounts.tests import make_user
from audit.models import AuditLog
from courses.models import Category, CourseAccessGrant, Enrollment, School
from learning.models import Notification
from learning.tests import LearningBase

from . import providers
from .models import PaymentMethod, Plan, Subscription, SubscriptionStatus, Transaction, TransactionStatus


def png():
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, "PNG")
    return buffer.getvalue()


class PaymentBase(LearningBase):
    def setUp(self):
        super().setUp()
        self.tmp, self.media = tempfile.mkdtemp(), tempfile.mkdtemp()
        for path in (self.tmp, self.media):
            self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        override = override_settings(PRIVATE_MEDIA_ROOT=self.tmp, MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.method = PaymentMethod.objects.create(
            name="MVola", beneficiary_name="Rakoto", account_number="034 00 000 00",
            instructions="Envoyez le montant puis saisissez la référence.", internal_note="Compte perso du gérant",
        )
        self.premium = self.build_course("Cours premium", is_premium=True, price=50000, category=self.cat2)
        self.plan = Plan.objects.create(name="Mensuel", price=20000, duration_days=30)

    def pay(self, **extra):
        data = {"course": self.premium.pk, "method": self.method.pk, "reference": "MP240101.1234", **extra}
        return self.client.post("/api/payments/transactions/", data, format="multipart" if "proof" in data else "json")

    def pay_plan(self, reference="PLAN-1", **extra):
        return self.client.post(
            "/api/payments/transactions/", {"plan": self.plan.pk, "method": self.method.pk, "reference": reference, **extra}
        )

    def confirm(self, tx_id, **data):
        self.as_user(self.admin)
        return self.client.post(f"/api/admin/transactions/{tx_id}/confirm/", data)

    def locked_status(self, user=None):
        self.as_user(user or self.student)
        return self.client.get(f"/api/learn/lessons/{self.premium.locked_lesson.pk}/").status_code

    def raw_tx(self, user=None, status=TransactionStatus.PENDING, **kw):
        values = dict(user=user or self.student, course=self.premium, amount=Decimal("50000"), currency="MGA",
                      method=self.method, method_name="MVola", status=status)
        values.update(kw)
        return Transaction.objects.create(**values)


# ================================================================ Page de paiement et offres
class CatalogTests(PaymentBase):
    def test_methods_hide_internal_data(self):
        PaymentMethod.objects.create(name="Inactif", is_active=False)
        self.as_user(self.student)
        res = self.client.get("/api/payments/methods/")
        self.assertEqual([m["name"] for m in res.data], ["MVola"])
        self.assertNotIn("internal_note", res.data[0])
        self.assertNotIn("provider", res.data[0])
        self.assertEqual(res.data[0]["account_number"], "034 00 000 00")
        self.client.credentials()
        self.assertEqual(self.client.get("/api/payments/methods/").status_code, 401)

    def test_admin_changes_are_instantly_visible_to_students(self):
        self.as_user(self.admin)
        res = self.client.patch(f"/api/admin/payment-methods/{self.method.pk}/", {"account_number": "032 11 111 11", "instructions": "Nouvelles instructions"})
        self.assertEqual(res.status_code, 200, res.data)
        self.as_user(self.student)
        data = self.client.get("/api/payments/methods/").data[0]
        self.assertEqual((data["account_number"], data["instructions"]), ("032 11 111 11", "Nouvelles instructions"))

    def test_public_plans(self):
        Plan.objects.create(name="Archivé", price=1, duration_days=1, is_active=False)
        self.plan.schools.add(self.school)
        res = self.client.get("/api/payments/plans/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual([p["name"] for p in res.data], ["Mensuel"])
        self.assertEqual(res.data[0]["schools"][0]["slug"], "freelance")
        self.assertEqual(res.data[0]["duration_days"], 30)


# ================================================================ Achat par l'étudiant
class PurchaseTests(PaymentBase):
    def test_course_payment_is_pending_with_server_side_amount_and_grants_nothing(self):
        self.as_user(self.student)
        res = self.pay(amount=1, status="CONFIRMED", payer_phone="0340000000")
        self.assertEqual(res.status_code, 201, res.data)
        tx = Transaction.objects.get()
        self.assertEqual((tx.amount, tx.currency, tx.status), (Decimal("50000"), "MGA", TransactionStatus.PENDING))
        self.assertEqual(tx.method_name, "MVola")
        self.assertEqual(res.data["course"]["slug"], self.premium.slug)
        self.assertEqual(self.locked_status(), 403)
        self.assertFalse(Enrollment.objects.filter(user=self.student, course=self.premium).exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, title="Paiement à vérifier").exists())
        self.assertEqual([e.action for e in tx.events.all()], ["CREATED"])

    def test_input_validation(self):
        free = self.build_course("Gratuit", category=self.cat)
        draft = self.build_course("Brouillon", status="DRAFT", is_premium=True, price=100, category=self.cat)
        inactive = PaymentMethod.objects.create(name="Fermé", is_active=False)
        closed_plan = Plan.objects.create(name="Fermée", price=10, duration_days=5, is_active=False)
        self.as_user(self.student)
        bad = [
            {"course": self.premium.pk, "plan": self.plan.pk, "method": self.method.pk, "reference": "R"},
            {"method": self.method.pk, "reference": "R"},
            {"course": self.premium.pk, "method": self.method.pk},                          # ni référence ni preuve
            {"course": self.premium.pk, "method": inactive.pk, "reference": "R"},
            {"course": free.pk, "method": self.method.pk, "reference": "R"},                # non premium
            {"course": draft.pk, "method": self.method.pk, "reference": "R"},               # non publiée
            {"plan": closed_plan.pk, "method": self.method.pk, "reference": "R"},
        ]
        for payload in bad:
            self.assertEqual(self.client.post("/api/payments/transactions/", payload).status_code, 400, payload)
        self.assertFalse(Transaction.objects.exists())

    def test_one_pending_payment_per_purchase(self):
        self.as_user(self.student)
        self.assertEqual(self.pay().status_code, 201)
        res = self.pay(reference="AUTRE")
        self.assertEqual((res.status_code, res.data["code"]), (409, "pending_exists"))

    def test_reference_cannot_be_reused(self):
        other = make_user("s2@e.com")
        self.as_user(self.student)
        first = self.pay(reference="ABC123").data["id"]
        self.as_user(other)
        res = self.pay(reference="abc123")
        self.assertEqual((res.status_code, res.data["code"]), (409, "duplicate_reference"))
        self.confirm_refusal(first)
        self.as_user(other)
        self.assertEqual(self.pay(reference="abc123").status_code, 201)  # libre après un refus

    def confirm_refusal(self, tx_id):
        self.as_user(self.admin)
        self.client.post(f"/api/admin/transactions/{tx_id}/refuse/", {"reason": "Montant incorrect"})

    def test_proof_validation_upload_and_signed_link(self):
        self.as_user(self.student)
        self.assertEqual(self.pay(reference="", proof=SimpleUploadedFile("faux.png", b"pas une image")).status_code, 400)
        self.assertEqual(self.pay(reference="", proof=SimpleUploadedFile("virus.exe", b"MZ")).status_code, 400)
        res = self.pay(reference="", proof=SimpleUploadedFile("capture.png", png()))
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data["has_proof"])
        tx_id = res.data["id"]

        link = self.client.get(f"/api/payments/transactions/{tx_id}/proof-link/").data["url"]
        self.client.credentials()
        file_res = self.client.get(link)
        self.assertEqual((file_res.status_code, b"".join(file_res.streaming_content)), (200, png()))
        file_res.close()
        self.assertEqual(self.client.get(link[:-3] + "xyz/").status_code, 403)

        self.as_user(make_user("s2@e.com"))
        self.assertEqual(self.client.get(f"/api/payments/transactions/{tx_id}/proof-link/").status_code, 404)
        self.as_user(self.admin)
        admin_link = self.client.get(f"/api/admin/transactions/{tx_id}/proof-link/").data["url"]
        self.client.credentials()
        self.assertEqual(self.client.get(admin_link).status_code, 200)

    def test_adding_and_replacing_proof_later(self):
        self.as_user(self.student)
        tx_id = self.pay().data["id"]
        url = f"/api/payments/transactions/{tx_id}/proof/"
        self.assertEqual(self.client.post(url, {"proof": SimpleUploadedFile("a.png", png())}, format="multipart").status_code, 200)
        self.assertEqual(self.client.post(url, {"proof": SimpleUploadedFile("b.png", png())}, format="multipart").status_code, 200)
        self.assertEqual(len(list((Path(self.tmp) / "proofs").rglob("*.png"))), 1)
        self.assertEqual(self.client.post(url, {}, format="multipart").status_code, 400)
        self.assertEqual([e.action for e in Transaction.objects.get(pk=tx_id).events.all()], ["CREATED", "PROOF_ADDED", "PROOF_ADDED"])

    def test_cancel_pending_only(self):
        self.as_user(self.student)
        tx_id = self.pay().data["id"]
        self.assertEqual(self.client.post(f"/api/payments/transactions/{tx_id}/cancel/").data["status"], "CANCELED")
        self.assertEqual(self.pay(reference="NEW").status_code, 201)  # on peut refaire une demande
        done = self.raw_tx(status=TransactionStatus.CONFIRMED, course=self.build_course("Autre premium", is_premium=True, price=10, category=self.cat))
        self.assertEqual(self.client.post(f"/api/payments/transactions/{done.pk}/cancel/").status_code, 400)

    def test_students_only_see_their_own_payments(self):
        mine, theirs = self.raw_tx(), self.raw_tx(user=make_user("s2@e.com"))
        self.as_user(self.student)
        ids = [t["id"] for t in self.client.get("/api/payments/transactions/").data["results"]]
        self.assertEqual(ids, [mine.pk])
        self.assertEqual(self.client.get(f"/api/payments/transactions/{theirs.pk}/").status_code, 404)
        self.assertEqual(self.client.get("/api/payments/transactions/?status=CONFIRMED").data["count"], 0)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/payments/transactions/").status_code, 401)

    def test_cannot_buy_what_you_already_have(self):
        CourseAccessGrant.objects.create(user=self.student, course=self.premium)
        self.as_user(self.student)
        res = self.pay()
        self.assertEqual((res.status_code, res.data["code"]), (409, "already_has_access"))


# ================================================================ Décisions de l'administration
class ReviewTests(PaymentBase):
    def test_confirmation_activates_course_access(self):
        self.as_user(self.student)
        tx_id = self.pay().data["id"]
        self.assertEqual(self.locked_status(), 403)
        res = self.confirm(tx_id)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual((res.data["status"], res.data["reviewed_by"]), ("CONFIRMED", self.admin.full_name))
        self.assertEqual(self.locked_status(), 200)
        grant = CourseAccessGrant.objects.get(user=self.student, course=self.premium)
        self.assertEqual(grant.reason, f"Paiement #{tx_id}")
        self.assertTrue(Enrollment.objects.filter(user=self.student, course=self.premium).exists())
        self.assertTrue(Notification.objects.filter(user=self.student, title="Paiement confirmé").exists())
        self.assertEqual([e["action"] for e in res.data["events"]], ["CREATED", "CONFIRMED"])
        self.assertTrue(AuditLog.objects.filter(action="payment.confirmed", actor=self.admin).exists())
        self.assertEqual(self.confirm(tx_id).status_code, 400)  # une seule confirmation

    def test_confirmation_needs_reference_or_proof(self):
        tx = self.raw_tx()
        self.assertEqual(self.confirm(tx.pk).status_code, 400)
        self.assertEqual(Transaction.objects.get(pk=tx.pk).status, TransactionStatus.PENDING)
        self.assertFalse(CourseAccessGrant.objects.exists())

    def test_received_amount_must_cover_the_price(self):
        tx = self.raw_tx(reference="REF1")
        self.assertEqual(self.confirm(tx.pk, received_amount="1000").status_code, 400)
        self.assertEqual(self.confirm(tx.pk, received_amount="50000").status_code, 200)
        self.assertEqual(Transaction.objects.get(pk=tx.pk).received_amount, Decimal("50000"))

    def test_refusal_needs_reason_and_gives_no_access(self):
        self.as_user(self.student)
        tx_id = self.pay().data["id"]
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/transactions/{tx_id}/refuse/", {}).status_code, 400)
        res = self.client.post(f"/api/admin/transactions/{tx_id}/refuse/", {"reason": "Référence introuvable"})
        self.assertEqual((res.status_code, res.data["status"]), (200, "REFUSED"))
        self.assertEqual(self.locked_status(), 403)
        mine = self.client.get(f"/api/payments/transactions/{tx_id}/").data
        self.assertEqual(mine["refusal_reason"], "Référence introuvable")
        self.assertTrue(Notification.objects.filter(user=self.student, title="Paiement refusé").exists())
        self.as_user(self.admin)
        self.assertEqual(self.confirm(tx_id).status_code, 400)  # un paiement refusé ne se confirme pas

    def test_only_admins_can_decide(self):
        tx = self.raw_tx(reference="R")
        for user in (self.student, self.teacher):
            self.as_user(user)
            for action in ("confirm", "refuse", "refund"):
                self.assertEqual(self.client.post(f"/api/admin/transactions/{tx.pk}/{action}/", {"reason": "x"}).status_code, 403)
            self.assertEqual(self.client.get("/api/admin/transactions/").status_code, 403)
            self.assertEqual(self.client.get("/api/admin/payments/summary/").status_code, 403)
        self.assertEqual(Transaction.objects.get(pk=tx.pk).status, TransactionStatus.PENDING)

    def test_refund_revokes_access(self):
        self.as_user(self.student)
        tx_id = self.pay().data["id"]
        self.confirm(tx_id)
        self.assertEqual(self.locked_status(), 200)
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/transactions/{tx_id}/refund/", {}).status_code, 400)
        res = self.client.post(f"/api/admin/transactions/{tx_id}/refund/", {"reason": "Demande de l'étudiant"})
        self.assertEqual((res.status_code, res.data["status"]), (200, "REFUNDED"))
        self.assertEqual(res.data["refunded_by"], self.admin.full_name)
        self.assertEqual(self.locked_status(), 403)
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/transactions/{tx_id}/refund/", {"reason": "x"}).status_code, 400)
        pending = self.raw_tx(reference="Z", course=self.build_course("Autre", is_premium=True, price=5, category=self.cat))
        self.assertEqual(self.client.post(f"/api/admin/transactions/{pending.pk}/refund/", {"reason": "x"}).status_code, 400)

    def test_list_filters_detail_and_duplicate_flag(self):
        s2 = make_user("s2@e.com")
        a = self.raw_tx(reference="ABC")
        b = self.raw_tx(user=s2, reference="abc", course=self.build_course("Autre", is_premium=True, price=5, category=self.cat))
        c = self.raw_tx(status=TransactionStatus.REFUSED, reference="OLD", plan=self.plan, course=None, amount=Decimal("20000"))
        self.as_user(self.admin)
        ids = lambda qs: sorted(t["id"] for t in self.client.get("/api/admin/transactions/" + qs).data["results"])
        self.assertEqual(ids(""), sorted([a.pk, b.pk, c.pk]))
        self.assertEqual(ids("?status=PENDING"), sorted([a.pk, b.pk]))
        self.assertEqual(ids("?kind=plan"), [c.pk])
        self.assertEqual(ids("?kind=course&user=" + str(s2.pk)), [b.pk])
        self.assertEqual(ids("?q=s2@e.com"), [b.pk])
        self.assertEqual(ids("?q=OLD"), [c.pk])
        self.assertEqual(ids("?method=" + str(self.method.pk + 99)), [])
        self.assertEqual(ids("?date_from=" + (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%d")), [])
        detail = self.client.get(f"/api/admin/transactions/{a.pk}/").data
        self.assertEqual(detail["user"]["email"], "s@e.com")
        self.assertTrue(detail["duplicate_reference"])
        self.assertFalse(self.client.get(f"/api/admin/transactions/{c.pk}/").data["duplicate_reference"])

    def test_summary(self):
        self.raw_tx(status=TransactionStatus.CONFIRMED, amount=Decimal("1000"))
        self.raw_tx(status=TransactionStatus.CONFIRMED, amount=Decimal("2000"), user=make_user("s2@e.com"))
        self.raw_tx(status=TransactionStatus.REFUNDED, amount=Decimal("500"), user=make_user("s3@e.com"))
        self.raw_tx(user=make_user("s4@e.com"))
        self.as_user(self.admin)
        res = self.client.get("/api/admin/payments/summary/").data
        self.assertEqual(float(res["confirmed_revenue"]["MGA"]), 3000.0)
        self.assertEqual(float(res["refunded_total"]["MGA"]), 500.0)
        self.assertEqual((res["counts"]["CONFIRMED"], res["counts"]["PENDING"], res["pending_to_review"]), (2, 1, 1))


# ================================================================ Abonnements
class SubscriptionTests(PaymentBase):
    def buy_plan(self, reference="PLAN-1"):
        self.as_user(self.student)
        tx_id = self.pay_plan(reference).data["id"]
        self.confirm(tx_id)
        return tx_id

    def test_plan_payment_activates_subscription_access(self):
        self.assertEqual(self.locked_status(), 403)
        tx_id = self.buy_plan()
        sub = Subscription.objects.get(user=self.student)
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertAlmostEqual((sub.ends_at - timezone.now()).total_seconds(), 30 * 86400, delta=120)
        self.assertEqual(Transaction.objects.get(pk=tx_id).days_granted, 30)
        self.assertEqual(self.locked_status(), 200)
        self.assertEqual(self.client.post(f"/api/catalog/courses/{self.premium.slug}/enroll/").status_code, 201)
        self.assertTrue(self.client.get(f"/api/catalog/courses/{self.premium.slug}/").data["has_full_access"])
        mine = self.client.get("/api/payments/subscriptions/").data
        self.assertEqual((len(mine), mine[0]["is_active"], mine[0]["plan"]["name"]), (1, True, "Mensuel"))

    def test_plan_can_be_limited_to_schools(self):
        trading = School.objects.create(name="Trading", slug="trading")
        trading_cat = Category.objects.create(school=trading, name="Forex", slug="forex")
        other = self.build_course("Premium trading", is_premium=True, price=100, category=trading_cat)
        self.plan.schools.add(self.school)
        self.buy_plan()
        self.assertEqual(self.locked_status(), 200)
        self.as_user(self.student)
        self.assertEqual(self.client.get(f"/api/learn/lessons/{other.locked_lesson.pk}/").status_code, 403)

    def test_renewal_extends_the_active_subscription(self):
        self.buy_plan("PLAN-1")
        self.buy_plan("PLAN-2")
        self.assertEqual(Subscription.objects.count(), 1)
        sub = Subscription.objects.get()
        self.assertAlmostEqual((sub.ends_at - timezone.now()).total_seconds(), 60 * 86400, delta=120)
        self.assertEqual(list(Transaction.objects.order_by("id").values_list("is_renewal", flat=True)), [False, True])

    def test_plan_refund_removes_the_granted_days(self):
        first = self.buy_plan("PLAN-1")
        second = self.buy_plan("PLAN-2")
        self.as_user(self.admin)
        self.client.post(f"/api/admin/transactions/{second}/refund/", {"reason": "Doublon"})
        sub = Subscription.objects.get()
        self.assertEqual(sub.status, SubscriptionStatus.ACTIVE)
        self.assertAlmostEqual((sub.ends_at - timezone.now()).total_seconds(), 30 * 86400, delta=120)
        self.client.post(f"/api/admin/transactions/{first}/refund/", {"reason": "Fraude"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.CANCELED)
        self.assertEqual(self.locked_status(), 403)

    def test_expiry_command_and_reminders(self):
        self.buy_plan()
        sub = Subscription.objects.get()
        Subscription.objects.filter(pk=sub.pk).update(ends_at=timezone.now() + timedelta(days=2))
        call_command("expire_subscriptions", verbosity=0)
        call_command("expire_subscriptions", verbosity=0)
        self.assertEqual(Notification.objects.filter(user=self.student, title="Votre abonnement expire bientôt").count(), 1)
        self.assertEqual(self.locked_status(), 200)
        Subscription.objects.filter(pk=sub.pk).update(ends_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.locked_status(), 403)  # plus d'accès dès l'échéance, sans attendre la commande
        call_command("expire_subscriptions", verbosity=0)
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubscriptionStatus.EXPIRED)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Abonnement expiré").exists())

    def test_expired_subscription_can_be_renewed_by_payment(self):
        self.buy_plan("PLAN-1")
        Subscription.objects.update(ends_at=timezone.now() - timedelta(days=1), status=SubscriptionStatus.EXPIRED)
        self.buy_plan("PLAN-2")
        self.assertEqual(Subscription.objects.count(), 2)
        self.assertEqual(self.locked_status(), 200)

    def test_suspended_subscription_blocks_repurchase(self):
        self.buy_plan()
        Subscription.objects.update(status=SubscriptionStatus.SUSPENDED)
        self.as_user(self.student)
        res = self.pay_plan("PLAN-9")
        self.assertEqual((res.status_code, res.data["code"]), (409, "subscription_suspended"))

    def test_admin_grants_suspends_resumes_extends_and_cancels(self):
        self.as_user(self.student)
        self.assertEqual(self.client.get("/api/admin/subscriptions/").status_code, 403)
        self.as_user(self.admin)
        res = self.client.post("/api/admin/subscriptions/", {"user": self.student.pk, "plan": self.plan.pk, "days": 10, "reason": "Bourse"})
        self.assertEqual(res.status_code, 201, res.data)
        sid = res.data["id"]
        self.assertEqual(self.locked_status(), 200)

        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/suspend/").data["status"], "SUSPENDED")
        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/suspend/").status_code, 400)
        self.assertEqual(self.locked_status(), 403)

        Subscription.objects.filter(pk=sid).update(suspended_at=timezone.now() - timedelta(days=2))
        before = Subscription.objects.get(pk=sid).ends_at
        self.as_user(self.admin)
        res = self.client.post(f"/api/admin/subscriptions/{sid}/resume/")
        self.assertEqual(res.data["status"], "ACTIVE")
        self.assertAlmostEqual((Subscription.objects.get(pk=sid).ends_at - before).total_seconds(), 2 * 86400, delta=120)
        self.assertEqual(self.locked_status(), 200)

        self.as_user(self.admin)
        before = Subscription.objects.get(pk=sid).ends_at
        self.client.post(f"/api/admin/subscriptions/{sid}/extend/", {"days": 5})
        self.assertAlmostEqual((Subscription.objects.get(pk=sid).ends_at - before).total_seconds(), 5 * 86400, delta=5)
        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/extend/", {"days": 0}).status_code, 400)

        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/cancel/").data["status"], "CANCELED")
        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/extend/", {"days": 3}).status_code, 400)
        self.assertEqual(self.locked_status(), 403)
        self.assertTrue(AuditLog.objects.filter(action="subscription.canceled").exists())

    def test_extending_an_expired_subscription_reactivates_it(self):
        self.buy_plan()
        Subscription.objects.update(ends_at=timezone.now() - timedelta(days=1), status=SubscriptionStatus.EXPIRED)
        sid = Subscription.objects.get().pk
        self.as_user(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/subscriptions/{sid}/extend/", {"days": 30}).data["status"], "ACTIVE")
        self.assertEqual(self.locked_status(), 200)

    def test_list_and_filter_subscriptions(self):
        self.buy_plan()
        self.as_user(self.admin)
        res = self.client.get(f"/api/admin/subscriptions/?user={self.student.pk}&status=ACTIVE")
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["user"]["email"], "s@e.com")
        self.assertEqual(self.client.get("/api/admin/subscriptions/?status=EXPIRED").data["count"], 0)


# ================================================================ Configuration par l'admin
class AdminConfigTests(PaymentBase):
    def test_payment_method_management(self):
        self.as_user(self.teacher)
        self.assertEqual(self.client.get("/api/admin/payment-methods/").status_code, 403)
        self.as_user(self.admin)
        created = self.client.post("/api/admin/payment-methods/", {
            "name": "Orange Money", "kind": "MOBILE_MONEY", "beneficiary_name": "Rabe", "account_number": "032 22 222 22",
            "instructions": "Dépôt puis référence.", "internal_note": "secret interne",
        })
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["internal_note"], "secret interne")
        with_image = self.client.post("/api/admin/payment-methods/", {"name": "QR", "image": SimpleUploadedFile("qr.png", png())}, format="multipart")
        self.assertEqual(with_image.status_code, 201, with_image.data)
        self.assertIn("payment_methods/", with_image.data["image"])
        self.assertEqual(self.client.post("/api/admin/payment-methods/", {"name": "X", "provider": "inconnu"}).status_code, 400)

        mid = created.data["id"]
        self.client.patch(f"/api/admin/payment-methods/{mid}/", {"is_active": False})
        self.as_user(self.student)
        self.assertNotIn("Orange Money", [m["name"] for m in self.client.get("/api/payments/methods/").data])
        self.as_user(self.admin)
        self.client.patch(f"/api/admin/payment-methods/{mid}/", {"is_active": True})
        self.assertIn("Orange Money", [m["name"] for m in self.client.get("/api/admin/payment-methods/").data])

        self.assertEqual(self.client.delete(f"/api/admin/payment-methods/{mid}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/payment-methods/{mid}/?confirm=true").status_code, 204)
        self.raw_tx(reference="R")
        self.assertEqual(self.client.delete(f"/api/admin/payment-methods/{self.method.pk}/?confirm=true").status_code, 400)
        self.assertTrue(AuditLog.objects.filter(action="payment_method.created").exists())

    def test_plan_management(self):
        self.as_user(self.admin)
        ok = self.client.post("/api/admin/plans/", {
            "name": "Annuel", "price": "150000", "duration_days": 365, "schools": [self.school.pk], "description": "Tout le catalogue Premium",
        })
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(ok.data["schools"], [self.school.pk])
        self.assertEqual(self.client.post("/api/admin/plans/", {"name": "Neg", "price": "-5", "duration_days": 30}).status_code, 400)
        self.assertEqual(self.client.post("/api/admin/plans/", {"name": "Zéro", "price": "5", "duration_days": 0}).status_code, 400)
        pid = ok.data["id"]
        self.assertEqual(self.client.patch(f"/api/admin/plans/{pid}/", {"price": "120000"}).data["price"], "120000.00")
        self.assertEqual(self.client.delete(f"/api/admin/plans/{pid}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/admin/plans/{pid}/?confirm=true").status_code, 204)
        self.raw_tx(course=None, plan=self.plan, amount=Decimal("20000"), reference="R")
        self.assertEqual(self.client.delete(f"/api/admin/plans/{self.plan.pk}/?confirm=true").status_code, 400)

    def test_database_prevents_two_pending_payments_for_the_same_purchase(self):
        from django.db import IntegrityError, transaction

        self.raw_tx(reference="R1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_tx(reference="R2")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.raw_tx(course=self.premium, plan=self.plan, status=TransactionStatus.CONFIRMED)  # course XOR plan


# ================================================================ Prestataires (webhooks)
class FakeProvider(providers.BaseProvider):
    code = "fake"
    supports_webhooks = True

    def parse_webhook(self, request):
        if request.headers.get("X-Signature") != "valide":
            raise PermissionError
        return providers.WebhookResult(
            transaction_id=int(request.data["tx"]), paid=request.data.get("paid", True),
            amount=Decimal(str(request.data.get("amount", "0"))), reference="WH-42",
        )


class WebhookTests(PaymentBase):
    def test_unknown_or_manual_provider_has_no_webhook(self):
        self.assertEqual(self.client.post("/api/payments/webhooks/inconnu/", {}).status_code, 404)
        self.assertEqual(self.client.post("/api/payments/webhooks/manual/", {}).status_code, 404)

    def test_verified_webhook_confirms_and_activates_access(self):
        fake = PaymentMethod.objects.create(name="Carte", kind="CARD", provider="fake")
        tx = self.raw_tx(method=fake, method_name="Carte")
        with mock.patch.dict(providers.REGISTRY, {"fake": FakeProvider()}):
            url = "/api/payments/webhooks/fake/"
            self.assertEqual(self.client.post(url, {"tx": tx.pk, "amount": "50000"}).status_code, 403)   # signature absente
            self.assertEqual(self.client.post(url, {"tx": 9999, "amount": "50000"}, HTTP_X_SIGNATURE="valide").status_code, 404)
            self.assertEqual(self.client.post(url, {"tx": tx.pk, "amount": "100"}, HTTP_X_SIGNATURE="valide").status_code, 400)  # montant insuffisant
            self.assertEqual(self.locked_status(), 403)
            self.client.credentials()
            self.assertEqual(self.client.post(url, {"tx": tx.pk, "amount": "50000"}, HTTP_X_SIGNATURE="valide").status_code, 200)
        tx.refresh_from_db()
        self.assertEqual((tx.status, tx.reference, tx.reviewed_by), (TransactionStatus.CONFIRMED, "WH-42", None))
        self.assertEqual(self.locked_status(), 200)
        self.assertEqual(list(tx.events.values_list("note", flat=True))[-1], "webhook:fake")

    def test_failed_payment_webhook_does_not_grant_access(self):
        fake = PaymentMethod.objects.create(name="Carte", kind="CARD", provider="fake")
        tx = self.raw_tx(method=fake, method_name="Carte")
        with mock.patch.dict(providers.REGISTRY, {"fake": FakeProvider()}):
            res = self.client.post("/api/payments/webhooks/fake/", {"tx": tx.pk, "paid": False}, HTTP_X_SIGNATURE="valide")
        self.assertEqual(res.status_code, 200)
        tx.refresh_from_db()
        self.assertEqual(tx.status, TransactionStatus.PENDING)
        self.assertEqual(tx.events.last().action, "WEBHOOK_FAILED")
        self.assertEqual(self.locked_status(), 403)
