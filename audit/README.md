# audit : journal d'audit et paramètres globaux (lot L1)

## Écrire dans le journal

Toujours passer par `audit.services.record()`, **dans la transaction** de l'écriture auditée :

```python
from audit.services import record

with transaction.atomic():
    member.save()
    record('member.identity_update', actor=request.user, target=member,
           before={'last_name': 'Ancien'}, after={'last_name': 'Nouveau'}, request=request)
```

- `action` : code stable `domaine.verbe` (ex. `global_settings.update`, `bulk_operation.execute`).
- `before` / `after` : limiter aux champs modifiés. Ne jamais y mettre de secret (mot de passe, jeton).
- `actor=None` pour une action du système (tâche planifiée).

## Garanties

- **Ajout seul** : `save()` sur une entrée existante, `delete()`, `QuerySet.update()` et
  `QuerySet.delete()` lèvent `AppendOnlyError` ; en base, un trigger refuse `UPDATE` et `DELETE`.
- **Chaîne de hash** : chaque entrée contient le hash de la précédente. Les écritures sont sérialisées
  par un verrou consultatif PostgreSQL. Vérification : `python manage.py audit_verify`
  (code de sortie non nul si la chaîne est rompue ; à planifier en production).

## Production

Le trigger ne bloque pas `TRUNCATE`, et le propriétaire de la table peut désactiver un trigger.
En production, l'application doit se connecter avec un rôle PostgreSQL **qui n'est pas propriétaire**
des tables, et :

```sql
REVOKE UPDATE, DELETE, TRUNCATE ON audit_auditlog FROM <role_applicatif>;
```

## Paramètres globaux

`GlobalSettings.load()` pour lire ; `audit.services.update_global_settings(user, changes, request)` pour
écrire (superadmin seul, audité champ par champ). Écran : `/audit/parametres-globaux/`.
