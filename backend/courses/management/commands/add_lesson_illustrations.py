"""Ajoute une illustration en tête de chaque leçon connue (idempotent).

Une leçon qui contient déjà une image /illustrations/ n'est pas modifiée.
Lancé au démarrage si SEED_DEMO_COURSES=1 (voir entrypoint.sh).
"""
from django.core.management.base import BaseCommand

from courses.illustration_map import ILLUSTRATIONS
from courses.models import Lesson


class Command(BaseCommand):
    help = "Ajoute l'illustration correspondante au début de chaque leçon connue."

    def handle(self, *args, **options):
        updated = 0
        for lesson in Lesson.objects.filter(title__in=list(ILLUSTRATIONS)):
            if "/illustrations/" in (lesson.content or ""):
                continue
            url = ILLUSTRATIONS[lesson.title]
            lesson.content = f"![Illustration : {lesson.title}]({url})\n\n{lesson.content or ''}".rstrip() + "\n"
            lesson.save(update_fields=["content"])
            updated += 1
        self.stdout.write(self.style.SUCCESS(f"Leçons illustrées : {updated}"))
