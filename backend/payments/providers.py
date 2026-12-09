"""Architecture d'intégration des prestataires de paiement.

Aujourd'hui tout passe par le prestataire « manual » : l'étudiant paie hors plateforme (MVola, Orange Money,
virement…), envoie référence + preuve, et un administrateur valide.

Pour brancher une API (carte bancaire, portefeuille international…) :
  1. créer une classe héritant de BaseProvider (code unique, supports_webhooks = True) ;
  2. implémenter parse_webhook() : vérifier la signature du prestataire, retourner un WebhookResult ;
  3. l'enregistrer dans REGISTRY ;
  4. mettre ce code dans le champ « provider » du moyen de paiement (admin).
Le webhook POST /api/payments/webhooks/<code>/ appelle ensuite services.confirm_transaction : l'accès Premium
n'est activé qu'après cette confirmation, exactement comme pour une validation manuelle.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class WebhookResult:
    transaction_id: int
    paid: bool
    amount: Decimal | None = None
    reference: str = ""


class BaseProvider:
    code = ""
    supports_webhooks = False

    def parse_webhook(self, request):
        """Doit vérifier l'authenticité de la requête (signature) et lever PermissionError sinon."""
        raise NotImplementedError


class ManualProvider(BaseProvider):
    code = "manual"


REGISTRY = {ManualProvider.code: ManualProvider()}


def get_provider(code):
    return REGISTRY.get(code)
