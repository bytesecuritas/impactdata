"""Normalisation des numéros en E.164 (R3)."""
import pytest

from audit.models import GlobalSettings
from collecte.phones import InvalidPhoneNumber, normalize_phone

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize('raw', [
    '620123456',
    '620 12 34 56',
    '620-12-34-56',
    '(620) 12.34.56',
    '+224 620 12 34 56',
    '+224-620-123-456',
    '00224620123456',
    ' 620 123 456 ',
])
def test_guinean_formats_normalize_to_same_number(raw):
    assert normalize_phone(raw) == '+224620123456'


def test_foreign_number_with_prefix_keeps_its_country():
    assert normalize_phone('+33 6 12 34 56 78') == '+33612345678'


@pytest.mark.parametrize('raw', [None, '', '   ', 'abc', '12345', '+224 12', '6201234567890123'])
def test_invalid_numbers_are_rejected(raw):
    with pytest.raises(InvalidPhoneNumber):
        normalize_phone(raw)


def test_default_country_comes_from_global_settings():
    settings_obj = GlobalSettings.load()
    settings_obj.default_country = 'SN'
    settings_obj.save()
    assert normalize_phone('77 123 45 67') == '+221771234567'


def test_explicit_country_overrides_default():
    assert normalize_phone('77 123 45 67', country='SN') == '+221771234567'
