## Lot / issue

Closes #

## Ce que fait cette PR

<!-- 2-3 phrases : quoi et pourquoi. -->

## Comment tester

<!-- Commandes ou parcours à suivre. -->

## Checklist

- [ ] La PR vise la branche `v2` (sauf correctif urgent sur `main`)
- [ ] Tests ajoutés ou mis à jour, y compris les **refus d'accès** (rôle, campagne, portail)
- [ ] Migrations Django **réversibles** (`migrate <app> <précédente>` testé)
- [ ] Toute écriture sensible passe par le journal d'audit
- [ ] Aucune requête non filtrée par périmètre (rôle / campagne / client)
- [ ] Pas de secret, de donnée réelle ni d'identifiant interne exposé
- [ ] Documentation mise à jour si le comportement change
