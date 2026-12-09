from django.core.management.base import BaseCommand

from learning.models import Badge
from learning.services import BADGES


class Command(BaseCommand):
    help = "Crée le catalogue de badges (idempotent : ne modifie jamais un badge existant)."

    def handle(self, *args, **options):
        created = 0
        for code, name, description, icon, xp in BADGES:
            _, was_created = Badge.objects.get_or_create(
                code=code, defaults={"name": name, "description": description, "icon": icon, "xp_reward": xp}
            )
            created += was_created
        self.stdout.write(self.style.SUCCESS(f"Badges créés : {created}"))
