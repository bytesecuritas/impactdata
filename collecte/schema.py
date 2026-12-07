"""Schéma JSON d'une version de formulaire (form builder, lot L5).

Un schéma est une liste ordonnée de champs :

    {"key": "competences", "label": "Compétences", "type": "repeatable", "required": true,
     "min_items": 1, "fields": [{"key": "intitule", "label": "Intitulé", "type": "text"}, ...]}

Clés communes : key (identifiant stable, snake_case), label, type, required (False),
help (consigne), options (listes et choix), validation (règles simples), exploitable (False),
status ('active', 'hidden' ou 'archived' : un champ qui contient des données n'est jamais
supprimé, R5). Une section répétable a ses propres `fields` (pas de répétable imbriqué).
"""
import re

from django.core.exceptions import ValidationError

FIELD_TYPES = {
    'text': 'Texte court',
    'textarea': 'Texte long',
    'number': 'Nombre',
    'phone': 'Téléphone',
    'email': 'E-mail',
    'date': 'Date',
    'select': 'Liste déroulante',
    'radio': 'Choix unique',
    'multiselect': 'Choix multiples',
    'checkboxes': 'Cases à cocher',
    'file': 'Fichier',
    'repeatable': 'Section répétable',
}
CHOICE_TYPES = {'select', 'radio', 'multiselect', 'checkboxes'}
FIELD_STATUSES = {'active', 'hidden', 'archived'}
VALIDATION_RULES = {
    'text': {'min_length', 'max_length', 'pattern'},
    'textarea': {'min_length', 'max_length'},
    'number': {'min', 'max', 'integer'},
    'date': {'min', 'max'},
    'multiselect': {'min_choices', 'max_choices'},
    'checkboxes': {'min_choices', 'max_choices'},
    'file': {'max_size_mb', 'extensions'},
}
ALLOWED_KEYS = {
    'key', 'label', 'type', 'required', 'help', 'options', 'validation', 'exploitable', 'status',
    'fields', 'min_items', 'max_items',
}
KEY_REGEX = re.compile(r'^[a-z][a-z0-9_]{0,62}$')


def _validate_field(field, path, errors, seen_keys, nested):
    if not isinstance(field, dict):
        errors.append(f'{path} : un champ doit être un objet.')
        return
    unknown = set(field) - ALLOWED_KEYS
    if unknown:
        errors.append(f'{path} : propriétés inconnues {sorted(unknown)}.')
    key = field.get('key')
    if not isinstance(key, str) or not KEY_REGEX.match(key):
        errors.append(f'{path} : « key » doit être en snake_case (lettres minuscules, chiffres, _).')
    elif key in seen_keys:
        errors.append(f'{path} : la clé « {key} » est en double.')
    else:
        seen_keys.add(key)
    path = f'{path} ({key})' if isinstance(key, str) else path
    if not isinstance(field.get('label'), str) or not field['label'].strip():
        errors.append(f'{path} : « label » est obligatoire.')
    field_type = field.get('type')
    if field_type not in FIELD_TYPES:
        errors.append(f'{path} : type inconnu « {field_type} ».')
        return
    for flag in ('required', 'exploitable'):
        if flag in field and not isinstance(field[flag], bool):
            errors.append(f'{path} : « {flag} » doit être vrai ou faux.')
    if field.get('status', 'active') not in FIELD_STATUSES:
        errors.append(f'{path} : statut inconnu « {field.get("status")} ».')
    if field_type in CHOICE_TYPES:
        options = field.get('options')
        if not isinstance(options, list) or not options or not all(isinstance(o, str) and o for o in options):
            errors.append(f'{path} : un champ à choix exige une liste d’options non vide.')
        elif len(set(options)) != len(options):
            errors.append(f'{path} : options en double.')
    elif 'options' in field:
        errors.append(f'{path} : « options » réservé aux champs à choix.')
    validation = field.get('validation', {})
    if not isinstance(validation, dict):
        errors.append(f'{path} : « validation » doit être un objet.')
    else:
        bad_rules = set(validation) - VALIDATION_RULES.get(field_type, set())
        if bad_rules:
            errors.append(f'{path} : règles de validation non prises en charge {sorted(bad_rules)}.')
        if 'pattern' in validation:
            try:
                re.compile(validation['pattern'])
            except (re.error, TypeError):
                errors.append(f'{path} : expression régulière invalide.')
    if field_type == 'repeatable':
        if nested:
            errors.append(f'{path} : une section répétable ne peut pas en contenir une autre.')
        children = field.get('fields')
        if not isinstance(children, list) or not children:
            errors.append(f'{path} : une section répétable exige des sous-champs.')
        else:
            child_keys = set()
            for index, child in enumerate(children):
                _validate_field(child, f'{path}.fields[{index}]', errors, child_keys, nested=True)
        for bound in ('min_items', 'max_items'):
            if bound in field and (not isinstance(field[bound], int) or field[bound] < 0):
                errors.append(f'{path} : « {bound} » doit être un entier positif.')
    elif 'fields' in field or 'min_items' in field or 'max_items' in field:
        errors.append(f'{path} : « fields », « min_items », « max_items » réservés aux sections répétables.')


def validate_schema(schema):
    """Lève ValidationError avec la liste de tous les problèmes trouvés."""
    if not isinstance(schema, list):
        raise ValidationError('Le schéma doit être une liste de champs.')
    errors = []
    seen = set()
    for index, field in enumerate(schema):
        _validate_field(field, f'champ[{index}]', errors, seen, nested=False)
    if errors:
        raise ValidationError(errors)


def field_keys(schema):
    return [field['key'] for field in schema]
