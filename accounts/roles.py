"""Rôles internes.

Version provisoire en attendant le lot L2 (#11), qui introduira les six rôles v2.
D'ici là, correspondance N5 (#8) : superuser → superadmin, role='admin' → admin.
Tout le code v2 doit passer par ces fonctions plutôt que de tester les champs directement.
"""


def _is_active_staff(user):
    return bool(user is not None and user.is_authenticated and user.is_active)


def is_superadmin(user):
    return _is_active_staff(user) and user.is_superuser


def is_admin(user):
    """Admin au sens strict (le superadmin n'est pas « admin »)."""
    return _is_active_staff(user) and not user.is_superuser and getattr(user, 'role', None) == 'admin'


def is_admin_or_superadmin(user):
    return is_superadmin(user) or is_admin(user)
