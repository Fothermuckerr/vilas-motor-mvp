import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required, user_passes_test
from django.contrib.auth.views import LoginView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from arriendos.models import Arriendo
from cuentas.busqueda import buscar_todo
from cuentas.forms import ClienteForm, UsuarioForm, VerificacionForm
from cuentas.models import Cliente, Usuario
from cuentas.permisos import requiere_rol_gestion
from cuentas.services import (
    codigoEsValido,
    confirmarCuenta,
    enviarCodigoVerificacion,
    tieneCodigoVigente,
)
from flota.models import Equipo
from flota.services import ESTADOS_SIN_DEVOLVER
from horometros.models import SolicitudHorometro
from mantencion.models import OrdenTrabajo
from mantencion.services import pronosticoMantencion, textoDeUmbrales

logger = logging.getLogger(__name__)



def _pronostico_mantencion(equipos):
    """Calcula el estado del próximo servicio para cada equipo de la flota.

    Sale de pronosticoMantencion, así que cada equipo se evalúa en su unidad
    (horas o km) y con el margen de aviso que le corresponde. Antes había una
    copia de la regla con un único umbral de 100 para todos.
    """
    pronosticos = pronosticoMantencion(equipos)
    filas = []
    for equipo in equipos:
        pronostico = pronosticos[equipo.id]
        filas.append({
            'equipo': equipo,
            'proximo': pronostico['servicio'],
            'horas_restantes': pronostico['horas_restantes'],
            'estado_alerta': pronostico['alerta'],
            'unidad': pronostico['unidad'],
        })
    vencidos = sum(1 for fila in filas if fila['estado_alerta'] == 'VENCIDO')
    por_vencer = sum(1 for fila in filas if fila['estado_alerta'] == 'POR_VENCER')
    return filas, vencidos, por_vencer



def home(request):
    """El panel es uno solo: la entrada de inicio lleva al dashboard."""
    return redirect('cuentas:dashboard')


def catalogos(request):
    """Índice de catálogos: acceso a cada listado maestro."""
    return render(request, 'cuentas/catalogos.html')


def manual(request):
    """Manual de uso: la guía que se consulta sin salir del panel."""
    return render(request, 'cuentas/manual.html')


def lista_clientes(request):
    """Cartera de clientes."""
    clientes = Cliente.objects.order_by('razon_social')
    return render(request, 'cuentas/clientes.html', {'clientes': clientes})


@requiere_rol_gestion
def crear_cliente(request):
    """Crea un cliente en la cartera."""
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('cuentas:clientes')
    else:
        form = ClienteForm()
    return render(request, 'cuentas/crear_cliente.html', {'form': form})



@user_passes_test(lambda usuario: usuario.is_staff)
@requiere_rol_gestion
def lista_usuarios(request):
    """Directorio de acceso. Solo el personal autorizado puede administrarlo."""
    usuarios = Usuario.objects.select_related('rol', 'cliente').order_by('nombre', 'email')
    return render(request, 'cuentas/usuarios.html', {'usuarios': usuarios})


@user_passes_test(lambda usuario: usuario.is_staff)
@requiere_rol_gestion
def crear_usuario(request):
    """Crea una cuenta que inicia sesión con su dirección de correo.

    Reemplaza el registro abierto: solo el personal autorizado da acceso al
    sistema. La cuenta nace sin verificar y confirma su correo en el primer ingreso.
    """
    if request.method == 'POST':
        form = UsuarioForm(request.POST)
        if form.is_valid():
            usuario = form.save(commit=False)
            # El alta desde la interfaz nunca entrega privilegios de superusuario.
            usuario.is_staff = True
            usuario.is_superuser = False
            usuario.save()
            messages.success(request, f'Usuario {usuario.email} creado correctamente.')
            return redirect('cuentas:usuarios')
    else:
        form = UsuarioForm()
    return render(request, 'cuentas/crear_usuario.html', {'form': form})


