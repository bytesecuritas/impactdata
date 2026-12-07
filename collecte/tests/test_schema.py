"""Validation du schéma JSON des versions de formulaire."""
import copy

import pytest
from django.core.exceptions import ValidationError

from collecte.schema import FIELD_TYPES, validate_schema

from .factories import SAMPLE_SCHEMA


def _all_types_schema():
    schema = []
    for field_type in FIELD_TYPES:
        field = {'key': f'champ_{field_type}', 'label': FIELD_TYPES[field_type], 'type': field_type}
        if field_type in {'select', 'radio', 'multiselect', 'checkboxes'}:
            field['options'] = ['A', 'B']
        if field_type == 'repeatable':
            field['fields'] = [{'key': 'sous_champ', 'label': 'Sous-champ', 'type': 'text'}]
        schema.append(field)
    return schema


def test_sample_and_all_types_are_valid():
    validate_schema(SAMPLE_SCHEMA)
    validate_schema(_all_types_schema())


def _errors(schema):
    with pytest.raises(ValidationError) as exc:
        validate_schema(schema)
    return ' | '.join(exc.value.messages)


@pytest.mark.parametrize('field,expected', [
    ({'key': 'Nom', 'label': 'Nom', 'type': 'text'}, 'snake_case'),
    ({'key': 'nom', 'label': '', 'type': 'text'}, 'label'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'signature'}, 'type inconnu'),
    ({'key': 'zone', 'label': 'Zone', 'type': 'select'}, 'options'),
    ({'key': 'zone', 'label': 'Zone', 'type': 'select', 'options': ['A', 'A']}, 'double'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'options': ['A']}, 'réservé aux champs à choix'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'required': 'oui'}, 'vrai ou faux'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'status': 'deleted'}, 'statut inconnu'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'couleur': 'rouge'}, 'propriétés inconnues'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'validation': {'min': 1}}, 'non prises en charge'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'validation': {'pattern': '('}}, 'expression régulière'),
    ({'key': 'liste', 'label': 'Liste', 'type': 'repeatable'}, 'sous-champs'),
    ({'key': 'nom', 'label': 'Nom', 'type': 'text', 'fields': []}, 'réservés aux sections répétables'),
])
def test_invalid_fields_are_reported(field, expected):
    assert expected in _errors([field])


def test_duplicate_keys_are_reported():
    field = {'key': 'nom', 'label': 'Nom', 'type': 'text'}
    assert 'double' in _errors([field, dict(field)])


def test_nested_repeatable_is_rejected():
    schema = copy.deepcopy(SAMPLE_SCHEMA)
    schema[2]['fields'].append({
        'key': 'imbrique', 'label': 'Imbriqué', 'type': 'repeatable',
        'fields': [{'key': 'x', 'label': 'X', 'type': 'text'}],
    })
    assert 'ne peut pas en contenir une autre' in _errors(schema)


def test_schema_must_be_a_list():
    assert 'liste' in _errors({'key': 'nom'})


def test_all_errors_are_collected():
    schema = [{'key': 'A', 'label': '', 'type': 'text'}, {'key': 'b', 'label': 'B', 'type': 'nope'}]
    with pytest.raises(ValidationError) as exc:
        validate_schema(schema)
    assert len(exc.value.messages) == 3
