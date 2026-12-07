"""Normalisation des numéros de téléphone (R3).

À appliquer avant toute recherche ou écriture : le numéro normalisé est la clé d'unicité
de l'adhérent (R1).
"""
import re

import phonenumbers
from django.core.exceptions import ValidationError

# Forme E.164 stockée en base (contrainte CHECK sur Member.phone_normalized).
E164_REGEX = r'^\+[1-9][0-9]{6,14}$'

_SEPARATORS = re.compile(r'[\s\-(). /]')


class InvalidPhoneNumber(ValidationError):
    pass


def default_country():
    from audit.models import GlobalSettings

    return GlobalSettings.load().default_country


def normalize_phone(raw, country=None):
    """Convertit un numéro saisi en E.164 (ex. '620 12 34 56' → '+224620123456').

    Retire espaces, tirets, parenthèses et points ; un numéro sans indicatif est interprété
    avec le pays par défaut des paramètres globaux. Lève InvalidPhoneNumber si le numéro
    est vide, illisible ou invalide pour son pays.
    """
    if raw is None or not str(raw).strip():
        raise InvalidPhoneNumber('Numéro de téléphone manquant.', code='phone_empty')
    cleaned = _SEPARATORS.sub('', str(raw))
    try:
        parsed = phonenumbers.parse(cleaned, country or default_country())
    except phonenumbers.NumberParseException as exc:
        raise InvalidPhoneNumber(f'Numéro de téléphone illisible : {raw}', code='phone_unparsable') from exc
    if not phonenumbers.is_valid_number(parsed):
        raise InvalidPhoneNumber(f'Numéro de téléphone invalide : {raw}', code='phone_invalid')
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