def _enviar_codigo(usuario):
    """Manda un código nuevo; devuelve False si el correo no se pudo enviar.

    Una caída del proveedor de correo no debe terminar en un error 500: la
    pantalla avisa y la persona puede pedir otro código.
    """
    try:
        enviarCodigoVerificacion(usuario)
    except Exception:
        logger.exception('No se pudo enviar el código de verificación a %s', usuario.email)
        return False
    return True


def verificar(request):
    """Confirma la cuenta con el código que llegó al correo.

    Si la cuenta no tiene un código vigente (primer ingreso, o el anterior ya
    venció) se le manda uno al abrir la pantalla: antes nadie enviaba el primero
    y la página decía "Enviamos un código" sin haberlo enviado.
    """
    if request.user.email_verificado:
        return redirect('cuentas:dashboard')

    error_envio = request.GET.get('enviado') == '0'
    if request.method == 'POST':
        form = VerificacionForm(request.POST)
        if form.is_valid():
            if codigoEsValido(request.user, form.cleaned_data['codigo']):
                confirmarCuenta(request.user)
                return redirect('cuentas:dashboard')
            form.add_error('codigo', 'El código no es correcto o ya venció.')
    else:
        form = VerificacionForm()
        if not tieneCodigoVigente(request.user):
            error_envio = not _enviar_codigo(request.user)

    return render(request, 'cuentas/verificar.html', {
        'form': form,
        'reenviado': request.GET.get('enviado') == '1',
        'error_envio': error_envio,
    })


def reenviar_codigo(request):
    """Manda un código nuevo a la cuenta que todavía no se confirma."""
    enviado = True
    if request.method == 'POST' and not request.user.email_verificado:
        enviado = _enviar_codigo(request.user)
    return redirect(f"{reverse('cuentas:verificar')}?enviado={1 if enviado else 0}")


