# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Impact Data: a Django 5.2 app (Python 3.12, French UI/comments) for managing adherents (members), organizations, interactions, badges (QR codes / PDF via reportlab, imgkit, html2image), and per-agent objectives. Single Django app `core` inside project `impactData`. `README.md` has full install/deploy steps (and many other `*.md` files in the root are historical fix notes, not authoritative docs).

## Commands

```bash
docker compose up -d                             # PostgreSQL 17 + Redis 7 (required, also for tests)
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt           # requirements.txt = runtime only
cp .env.example .env                             # DEBUG=True needed locally (default is False)
python manage.py migrate
python manage.py initialize_reference_values     # required seed data (ReferenceValue)
python manage.py initialize_permissions          # required seed data (RolePermission per role)
python manage.py runserver
celery -A impactData worker -l info              # background jobs; `beat` for scheduled ones
python manage.py test_email | test_badge_generation   # custom management commands (not unit tests)
```

Config is read via python-decouple `AutoConfig` (env vars, then `.env`; see `.env.example`). Database is `DATABASE_URL` (PostgreSQL everywhere, decision D2). With `DEBUG=False` the app refuses to start on the default `SECRET_KEY`.

### Tests and lint
```bash
python -m pytest                                  # all tests
python -m pytest impactData/tests/test_socle.py::test_report_progress_publishes_percent   # one test
ruff check .
```
Tests live in `<app>/tests/` (pytest-django, factory_boy; shared factories in `impactData/tests/factories.py`). Tests marked `celery_worker` start a real in-process worker against Redis. The `test_*.py` files in the repo root are old ad-hoc scripts that run against the real dev database — run them as `python test_permissions_system.py`; pytest does not collect them. Ruff applies full rules to new code but only blocking errors to `core/` and root scripts (see `pyproject.toml`). CI (`.github/workflows/ci.yml`) runs lint + `makemigrations --check` + pytest on PRs to `main` and `v2`.

### v2 work
v2 is tracked in GitHub issues (milestone `v2.0`; architecture decisions in issue #8, one issue per lot #9–#21). Branches: `main` = prod v1, `v2` = integration, `lot/L<n>-<topic>` per lot with PRs into `v2`. New v2 code goes into the apps `accounts`, `audit`, `collecte`, `bulkops`, `portal`, `outreach` — not into `core`. Long-running Celery tasks report progress with `report_progress(task, current, total)` from `impactData/celery.py`.
Every sensitive write must call `audit.services.record()` inside the same transaction (append-only `AuditLog`, hash-chained, DB trigger blocks UPDATE/DELETE; see `audit/README.md`). App-wide v2 settings live in the `audit.GlobalSettings` singleton (`GlobalSettings.load()`; writes only via `update_global_settings`, superadmin). v2 collection data model (Member / CollectionCampaign / Form / FormVersion / Record, UUID pks) is in `collecte/models.py`, documented in `collecte/README.md`; integrity rules are enforced in PostgreSQL (constraints + triggers in `collecte/migrations/0002_*`), so tests must assert DB-level rejection. Always normalize phone numbers with `collecte.phones.normalize_phone()` before lookup or write. Role checks in v2 code go through `accounts/roles.py` (provisional until L2: superadmin = `is_superuser`).

## Architecture

- **Custom user**: `AUTH_USER_MODEL = 'core.User'` with a `role` field (`admin`, `superviseur`, `agent`; superusers bypass everything). Superviseurs manage agents; data visibility is scoped by role (see `can_access_data` in `core/views.py`).
- **Dynamic permissions**: authorization is DB-driven, not Django's built-in perms. `RolePermission(role, permission, is_active)` rows define codes like `adherent_create`, `user_view`, `badge_revoke` (full list in `RolePermission.PERMISSION_CHOICES`). Enforce via `has_permission(user, code)`, the `@require_permission(code)` decorator, or `PermissionRequiredMixin.permission_required` on CBVs — all defined at the top of `core/views.py`. Adding a new permission requires adding the choice and re-running `initialize_permissions`.
- **Reference values**: dropdown options (statuses, profession types, languages, etc.) are `ReferenceValue` rows managed in the Settings UI rather than hardcoded choices; forms in `core/forms.py` and `core/widgets.py` (searchable select) load them from the DB. `GeneralParameter` holds app-wide settings; `SystemLog`/`UserActionLog` audit actions.
- **Objectives**: `UserObjective` progress is recomputed by `post_save`/`post_delete` signals on Organization, Adherent and Interaction in `core/models.py` (~line 1330). Bulk-creating via `bulk_create` or `.update()` bypasses these.
- **Badges**: `Badge` model + `BadgeTemplate`-style customization (see `BADGE_MANAGEMENT.md`, `BADGE_FIELDS_INTEGRATION.md`); generation logic in `core/services.py` and badge views.
- **Public registration** (in-progress on branch `feature/adherent-public-registration`): unauthenticated `inscription/<token>/` (`public_adherent_register`, sécurisé par jeton UUID `Organization.registration_token` contre l'énumération IDOR) creates an `AdherentRegistrationRequest` (status pending/approved/rejected); supervisors/admins review them in `core/templates/core/adherents/registration_request_*.html`. The `core.context_processors.pending_registration_count` context processor feeds the nav badge in `base.html`. The optional profile photo on this unauthenticated form is guarded by `core/uploads.py`: size/format/pixel checks plus Pillow re-encoding to JPEG, per-IP rate limit (5 POSTs/hour, Django cache, `REMOTE_ADDR` only), and storage in `PRIVATE_MEDIA_ROOT` (outside `/media/`), served only through the permission-protected `adherent_registration_photo` view. The photo is copied to `Adherent.profile_picture` on approval and deleted on rejection. Keep any new public upload behind the same helpers.
- **Layout**: almost all logic is in the large `core/views.py` (~4000 lines, function- and class-based views mixed) and `core/models.py`; routes in `core/urls.py` (`app_name = 'core'`), templates under `core/templates/core/<feature>/`.
