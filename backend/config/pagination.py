"""Pagination des listes de l'API, en français (T178).

Entrée : `?page=1&par_page=50` (200 au plus) ; sortie : `{"elements": [...], "total": n}`.
Une liste déclare un schéma de filtres qui hérite de `Pagination`, une réponse qui
hérite de `Page` (avec `elements: list[...]`), et rend `paginer(requete, filtres)`.
"""

from django.db.models import QuerySet
from ninja import Field, Schema

PAR_PAGE = 50
PAR_PAGE_MAX = 200


class Pagination(Schema):
    page: int = Field(1, ge=1)
    par_page: int = Field(PAR_PAGE, ge=1, le=PAR_PAGE_MAX)


class Page(Schema):
    total: int


def paginer(requete: QuerySet, pagination: Pagination) -> dict:
    debut = (pagination.page - 1) * pagination.par_page
    return {
        "elements": list(requete[debut : debut + pagination.par_page]),
        "total": requete.count(),
    }
