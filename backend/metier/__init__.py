"""Règles métier pures de Bayala Stock.

Ni Django, ni base, ni horloge : les services lisent la base et l'heure,
puis appellent ces règles, qui jugent et lèvent `RefusMetier` (T40, T41).
"""
