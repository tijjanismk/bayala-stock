"""T204 : dates du JSON de l'API à la microseconde, « Z » gardé pour l'UTC (sans base)."""

import json
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from config.rendu import EncodeurMicrosecondes


def rendu(valeur) -> str:
    return json.loads(json.dumps({"v": valeur}, cls=EncodeurMicrosecondes))["v"]


@pytest.mark.parametrize(
    ("moment", "attendu"),
    [
        (datetime(2026, 11, 26, 18, 8, 17, tzinfo=UTC), "2026-11-26T18:08:17Z"),
        (datetime(2026, 11, 26, 18, 8, 17, 22350, tzinfo=UTC), "2026-11-26T18:08:17.022350Z"),
        (
            datetime(2026, 11, 26, 18, 8, 17, 1, tzinfo=timezone(timedelta(hours=1))),
            "2026-11-26T18:08:17.000001+01:00",
        ),
    ],
)
def test_une_date_garde_ses_microsecondes_et_son_fuseau(moment, attendu):
    assert rendu(moment) == attendu
    assert datetime.fromisoformat(rendu(moment)) == moment


def test_le_reste_du_rendu_ne_change_pas():
    assert rendu(date(2026, 11, 26)) == "2026-11-26"
    assert rendu(Decimal("1.500")) == "1.500"
