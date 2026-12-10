"""Ajoute la vidéo explicative en tête de chaque leçon connue (idempotent).

Elle remplace l'illustration fixe placée en tête par add_lesson_illustrations (l'illustration sert d'affiche).
Une leçon qui contient déjà un bloc vidéo n'est pas modifiée.
"""
import re

from django.core.management.base import BaseCommand

from courses.models import Lesson
from courses.video_map import VIDEOS

LEADING_IMAGE = re.compile(r"^!\[[^\]]*\]\(/illustrations/[a-z0-9._-]+\.svg\)\s*", re.IGNORECASE)


class Command(BaseCommand):
    help = "Ajoute la vidéo explicative au début de chaque leçon connue."

    def handle(self, *args, **options):
        updated = 0
        for lesson in Lesson.objects.filter(title__in=list(VIDEOS)):
            content = lesson.content or ""
            if "[[video:" in content:
                continue
            video, poster = VIDEOS[lesson.title]
            block = f"[[video:{video.replace('/videos/', '/v/')}|{poster}]]"
            lesson.content = f"{block}\n\n{LEADING_IMAGE.sub('', content, count=1).lstrip()}".rstrip() + "\n"
            lesson.save(update_fields=["content"])
            updated += 1
        self.stdout.write(self.style.SUCCESS(f"Leçons avec vidéo : {updated}"))
