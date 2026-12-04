"""Exceptions métier de l'application."""


class VeloError(Exception):
    """Erreur gérée par l'outil (affichée sans trace d'exception)."""


class UserError(VeloError):
    """Argument, identifiant ou action invalide de la part de l'utilisateur."""


class ConfigError(VeloError):
    """Configuration absente ou invalide."""


class NetworkError(VeloError):
    """Réseau ou serveur GBFS indisponible."""


class DataError(VeloError):
    """Données absentes, corrompues ou non conformes."""
