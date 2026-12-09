from django.core.management.base import BaseCommand

from community.models import Group, WhoCanPost
from courses.models import School
from courses.services import unique_slug


class Command(BaseCommand):
    help = "Crée les groupes de base : Général, Annonces et un groupe par école (idempotent)."

    def handle(self, *args, **options):
        created = 0
        base = [
            ("Général", "Discussions ouvertes à tous les membres de l'académie.", WhoCanPost.MEMBERS, 0),
            ("Annonces", "Annonces officielles de l'équipe pédagogique.", WhoCanPost.STAFF, 1),
        ]
        for name, description, posting, order in base:
            if not Group.objects.filter(name=name, school__isnull=True).exists():
                Group.objects.create(name=name, slug=unique_slug(Group, name), description=description, who_can_post=posting, order=order)
                created += 1
        for order, school in enumerate(School.objects.filter(is_active=True), start=10):
            if not Group.objects.filter(school=school).exists():
                Group.objects.create(
                    name=school.name, slug=unique_slug(Group, school.name), school=school, order=order,
                    description=f"Échanges et entraide autour de « {school.name} ».",
                )
                created += 1
        self.stdout.write(self.style.SUCCESS(f"Groupes créés : {created}"))
