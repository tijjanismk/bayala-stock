"""Le plancher du stock, pour les tests qui ont besoin d'une ligne refusée (ADR 0027, T1040).

Depuis l'ADR 0027, un stock qui ne suffit pas ne refuse plus rien. Le seul refus de ligne
que le stock donne encore est celui des bornes de sa colonne (`metier.disponibilite`). Les
tests qui éprouvent autre chose que le stock (le rang d'une ligne refusée, la réunion des
refus de plusieurs sites, « rien n'est écrit », la même clé rejouée après un refus) s'en
servent pour obtenir un refus sous le verrou des soldes.
"""

import uuid
from decimal import ROUND_DOWN, Decimal

from django.utils import timezone

from metier.quantites import PLAFOND
from stock.corrections import corriger_stock

# La plus grande quantité saisissable (deux décimales au plus, ADR 0017) : 999999999.99,
# à moins d'un centième du plancher (−`PLAFOND`).
CREUX = PLAFOND.quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def creuser(chef, site, article):
    """Retire `CREUX` du stock écrit de l'article sur le site, par une correction du
    superutilisateur `chef`. Le stock reste à moins d'un centième de son plancher : tout
    retrait plus grand que le stock d'avant y est refusé, et tout autre passe. Après lui,
    le stock écrit vaut le stock d'avant moins `CREUX`."""
    corriger_stock(
        chef,
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, -CREUX)],
        motif="Essai : stock amené près de son plancher",
    )
