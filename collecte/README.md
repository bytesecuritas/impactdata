# collecte : modèle de données de la collecte v2 (lot L3)

| Modèle | Rôle | Garanties en base |
|---|---|---|
| `Member` | Adhérent unique, identité partagée par ses fiches | `phone_normalized` UNIQUE et au format E.164 (CHECK) (R1) |
| `CollectionCampaign` | Campagne `default`, `local` ou `client` | une seule `default` (index unique partiel), jamais archivée (CHECK), jamais supprimée ni retypée (trigger) (R4) ; `client` ⇔ type `client` ; `migration_policy` ≠ `forbidden` seulement pour un client |
| `Form` | Formulaire, 1:1 avec la campagne | OneToOne |
| `FormVersion` | Schéma JSON versionné | (form, number) UNIQUE ; immuable et indélébile une fois publiée (trigger) (R5) |
| `FormClientApproval` | Validation client d'une version (A8) | une par version |
| `Record` | Fiche : un formulaire rempli pour un adhérent | (member, form) UNIQUE (R2) ; version du même formulaire (trigger) ; provenance obligatoire hors saisie directe (CHECK) (R22) |
| `Client` | Client (contrat) | — |
| `bulkops.BulkOperation`, `bulkops.FieldMapping` | Opérations de masse (logique en L7) | pas de statut validé/exécuté sans validateur (R23) ; un mapping par couple |

Identifiants exposés : UUID (R9).

## Numéros de téléphone

`collecte.phones.normalize_phone(raw)` → E.164, avec le pays par défaut de `GlobalSettings`
(GN). À appeler avant **toute** recherche ou écriture d'un numéro (R3).

## Schéma d'un formulaire

`collecte.schema.validate_schema(schema)` : types, options, règles de validation, section répétable
(un niveau), `exploitable` (faux par défaut), `status` (`active`, `hidden`, `archived` : un champ
qui contient des données n'est jamais supprimé). Format détaillé en tête de `collecte/schema.py`.

## À savoir

- `Member.visibility` vaut `restricted` par défaut : c'est le service d'enregistrement (L6) qui
  la calcule à partir des fiches (A1). Ne pas créer de `Member` en dehors de ce service.
- Toutes les clés étrangères vers les fiches et adhérents sont en `PROTECT` : l'effacement RGPD
  (L10) supprime explicitement dans l'ordre (copies, fiches, adhérent).
