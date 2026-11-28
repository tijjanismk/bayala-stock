"""Réglages communs à toute la suite de tests."""

import pytest
from django.test.utils import override_settings


@pytest.fixture(autouse=True, scope="session")
def hachage_rapide():
    """MD5 au lieu d'Argon2 pendant les tests (T121) : 0,19 s par utilisateur créé sinon.

    La production garde Argon2 : `test_la_production_hache_les_mots_de_passe_en_argon2`.
    """
    with override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]):
        yield


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """Tout test à plusieurs connexions (`transaction=True`) est `lent` (T122) : la base est
    vidée après lui. `verifier` et la CI le jouent ; `-m "not lent"` l'écarte en développement.
    """
    for item in items:
        marque = item.get_closest_marker("django_db")
        if marque and (marque.kwargs.get("transaction") or marque.args[:1] == (True,)):
            item.add_marker(pytest.mark.lent)


@pytest.fixture(autouse=True)
def unites_de_la_migration(request):
    """Remet « pièce » et « carton », semées par la migration `referentiels/0002` (M-16) :
    un test à plusieurs connexions vide toutes les tables en partant, unités comprises."""
    besoin = {"db", "transactional_db"} & set(request.fixturenames)
    if not besoin and not request.node.get_closest_marker("django_db"):
        return
    request.getfixturevalue("_django_db_helper")  # suit la marque et le fixture demandé
    from referentiels.models import Unite

    for nom in ("pièce", "carton"):
        Unite.objects.get_or_create(nom=nom)
