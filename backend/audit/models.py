"""Journal d'audit : qui, quand, avant, après (ADR 0005 ; schéma, table 19).

La base remplit le journal : la fonction `audit_journaliser()` de la migration
`0001_initial` est posée en déclencheur sur chaque table suivie, et un autre
déclencheur refuse UPDATE et DELETE sur le journal. Python ne l'écrit jamais.
L'auteur vient du réglage de session `bayala.auteur_id`, posé par
`audit.middleware.AuteurMiddleware`.
"""

import json
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models.functions import Length, Now
from django.db.models.lookups import GreaterThan


class DecodeurDecimal(json.JSONDecoder):
    """Relit les nombres des instantanés en `Decimal`, jamais en flottant (H15)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("parse_float", Decimal)
        super().__init__(*args, **kwargs)


class Action(models.TextChoices):
    CREATION = "creation", "création"
    MODIFICATION = "modification", "modification"
    SUPPRESSION = "suppression", "suppression"


class JournalAudit(models.Model):
    """Un changement d'une ligne suivie, avec ses instantanés sans mot de passe."""

    Action = Action

    quand = models.DateTimeField("quand", db_default=Now(), editable=False)
    # Nul : changement hors application (console, migration). PROTECT : le
    # journal ne change jamais, un SET NULL y serait refusé (T62).
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="auteur",
        on_delete=models.PROTECT,
        null=True,
        related_name="+",
    )
    table_suivie = models.CharField("table suivie", max_length=100)
    objet_id = models.BigIntegerField("identifiant de l'objet")
    action = models.CharField("action", max_length=12, choices=Action.choices)
    avant = models.JSONField("avant", null=True, decoder=DecodeurDecimal)
    apres = models.JSONField("après", null=True, decoder=DecodeurDecimal)

    class Meta:
        verbose_name = "ligne du journal d'audit"
        verbose_name_plural = "journal d'audit"
        ordering = ["-quand", "-id"]
        default_permissions = ()  # T63 : le journal se lit, il ne s'écrit pas à la main
        permissions = [("voir_journal_audit", "Lire le journal d'audit")]
        indexes = [
            models.Index(
                fields=["table_suivie", "objet_id", "quand"], name="audit_table_objet_quand"
            ),
            models.Index(fields=["auteur", "quand"], name="audit_auteur_quand"),
            models.Index(fields=["quand"], name="audit_quand"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(action__in=Action.values), name="audit_action_valide"
            ),
            models.CheckConstraint(
                condition=GreaterThan(Length("table_suivie"), 0),
                name="audit_table_suivie_non_vide",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.table_suivie} {self.objet_id} : {self.action}"
