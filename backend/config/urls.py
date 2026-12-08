"""Routes : /api pour l'application React, /admin pour dépanner (comme Caddy)."""

from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponseRedirect
from django.urls import path

from config.api import api


@login_not_required
def connexion_administration(request):
    """Le formulaire Django ouvre la même page d'accueil que la connexion de Bayala."""
    reponse = admin.site.login(request)
    if isinstance(reponse, HttpResponseRedirect):
        reponse["Location"] = "/"
    return reponse


urlpatterns = [
    path("admin/login/", connexion_administration),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]