def dashboard(request):
    """Panel operativo: lo que hay que hacer y cómo está la flota.

    El corazón no son los contadores sino las colas de trabajo que salen de las
    bandejas: pedir los horómetros que faltan, atender la mantención que venció o
    está por vencer, ejecutar las órdenes abiertas y recuperar los equipos que no
    volvieron. Abajo, el pronóstico por equipo da el detalle de cuál máquina
    necesita qué.
    """
    equipos = list(Equipo.objects.select_related('tipo_equipo').order_by('codigo'))
    conteo_estados = {estado: 0 for estado, _ in Equipo.Estado.choices}
    for equipo in equipos:
        conteo_estados[equipo.estado] += 1
    filas, vencidos, por_vencer = _pronostico_mantencion(equipos)

    # Equipos que cerraron su arriendo pero siguen sin volver a bodega: su último
    # contrato terminó y la máquina sigue en faena. Un equipo interno o en taller no
    # cuenta: no está pendiente el regreso de un arriendo.
    equipos_sin_devolver = 0
    en_faena = Equipo.objects.filter(estado__in=ESTADOS_SIN_DEVOLVER).prefetch_related('arriendos')
    for equipo in en_faena:
        ultimo = max(equipo.arriendos.all(), key=lambda a: (a.fecha_inicio, a.id), default=None)
        if ultimo is not None and ultimo.fecha_termino is not None:
            equipos_sin_devolver += 1

    total_equipos = len(equipos)

    def datos_grafico(elementos, total):
        """Prepara valores y porcentajes para gráficos de barras accesibles."""
        return [
            {
                **elemento,
                'porcentaje': round((elemento['cantidad'] / total) * 100, 1) if total else 0,
            }
            for elemento in elementos
        ]

    estados_flotas = datos_grafico([
        {'nombre': 'Disponible', 'cantidad': conteo_estados[Equipo.Estado.DISPONIBLE], 'tono': 'verde'},
        {'nombre': 'En faena', 'cantidad': conteo_estados[Equipo.Estado.EN_FAENA], 'tono': 'azul'},
        {'nombre': 'En mantenimiento', 'cantidad': conteo_estados[Equipo.Estado.EN_MANTENIMIENTO], 'tono': 'naranja'},
        {'nombre': 'Interno', 'cantidad': conteo_estados[Equipo.Estado.INTERNO], 'tono': 'gris'},
    ], total_equipos)
    salud_mantencion = datos_grafico([
        {'nombre': 'Vencida', 'cantidad': vencidos, 'tono': 'rojo'},
        {'nombre': 'Próxima', 'cantidad': por_vencer, 'tono': 'naranja'},
        {'nombre': 'Al día', 'cantidad': sum(1 for fila in filas if fila['estado_alerta'] == 'AL_DIA'), 'tono': 'verde'},
        {'nombre': 'Sin plan', 'cantidad': sum(1 for fila in filas if fila['estado_alerta'] == 'SIN_PLAN'), 'tono': 'gris'},
    ], total_equipos)
    colores_donut = {'verde': '#19a463', 'azul': '#378fe5', 'naranja': '#f5a52b', 'gris': '#a6b2bd'}
    # Los cortes se calculan con la cantidad acumulada y no sumando porcentajes
    # ya redondeados: tres tercios redondeados suman 99,9 % y el donut quedaba
    # con un hueco sin color al final.
    acumulado = 0
    segmentos_donut = []
    for item in estados_flotas:
        if not item['cantidad']:
            continue
        inicio = round(acumulado * 100 / total_equipos, 2)
        acumulado += item['cantidad']
        fin = round(acumulado * 100 / total_equipos, 2)
        segmentos_donut.append(f"{colores_donut[item['tono']]} {inicio}% {fin}%")

    total_ot = OrdenTrabajo.objects.count()
    ordenes_por_estado = datos_grafico([
        {'nombre': 'Abiertas', 'cantidad': OrdenTrabajo.objects.filter(estado=OrdenTrabajo.Estado.PROGRAMADA).count(), 'tono': 'azul'},
        {'nombre': 'En proceso', 'cantidad': OrdenTrabajo.objects.filter(estado=OrdenTrabajo.Estado.EN_CURSO).count(), 'tono': 'naranja'},
        {'nombre': 'Cerradas', 'cantidad': OrdenTrabajo.objects.filter(estado=OrdenTrabajo.Estado.CERRADA).count(), 'tono': 'gris'},
    ], total_ot)

    return render(request, 'cuentas/dashboard.html', {
        'total_equipos': total_equipos,
        'equipos_disponibles': conteo_estados[Equipo.Estado.DISPONIBLE],
        'porcentaje_disponibles': round(
            (conteo_estados[Equipo.Estado.DISPONIBLE] / total_equipos) * 100, 1
        ) if total_equipos else 0,
        'total_clientes': Cliente.objects.count(),
        'total_arriendos': Arriendo.objects.count(),
        'total_ot': total_ot,
        'solicitudes_pendientes': SolicitudHorometro.objects.filter(
            estado=SolicitudHorometro.Estado.PENDIENTE
        ).count(),
        'servicios_vencidos': vencidos,
        'servicios_por_vencer': por_vencer,
        'ots_abiertas': OrdenTrabajo.objects.exclude(
            estado=OrdenTrabajo.Estado.CERRADA
        ).count(),
        'equipos_sin_devolver': equipos_sin_devolver,
        'umbral_alerta': textoDeUmbrales(),
        'estados_flotas': estados_flotas,
        'salud_mantencion': salud_mantencion,
        'flota_donut': ', '.join(segmentos_donut) or '#e9eeeb 0 100%',
        'ordenes_por_estado': ordenes_por_estado,
        'is_dashboard': True,
    })


def _render_bandeja_mantencion(request, estados_alerta, titulo, descripcion, mensaje_vacio):
    """Renderiza una bandeja de mantención para los estados indicados."""
    equipos = list(Equipo.objects.select_related('tipo_equipo').order_by('codigo'))
    filas, vencidos, por_vencer = _pronostico_mantencion(equipos)
    filas_bandeja = [
        fila for fila in filas
        if fila['estado_alerta'] in estados_alerta
    ]
    return render(request, 'cuentas/mantenimientos_pendientes.html', {
        'titulo': titulo,
        'descripcion': descripcion,
        'mensaje_vacio': mensaje_vacio,
        'filas': filas_bandeja,
        'servicios_vencidos': vencidos,
        'servicios_por_vencer': por_vencer,
        'umbral_alerta': textoDeUmbrales(),
    })


