from django import forms

from horometros.services import ValidadorDatos

from .models import OrdenTrabajo, OrdenTrabajoInsumo, PlanMantencion, ServicioPlan
from .services import mensajeDeOTAbierta, otAbiertaDeEquipo


class OrdenTrabajoForm(forms.ModelForm):
    class Meta:
        model = OrdenTrabajo
        fields = ['equipo', 'servicio_plan', 'tipo', 'fecha_programada', 'observaciones']
        widgets = {
            'fecha_programada': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Una OT en curso ya mandó su equipo al taller: cambiarle el equipo dejaría
        # esa máquina en mantenimiento para siempre y, al cerrar, "devolvería" una
        # que nunca entró. El equipo solo se corrige mientras la OT está programada.
        if self.instance.pk and self.instance.estado != OrdenTrabajo.Estado.PROGRAMADA:
            self.fields['equipo'].disabled = True
            self.fields['equipo'].help_text = 'La OT ya está en curso: el equipo no se puede cambiar.'

    def clean(self):
        datos = super().clean()
        equipo = datos.get('equipo')
        servicio = datos.get('servicio_plan')
        # Integridad de negocio: el servicio debe pertenecer al plan del tipo de equipo.
        if equipo and servicio and servicio.plan.tipo_equipo_id != equipo.tipo_equipo_id:
            self.add_error(
                'servicio_plan',
                f'El servicio «{servicio}» pertenece al plan de otro tipo de equipo; '
                f'elige un servicio del plan de {equipo.tipo_equipo}.',
            )
        # Una máquina no puede tener dos mantenciones abiertas: primero se cierra
        # (o se termina) la que ya está programada o en curso.
        if equipo:
            abierta = otAbiertaDeEquipo(equipo, excluir=self.instance)
            if abierta is not None:
                self.add_error(None, mensajeDeOTAbierta(abierta))
        return datos


class OrdenTrabajoInsumoForm(forms.ModelForm):
    """Insumo real usado en una OT.

    La OT llega por el constructor porque la regla de unicidad (un insumo una
    sola vez por OT) cruza un campo que el formulario no tiene: sin validarla
    acá, repetir un insumo reventaba con un IntegrityError (error 500).
    """

    class Meta:
        model = OrdenTrabajoInsumo
        fields = ['insumo', 'cantidad_usada', 'notas']

    def __init__(self, *args, orden=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.orden = orden

    def clean_cantidad_usada(self):
        cantidad = self.cleaned_data['cantidad_usada']
        if cantidad is not None and cantidad <= 0:
            raise forms.ValidationError('La cantidad usada debe ser mayor que cero.')
        return cantidad

    def clean_insumo(self):
        insumo = self.cleaned_data['insumo']
        if (
            self.orden is not None
            and insumo is not None
            and self.orden.insumos.filter(insumo=insumo).exists()
        ):
            raise forms.ValidationError('Este insumo ya está registrado en esta OT.')
        return insumo


class CerrarOrdenForm(forms.Form):
    """Cierra una OT con el horómetro que reportó el técnico.

    El equipo llega por el constructor porque la regla no depende solo del dato:
    el horómetro no retrocede, y contra qué compararlo lo sabe el equipo, no el
    formulario.
    """

    horometro_cierre = forms.DecimalField(
        label='Horómetro de cierre',
        max_digits=10,
        decimal_places=1,
    )

    def __init__(self, *args, equipo=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.equipo = equipo

    def clean_horometro_cierre(self):
        valor = self.cleaned_data['horometro_cierre']
        if self.equipo is not None and not ValidadorDatos().validar(self.equipo, valor):
            raise forms.ValidationError(
                'El horómetro de cierre no puede ser menor al horómetro actual del equipo.'
            )
        return valor


class PlanMantencionForm(forms.ModelForm):
    class Meta:
        model = PlanMantencion
        fields = ['tipo_equipo', 'nombre']


class ServicioPlanForm(forms.ModelForm):
    class Meta:
        model = ServicioPlan
        fields = ['plan', 'nombre', 'intervalo_horas', 'descripcion']
