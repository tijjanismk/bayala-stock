"""Rendu JSON de l'API : dates et heures à la microseconde (A-4, T204).

L'encodeur de Django coupe les heures à la milliseconde, alors que la base les garde à
la microseconde. Une date relue par l'API puis renvoyée (la date d'une livraison pour
une reprise, celle d'un envoi pour sa réception) tombait jusqu'à 1 ms avant l'originale
et le geste était refusé : « ne peut pas précéder » (B7). Décision du porteur du
2026-11-26 : « Dates en microsecondes ». Le reste du rendu de ninja ne change pas ;
l'heure UTC garde son « Z ».
"""

from datetime import datetime
from typing import Any

from ninja.renderers import JSONRenderer
from ninja.responses import NinjaJSONEncoder


class EncodeurMicrosecondes(NinjaJSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, datetime):
            texte = o.isoformat()
            return texte.removesuffix("+00:00") + "Z" if texte.endswith("+00:00") else texte
        return super().default(o)


class RenduJSON(JSONRenderer):
    encoder_class = EncodeurMicrosecondes
