from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.roles import is_admin_or_superadmin, is_superadmin

from .forms import AuditLogFilterForm, GlobalSettingsForm
from .models import AuditLog, GlobalSettings
from .services import update_global_settings


@login_required
@require_http_methods(['GET'])
def audit_log_list(request):
    """Lecture du journal : superadmin et admin uniquement."""
    if not is_admin_or_superadmin(request.user):
        raise PermissionDenied
    form = AuditLogFilterForm(request.GET or None)
    entries = AuditLog.objects.all()
    if form.is_valid():
        data = form.cleaned_data
        if data['action']:
            entries = entries.filter(action__icontains=data['action'])
        if data['actor']:
            entries = entries.filter(actor_label__icontains=data['actor'])
        if data['target_type']:
            entries = entries.filter(target_type=data['target_type'])
        if data['target_id']:
            entries = entries.filter(target_id=data['target_id'])
        if data['date_from']:
            entries = entries.filter(created_at__date__gte=data['date_from'])
        if data['date_to']:
            entries = entries.filter(created_at__date__lte=data['date_to'])
    page = Paginator(entries, 50).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    return render(request, 'audit/audit_log_list.html', {
        'form': form,
        'page': page,
        'query': query.urlencode(),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def global_params(request):
    """Paramètres globaux : lecture et écriture réservées au superadmin."""
    if not is_superadmin(request.user):
        raise PermissionDenied
    settings_obj = GlobalSettings.load()
    form = GlobalSettingsForm(request.POST or None, instance=settings_obj)
    if request.method == 'POST' and form.is_valid():
        # Le formulaire a déjà modifié l'instance en mémoire : on repart de la base
        # pour que le service calcule l'état « avant » correctement.
        changes = {name: form.cleaned_data[name] for name in form.fields}
        try:
            update_global_settings(request.user, changes, request=request)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, 'Paramètres globaux enregistrés.')
            return redirect('audit:global_params')
    return render(request, 'audit/global_params.html', {'form': form})
