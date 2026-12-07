from django import forms

from .models import GlobalSettings
from .services import GLOBAL_SETTINGS_FIELDS


class GlobalSettingsForm(forms.ModelForm):
    class Meta:
        model = GlobalSettings
        fields = GLOBAL_SETTINGS_FIELDS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = 'form-check-input' if isinstance(field.widget, forms.CheckboxInput) else 'form-control'
            field.widget.attrs.setdefault('class', css)


class AuditLogFilterForm(forms.Form):
    action = forms.CharField(required=False, label='Action')
    actor = forms.CharField(required=False, label='Acteur')
    target_type = forms.CharField(required=False, label='Type de cible')
    target_id = forms.CharField(required=False, label='Id de la cible')
    date_from = forms.DateField(required=False, label='Du', widget=forms.DateInput(attrs={'type': 'date'}))
    date_to = forms.DateField(required=False, label='Au', widget=forms.DateInput(attrs={'type': 'date'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control form-control-sm')
