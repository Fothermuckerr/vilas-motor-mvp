from django import forms

from flota.models import Equipo
from flota.services import ESTADOS_ARRENDABLES

from .models import Arriendo


class ArriendoForm(forms.ModelForm):
    """Alta de arriendo.

    El desplegable solo ofrece equipos arrendables, y un equipo lo es únicamente
    cuando su contrato anterior se cerró y además se marcó su regreso. El estado
    resume los dos pasos, así que no hace falta consultar arriendos para decidir
    qué se puede arrendar.
    """

    class Meta:
        model = Arriendo
        fields = ['equipo', 'cliente', 'fecha_inicio']
        widgets = {
            'fecha_inicio': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields['equipo']
        campo.queryset = Equipo.objects.filter(estado__in=ESTADOS_ARRENDABLES)
        campo.error_messages = {
            **campo.error_messages,
            'invalid_choice': 'El equipo no está disponible para arrendar.',
        }


class CerrarArriendoForm(forms.Form):
    """Cierre del contrato. El arriendo llega por el constructor porque la fecha
    de término se valida contra su fecha de inicio."""

    fecha_termino = forms.DateField(
        label='Fecha de término',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    def __init__(self, *args, arriendo=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.arriendo = arriendo

    def clean_fecha_termino(self):
        fecha = self.cleaned_data['fecha_termino']
        if self.arriendo is not None and fecha < self.arriendo.fecha_inicio:
            raise forms.ValidationError(
                'La fecha de término no puede ser anterior a la fecha de inicio '
                f'({self.arriendo.fecha_inicio:%d-%m-%Y}).'
            )
        return fecha
