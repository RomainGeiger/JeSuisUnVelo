class VeloError(Exception):
    """erreur outil"""


class UserError(VeloError):
    """mauvais utilisation (identifiant inconnu, option invalide, favori déjà présent...)"""


class ConfigError(VeloError):
    """Configuration absente ou invalide"""


class NetworkError(VeloError):
    """réseau ou serveur indisponible"""


class DataError(VeloError):
    """données absentes, corrompues ou invalides"""
