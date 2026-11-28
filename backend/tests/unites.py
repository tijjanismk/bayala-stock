"""Unités des essais (ADR 0017) : un article désigne son unité par son nom, qui doit exister."""

from referentiels.models import Unite


def unite(nom: str) -> str:
    """Crée l'unité `nom` au besoin et rend son nom, pour `Article(unite_id=...)`."""
    Unite.objects.get_or_create(nom=nom)
    return nom
