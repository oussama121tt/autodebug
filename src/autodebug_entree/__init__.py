"""Couche d'entrée hors du périmètre gelé (prompts/ et src/autodebug/).

Aucun nœud de l'agent n'est modifié : cette couche prépare un dossier local et appelle
le pipeline existant. Elle peut donc évoluer sans toucher au tag ``gel-agent``.
"""
