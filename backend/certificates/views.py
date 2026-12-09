from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole
from audit.services import log_action
from courses.models import Course, CourseStatus, Enrollment
from courses.services import is_admin
from courses.studio import require_confirm

from . import services
from .models import Certificate, CertificateCriteria, CertificateStatus, CertificateTemplate
from .serializers import AdminCertificateSerializer, CriteriaSerializer, MyCertificateSerializer, TemplateSerializer

NOTICE = "Certificat interne délivré par l'académie, sans accréditation officielle externe."


# ============================================================ Public : vérification d'authenticité
class VerifyCertificateView(APIView):
    """Page publique de vérification : n'expose que le strict nécessaire (jamais e-mail, note ni motif de révocation)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "verify"

    def get(self, request, identifier):
        cert = Certificate.objects.filter(identifier=identifier.strip().upper()).first()
        if cert is None:
            return Response({"valid": False, "detail": "Aucun certificat ne correspond à cet identifiant."}, status=404)
        data = {
            "valid": cert.status == CertificateStatus.VALID, "status": cert.status, "identifier": cert.identifier,
            "student_name": cert.student_name, "course_title": cert.course_title, "academy_name": cert.academy_name,
            "issued_at": cert.issued_at, "notice": NOTICE,
        }
        if cert.status == CertificateStatus.REVOKED:
            data["revoked_at"] = cert.revoked_at
        return Response(data)


# ============================================================ Étudiant
class MyCertificatesView(ListAPIView):
    serializer_class = MyCertificateSerializer
    pagination_class = None

    def get_queryset(self):
        return Certificate.objects.filter(user=self.request.user).select_related("course")


class CertificatePdfView(APIView):
    """Téléchargement du PDF : le titulaire, ou un administrateur."""

    def get(self, request, identifier):
        cert = get_object_or_404(Certificate, identifier=identifier.strip().upper())
        if cert.user_id != request.user.pk and not is_admin(request.user):
            return Response({"detail": "Accès refusé."}, status=403)
        if cert.status == CertificateStatus.REVOKED and not is_admin(request.user):
            return Response({"detail": "Ce certificat a été révoqué.", "code": "revoked"}, status=403)
        response = HttpResponse(services.certificate_pdf(cert), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="certificat-{cert.identifier}.pdf"'
        response["Cache-Control"] = "private, no-store"
        return response


def published_course(slug):
    return get_object_or_404(Course.objects.filter(status=CourseStatus.PUBLISHED), slug=slug)


class EligibilityView(APIView):
    def get(self, request, slug):
        course = published_course(slug)
        result = services.check_eligibility(request.user, course)
        cert = Certificate.objects.filter(user=request.user, course=course).first()
        result["certificate"] = cert.identifier if cert else None
        result.pop("criteria_id", None)
        return Response(result)


class ClaimView(APIView):
    """Réclamer son certificat (utile si les critères ont été configurés après la fin de la formation)."""

    def post(self, request, slug):
        course = published_course(slug)
        existing = Certificate.objects.filter(user=request.user, course=course).first()
        if existing:
            return Response(MyCertificateSerializer(existing).data)
        cert = services.try_issue(request.user, course)
        if cert is None:
            result = services.check_eligibility(request.user, course)
            detail = "Les conditions ne sont pas encore remplies." if result["available"] else "Cette formation ne délivre pas de certificat."
            return Response({"detail": detail, "criteria": result["criteria"]}, status=400)
        return Response(MyCertificateSerializer(cert).data, status=201)


# ============================================================ Administration
class AdminTemplateViewSet(viewsets.ModelViewSet):
    serializer_class = TemplateSerializer
    permission_classes = [IsAdminRole]
    queryset = CertificateTemplate.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def _save(self, serializer):
        template = serializer.save()
        if template.is_default:  # un seul modèle par défaut
            CertificateTemplate.objects.exclude(pk=template.pk).update(is_default=False)
        return template

    def perform_create(self, serializer):
        log_action("certificate_template.created", self.request, target=self._save(serializer))

    def perform_update(self, serializer):
        log_action("certificate_template.updated", self.request, target=self._save(serializer))

    def destroy(self, request, *args, **kwargs):
        template = self.get_object()
        require_confirm(request)
        log_action("certificate_template.deleted", request, target=template)
        template.delete()
        return Response(status=204)


class AdminCriteriaViewSet(viewsets.ModelViewSet):
    serializer_class = CriteriaSerializer
    permission_classes = [IsAdminRole]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = CertificateCriteria.objects.prefetch_related("required_modules")
        course = self.request.query_params.get("course", "")
        return qs.filter(course_id=int(course)) if course.isdigit() else qs

    def perform_create(self, serializer):
        log_action("certificate_criteria.created", self.request, target=serializer.save())

    def perform_update(self, serializer):
        log_action("certificate_criteria.updated", self.request, target=serializer.save())

    def destroy(self, request, *args, **kwargs):
        criteria = self.get_object()
        require_confirm(request)
        log_action("certificate_criteria.deleted", request, target=criteria)
        criteria.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"], url_path="issue-eligible")
    def issue_eligible(self, request, pk=None):
        """Délivre les certificats manquants aux inscrits qui remplissent déjà les critères."""
        criteria = self.get_object()
        issued = 0
        for enrollment in Enrollment.objects.filter(course=criteria.course).select_related("user"):
            if services.try_issue(enrollment.user, criteria.course):
                issued += 1
        return Response({"issued": issued})


class AdminCertificateViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminCertificateSerializer
    permission_classes = [IsAdminRole]

    def get_queryset(self):
        qs = Certificate.objects.select_related("user", "course", "revoked_by")
        p = self.request.query_params
        if p.get("status") in CertificateStatus.values:
            qs = qs.filter(status=p["status"])
        if p.get("course", "").isdigit():
            qs = qs.filter(course_id=int(p["course"]))
        q = p.get("q", "").strip()
        if q:
            from django.db.models import Q

            qs = qs.filter(Q(identifier__icontains=q) | Q(student_name__icontains=q) | Q(user__email__icontains=q) | Q(course_title__icontains=q))
        return qs

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise ValidationError({"reason": "Indiquez le motif (fraude avérée)."})
        cert = services.revoke(self.get_object(), request.user, reason, request)
        return Response(AdminCertificateSerializer(cert).data)

    @action(detail=True, methods=["post"])
    def reinstate(self, request, pk=None):
        cert = services.reinstate(self.get_object(), request.user, request)
        return Response(AdminCertificateSerializer(cert).data)
