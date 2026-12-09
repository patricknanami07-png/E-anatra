from django.core.management.base import BaseCommand

from learning.services import close_expired


class Command(BaseCommand):
    help = "Soumet automatiquement les tentatives chronométrées dont le temps est écoulé (à planifier via cron)."

    def handle(self, *args, **options):
        self.stdout.write(f"Tentatives clôturées : {close_expired()}")