def mantenimientos_pendientes(request):
    """Bandeja de equipos con servicio vencido o próximo a vencer."""
    return _render_bandeja_mantencion(
        request,
        {'VENCIDO', 'POR_VENCER'},
        'Mantenciones por atender',
        f'Equipos con servicio vencido o a menos de {textoDeUmbrales()} de vencer, según se midan por horómetro o kilometraje.',
        'No hay mantenciones por atender. La flota está al día.',
    )


def mantenimientos_vencidos(request):
    """Bandeja prioritaria de servicios que ya superaron su intervalo."""
    return _render_bandeja_mantencion(
        request,
        {'VENCIDO'},
        'Mantenciones vencidas',
        'Servicios cuyo intervalo ya fue cumplido y deben priorizarse.',
        'No hay mantenciones vencidas.',
    )


def mantenimientos_por_vencer(request):
    """Bandeja preventiva de servicios dentro del umbral de alerta."""
    return _render_bandeja_mantencion(
        request,
        {'POR_VENCER'},
        'Mantenciones por vencer',
        f'Servicios a menos de {textoDeUmbrales()} de vencer, según se midan por horómetro o kilometraje.',
        'No hay mantenciones próximas dentro del umbral.',
    )


def buscar(request):
    """Buscador global de equipos, órdenes y clientes.

    Con ``formato=json`` responde el desplegable del panel; sin él arma una
    página de resultados, que es lo que ve alguien sin JavaScript.
    """
    texto = request.GET.get('q', '')
    resultados = buscar_todo(texto)
    if request.GET.get('formato') == 'json':
        return JsonResponse(resultados)
    return render(request, 'cuentas/busqueda.html', {'texto': texto, 'resultados': resultados})


CODIGO_SEGUNDO_FACTOR = '123456'
LARGO_CODIGO_SEGUNDO_FACTOR = len(CODIGO_SEGUNDO_FACTOR)


class LoginConSegundoFactor(LoginView):
    """Login normal, pero deja la sesión a la espera del código de verificación.

    La marca se pone acá y no en una señal de login para que solo afecte a quien
    entró por el formulario: una sesión creada de otra forma no queda pendiente.
    """

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        if settings.SEGUNDO_FACTOR_DEMO:
            self.request.session['segundo_factor_pendiente'] = True
            self.request.session.pop('segundo_factor_confirmado', None)
        return respuesta


def verificacion_dos_pasos(request):
    """Segundo paso del login: código demostrativo, sin envío real.

    El código se muestra en la propia pantalla porque no hay proveedor de SMS ni
    de correo detrás: sirve para enseñar el flujo completo en la defensa.
    """
    if not request.user.is_authenticated:
        return redirect('cuentas:login')
    if request.session.get('segundo_factor_confirmado'):
        return redirect('cuentas:dashboard')

    error = None
    siguiente = request.POST.get('siguiente') or request.GET.get('next', '')

    if request.method == 'POST':
        digitos = [
            (request.POST.get(f'digito_{posicion}') or '').strip()
            for posicion in range(1, LARGO_CODIGO_SEGUNDO_FACTOR + 1)
        ]
        if ''.join(digitos) == CODIGO_SEGUNDO_FACTOR:
            request.session['segundo_factor_confirmado'] = True
            request.session.pop('segundo_factor_pendiente', None)
            if siguiente and url_has_allowed_host_and_scheme(
                siguiente, allowed_hosts={request.get_host()}
            ):
                return redirect(siguiente)
            return redirect('cuentas:dashboard')
        error = f'El código no coincide. En modo demostración usa {CODIGO_SEGUNDO_FACTOR}.'

    return render(request, 'cuentas/verificacion_dos_pasos.html', {
        'error': error,
        'codigo_demo': CODIGO_SEGUNDO_FACTOR if settings.SEGUNDO_FACTOR_DEMO else '',
        'posiciones': range(1, LARGO_CODIGO_SEGUNDO_FACTOR + 1),
        'siguiente': siguiente,
    })
