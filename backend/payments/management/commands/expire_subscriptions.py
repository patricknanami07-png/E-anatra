from django.core.management.base import BaseCommand

from payments.services import expire_subscriptions


class Command(BaseCommand):
    help = "Marque les abonnements échus et envoie les rappels d'expiration (à planifier chaque jour via cron)."

    def handle(self, *args, **options):
        expired, reminded = expire_subscriptions()
        self.stdout.write(f"Abonnements expirés : {expired} ; rappels envoyés : {reminded}")
