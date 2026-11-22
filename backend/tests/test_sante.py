"""La chaîne fonctionne : Django, django-ninja et PostgreSQL répondent."""

import pytest
from django.db import OperationalError


@pytest.mark.django_db
def test_la_sonde_interroge_la_base_et_repond_ok(client):
    reponse = client.get("/api/sante")

    assert reponse.status_code == 200
    assert reponse.json() == {"etat": "ok"}


def test_la_sonde_repond_503_quand_la_base_ne_repond_pas(client, monkeypatch):
    class BaseEnPanne:
        def cursor(self):
            raise OperationalError("base arrêtée")

    monkeypatch.setattr("config.api.connection", BaseEnPanne())

    reponse = client.get("/api/sante")

    assert reponse.status_code == 503
    assert reponse.json() == {"etat": "base injoignable"}
