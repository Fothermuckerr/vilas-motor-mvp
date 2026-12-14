from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlencode, urlparse

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from arriendos.models import Arriendo
from cuentas.models import Cliente, Rol, Usuario
from flota.models import Equipo, TipoEquipo
from horometros.models import SolicitudHorometro
from mantencion.models import OrdenTrabajo, PlanMantencion, ServicioPlan


class DashboardTest(TestCase):
    """El panel operativo: cuenta el trabajo pendiente y distingue vencido de por vencer."""

    def setUp(self):
        self.rol, _ = Rol.objects.get_or_create(
            nombre='planificador',
            defaults={'descripcion': 'Planificador del sistema de gestión de mantenimiento'},
        )
        self.usuario = Usuario.objects.create_user(
            email='plan@vilas.cl', password='test1234', nombre='Planificador'
        )
        self.cliente = Cliente.objects.create(rut='11111111-1', razon_social='Cliente X')
        self.tipo = TipoEquipo.objects.create(
            nombre='Generador', unidad_medida=TipoEquipo.UnidadMedida.HORAS
        )
        self.equipo = Equipo.objects.create(
            tipo_equipo=self.tipo, codigo='EQ-001', horometro_actual=Decimal('150.0')
        )
        self.client.force_login(self.usuario)

    def test_home_redirige_al_dashboard(self):
        self.assertRedirects(self.client.get('/'), reverse('cuentas:dashboard'))

    def test_el_dashboard_incluye_el_panel_del_equipo(self):
        respuesta = self.client.get(reverse('cuentas:dashboard'))

        self.assertContains(respuesta, 'drawer-equipo')
        self.assertContains(respuesta, 'drawer-equipo-codigo')
        self.assertContains(respuesta, reverse('flota:posiciones'))

    def test_cuenta_lo_que_hay_que_hacer(self):
        """Los contadores salen de las bandejas, no de la imaginación."""
        SolicitudHorometro.objects.create(
            equipo=self.equipo, cliente=self.cliente, usuario_solicita=self.usuario,
            fuente='CLIENTE', fecha_solicitud=timezone.now(),
        )
        OrdenTrabajo.objects.create(
            equipo=self.equipo, tipo=OrdenTrabajo.Tipo.PREVENTIVA, numero_ot='OT-001'
        )
        plan = PlanMantencion.objects.create(tipo_equipo=self.tipo, nombre='Plan')
        ServicioPlan.objects.create(plan=plan, nombre='100h', intervalo_horas=100)

        contexto = self.client.get(reverse('cuentas:dashboard')).context
        self.assertEqual(contexto['solicitudes_pendientes'], 1)
        self.assertEqual(contexto['servicios_vencidos'], 1)  # 150h contra intervalo de 100
        self.assertEqual(contexto['servicios_por_vencer'], 0)
        self.assertEqual(contexto['ots_abiertas'], 1)

    def test_separa_vencido_de_por_vencer(self):
        """Un servicio sobre el intervalo es vencido; dentro del umbral, por vencer."""
        plan = PlanMantencion.objects.create(tipo_equipo=self.tipo, nombre='Plan')
        ServicioPlan.objects.create(plan=plan, nombre='100h', intervalo_horas=100)
        Equipo.objects.create(
            tipo_equipo=self.tipo, codigo='EQ-002', horometro_actual=Decimal('50.0')
        )

        contexto = self.client.get(reverse('cuentas:mantenimientos_pendientes')).context
        self.assertEqual({fila['estado_alerta'] for fila in contexto['filas']}, {'VENCIDO', 'POR_VENCER'})

    def test_cuenta_el_equipo_que_no_volvio(self):
        self.equipo.cambiarEstado(Equipo.Estado.EN_FAENA)
        arriendo = Arriendo.objects.create(
            equipo=self.equipo, cliente=self.cliente, fecha_inicio=date(2026, 1, 5)
        )
        arriendo.cerrar(date(2026, 6, 30))

        contexto = self.client.get(reverse('cuentas:dashboard')).context
        self.assertEqual(contexto['equipos_sin_devolver'], 1)

    def test_las_colas_enlazan_donde_se_resuelven(self):
        response = self.client.get(reverse('cuentas:dashboard'))
        self.assertContains(response, reverse('horometros:index'))
        self.assertContains(response, reverse('mantencion:ordenes_trabajo'))
        self.assertContains(response, reverse('arriendos:arriendos'))
        self.assertContains(response, reverse('cuentas:mantenimientos_pendientes'))

    def test_el_pronostico_ofrece_crear_la_ot(self):
        """Un vencido no es un callejón sin salida: hay un botón que abre el alta."""
        plan = PlanMantencion.objects.create(tipo_equipo=self.tipo, nombre='Plan')
        servicio = ServicioPlan.objects.create(plan=plan, nombre='100h', intervalo_horas=100)

        response = self.client.get(reverse('cuentas:mantenimientos_pendientes'))
        self.assertContains(response, '>Crear OT<')
        self.assertContains(
            response,
            reverse('mantencion:crear_orden') + f'?equipo={self.equipo.id}&servicio={servicio.id}',
        )

    def test_dashboard_presenta_graficos_operativos(self):
        response = self.client.get(reverse('cuentas:dashboard'))
        self.assertContains(response, 'Estado de la flota')
        self.assertContains(response, 'Salud de mantención')
        self.assertContains(response, 'Tareas urgentes')
        self.assertEqual(response.context['estados_flotas'][0]['cantidad'], 1)

    def test_las_pestanas_de_tareas_filtran_la_tabla(self):
        response = self.client.get(reverse('cuentas:dashboard'))

        self.assertContains(response, 'data-filtro-tarea="todas"')
        self.assertContains(response, 'data-filtro-tarea="vencidas"')
        self.assertContains(response, 'data-categoria="vencidas"')
        self.assertContains(response, 'js/tareas-dashboard.js')

    def test_tarjeta_mantencion_filtra_el_pronostico(self):
        plan = PlanMantencion.objects.create(tipo_equipo=self.tipo, nombre='Plan')
        ServicioPlan.objects.create(plan=plan, nombre='100h', intervalo_horas=100)
        Equipo.objects.create(tipo_equipo=self.tipo, codigo='EQ-002', horometro_actual=Decimal('50.0'))

        response = self.client.get(reverse('cuentas:mantenimientos_pendientes'))
        self.assertEqual({fila['estado_alerta'] for fila in response.context['filas']}, {'VENCIDO', 'POR_VENCER'})
        self.assertContains(response, 'Mantenciones por atender')
        dashboard = self.client.get(reverse('cuentas:dashboard'))
        self.assertContains(dashboard, reverse('cuentas:mantenimientos_pendientes'))
        self.assertEqual(
            [fila['estado_alerta'] for fila in self.client.get(reverse('cuentas:mantenimientos_vencidos')).context['filas']],
            ['VENCIDO'],
        )
        self.assertEqual(
            [fila['estado_alerta'] for fila in self.client.get(reverse('cuentas:mantenimientos_por_vencer')).context['filas']],
            ['POR_VENCER'],
        )


class UsuarioManagerTest(TestCase):
    """Anti-escalada de privilegios: las cuentas no pueden elegir su rol ni sus permisos."""

    def setUp(self):
        Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})

    def test_create_user_rechaza_rol_y_permisos(self):
        for campo in ('rol', 'is_staff', 'is_superuser'):
            with self.assertRaises(ValueError):
                Usuario.objects.create_user(email='a@v.cl', password='x', nombre='A', **{campo: True})

    def test_create_user_asigna_rol_planificador_sin_superusuario(self):
        u = Usuario.objects.create_user(email='b@v.cl', password='x', nombre='B')
        self.assertEqual(u.rol.nombre, 'planificador')
        self.assertTrue(u.is_staff)
        self.assertFalse(u.is_superuser)
        self.assertNotEqual(u.password, 'x')  # se guarda el hash, no la contraseña

    def test_create_superuser(self):
        u = Usuario.objects.create_superuser(email='c@v.cl', password='x', nombre='C')
        self.assertTrue(u.is_superuser and u.is_staff and u.is_active)

    def test_email_obligatorio(self):
        with self.assertRaises(ValueError):
            Usuario.objects.create_user(email='', password='x', nombre='D')

    def test_rol_inexistente(self):
        Rol.objects.all().delete()
        with self.assertRaises(ValueError):
            Usuario.objects.create_user(email='e@v.cl', password='x', nombre='E')


class GestionUsuariosTest(TestCase):
    def setUp(self):
        self.rol, _ = Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.admin = Usuario.objects.create_user(
            email='admin@vilas.cl', password='UnaClaveSegura123', nombre='Administrador'
        )

    def test_personal_puede_crear_usuario_con_email(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('cuentas:crear_usuario'), {
            'nombre': 'Nueva Persona',
            'email': 'nueva@vilas.cl',
            'rol': self.rol.id,
            'cliente': '',
            'is_active': 'on',
            'password1': 'ClaveSeguraParaPrueba123',
            'password2': 'ClaveSeguraParaPrueba123',
        })
        self.assertRedirects(response, reverse('cuentas:usuarios'))
        usuario = Usuario.objects.get(email='nueva@vilas.cl')
        self.assertTrue(usuario.check_password('ClaveSeguraParaPrueba123'))
        self.assertTrue(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

    def test_usuario_no_autorizado_no_ve_gestion(self):
        self.admin.is_staff = False
        self.admin.save(update_fields=['is_staff'])
        self.client.force_login(self.admin)
        response = self.client.get(reverse('cuentas:usuarios'))
        self.assertEqual(response.status_code, 302)

    def test_recuperacion_por_correo_muestra_mensaje_neutro(self):
        response = self.client.post(reverse('cuentas:password_reset'), {'email': self.admin.email})
        self.assertRedirects(response, reverse('cuentas:password_reset_done'))

    def test_no_existe_registro_abierto(self):
        response = self.client.get('/registro/')
        self.assertNotEqual(response.status_code, 200)
        login = self.client.get(reverse('cuentas:login'))
        self.assertNotContains(login, 'Registrarse')

    def test_cuenta_creada_desde_la_pantalla_debe_verificar_su_correo(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('cuentas:crear_usuario'), {
            'nombre': 'Nueva Persona',
            'email': 'nueva@vilas.cl',
            'rol': self.rol.id,
            'cliente': '',
            'is_active': 'on',
            'password1': 'ClaveSeguraParaPrueba123',
            'password2': 'ClaveSeguraParaPrueba123',
        })
        nueva = Usuario.objects.get(email='nueva@vilas.cl')
        self.assertFalse(nueva.email_verificado)
        self.client.force_login(nueva)
        self.assertRedirects(self.client.get(reverse('cuentas:dashboard')), reverse('cuentas:verificar'))


class SinDevolverPorEstadoTest(TestCase):
    """Solo un equipo en faena con el arriendo cerrado cuenta como sin devolver."""

    def setUp(self):
        self.rol, _ = Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.usuario = Usuario.objects.create_user(email='plan@vilas.cl', password='test1234', nombre='Planificador')
        self.cliente = Cliente.objects.create(rut='11111111-1', razon_social='Cliente X')
        self.tipo = TipoEquipo.objects.create(nombre='Generador', unidad_medida=TipoEquipo.UnidadMedida.HORAS)
        self.client.force_login(self.usuario)

    def _con_arriendo_cerrado(self, estado):
        equipo = Equipo.objects.create(tipo_equipo=self.tipo, codigo=f'EQ-{estado}', estado=estado)
        arriendo = Arriendo.objects.create(equipo=equipo, cliente=self.cliente, fecha_inicio=date(2026, 1, 5))
        arriendo.cerrar(date(2026, 6, 30))
        return equipo

    def test_un_equipo_interno_no_cuenta_como_sin_devolver(self):
        self._con_arriendo_cerrado(Equipo.Estado.INTERNO)
        contexto = self.client.get(reverse('cuentas:dashboard')).context
        self.assertEqual(contexto['equipos_sin_devolver'], 0)

    def test_un_equipo_en_faena_si_cuenta(self):
        self._con_arriendo_cerrado(Equipo.Estado.EN_FAENA)
        contexto = self.client.get(reverse('cuentas:dashboard')).context
        self.assertEqual(contexto['equipos_sin_devolver'], 1)


class ManualDeUsoTest(TestCase):
    """El manual es una página estática, pero sigue exigiendo sesión iniciada."""

    def setUp(self):
        self.rol, _ = Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.usuario = Usuario.objects.create_user(email='manual@vilas.cl', password='test1234', nombre='Manual')
        self.usuario.email_verificado = True
        self.usuario.save(update_fields=['email_verificado'])
        self.client.force_login(self.usuario)

    def test_el_manual_muestra_sus_secciones(self):
        respuesta = self.client.get(reverse('cuentas:manual'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Manual de uso')
        self.assertContains(respuesta, 'Flota en vivo')
        self.assertContains(respuesta, 'Órdenes de trabajo')

    def test_el_panel_enlaza_el_manual(self):
        respuesta = self.client.get(reverse('cuentas:dashboard'))
        self.assertContains(respuesta, reverse('cuentas:manual'))

    def test_sin_sesion_manda_al_login(self):
        self.client.logout()
        respuesta = self.client.get(reverse('cuentas:manual'))

        self.assertRedirects(
            respuesta,
            f"{reverse('cuentas:login')}?next={reverse('cuentas:manual')}",
        )


class SegundoFactorDemoTest(TestCase):
    """El login por formulario pide el código demostrativo antes de dejar pasar."""

    def setUp(self):
        self.rol, _ = Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.usuario = Usuario.objects.create_user(
            email='dos@vilas.cl', password='clave-segura-123', nombre='Dos Pasos'
        )
        self.usuario.email_verificado = True
        self.usuario.save(update_fields=['email_verificado'])

    def _entrar(self):
        return self.client.post(reverse('cuentas:login'), {
            'username': 'dos@vilas.cl',
            'password': 'clave-segura-123',
        })

    def _codigo(self, codigo):
        return {
            f'digito_{posicion}': digito
            for posicion, digito in enumerate(codigo, start=1)
        }

    def _pide_codigo(self, pagina):
        """URL de la pantalla del código que recuerda la página pedida."""
        return f"{reverse('cuentas:verificacion_dos_pasos')}?{urlencode({'next': pagina})}"

    def test_el_login_deja_la_sesion_a_la_espera_del_codigo(self):
        self._entrar()
        respuesta = self.client.get(reverse('cuentas:dashboard'))

        self.assertRedirects(respuesta, self._pide_codigo(reverse('cuentas:dashboard')))

    def test_despues_del_codigo_vuelve_a_la_pagina_pedida(self):
        self._entrar()
        respuesta = self.client.get(reverse('flota:equipos'))
        self.assertRedirects(respuesta, self._pide_codigo(reverse('flota:equipos')))

        respuesta = self.client.post(self._pide_codigo(reverse('flota:equipos')), {
            **self._codigo('123456'),
            'siguiente': reverse('flota:equipos'),
        })
        self.assertRedirects(respuesta, reverse('flota:equipos'))

    def test_el_codigo_no_redirige_a_otro_sitio(self):
        self._entrar()
        respuesta = self.client.post(reverse('cuentas:verificacion_dos_pasos'), {
            **self._codigo('123456'),
            'siguiente': 'https://malicioso.example/',
        })
        self.assertRedirects(respuesta, reverse('cuentas:dashboard'))

    def test_el_codigo_correcto_abre_el_panel(self):
        self._entrar()
        respuesta = self.client.post(
            reverse('cuentas:verificacion_dos_pasos'), self._codigo('123456')
        )

        self.assertRedirects(respuesta, reverse('cuentas:dashboard'))
        self.assertEqual(self.client.get(reverse('cuentas:dashboard')).status_code, 200)

    def test_el_codigo_incorrecto_no_abre_el_panel(self):
        self._entrar()
        respuesta = self.client.post(
            reverse('cuentas:verificacion_dos_pasos'), self._codigo('000000')
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'no coincide')
        self.assertRedirects(
            self.client.get(reverse('cuentas:dashboard')),
            self._pide_codigo(reverse('cuentas:dashboard')),
        )

    def test_la_pantalla_muestra_el_codigo_de_demostracion(self):
        self._entrar()
        respuesta = self.client.get(reverse('cuentas:verificacion_dos_pasos'))

        self.assertContains(respuesta, 'Modo demostración')
        self.assertContains(respuesta, '123456')

    def test_sin_sesion_manda_al_login(self):
        respuesta = self.client.get(reverse('cuentas:verificacion_dos_pasos'))
        destino = urlparse(respuesta.url)

        self.assertEqual(destino.path, reverse('cuentas:login'))
        self.assertEqual(
            parse_qs(destino.query).get('next'),
            [reverse('cuentas:verificacion_dos_pasos')],
        )

    def test_con_el_interruptor_apagado_no_pide_codigo(self):
        with self.settings(SEGUNDO_FACTOR_DEMO=False):
            self._entrar()
            respuesta = self.client.get(reverse('cuentas:dashboard'))

        self.assertEqual(respuesta.status_code, 200)


class BloqueoLoginTest(TestCase):
    """Protección contra fuerza bruta: el correo se bloquea tras varios fallos seguidos."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.usuario = Usuario.objects.create_user(
            email='plan@vilas.cl', password='ClaveCorrecta123', nombre='Planificador'
        )
        self.url = reverse('cuentas:login')

    def _intentar(self, clave):
        return self.client.post(self.url, {'username': 'plan@vilas.cl', 'password': clave})

    def test_clave_correcta_inicia_sesion(self):
        response = self._intentar('ClaveCorrecta123')
        self.assertEqual(response.status_code, 302)

    def test_bloquea_tras_el_maximo_de_intentos(self):
        from django.conf import settings

        for _ in range(settings.LOGIN_MAX_INTENTOS):
            self.assertEqual(self._intentar('incorrecta').status_code, 200)
        # Bloqueado: ni siquiera la clave correcta entra.
        response = self._intentar('ClaveCorrecta123')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Demasiados intentos fallidos')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_un_ingreso_correcto_reinicia_el_contador(self):
        from django.conf import settings

        for _ in range(settings.LOGIN_MAX_INTENTOS - 1):
            self._intentar('incorrecta')
        self.assertEqual(self._intentar('ClaveCorrecta123').status_code, 302)
        self.client.logout()
        for _ in range(settings.LOGIN_MAX_INTENTOS - 1):
            self._intentar('incorrecta')
        self.assertEqual(self._intentar('ClaveCorrecta123').status_code, 302)

    def test_el_bloqueo_no_distingue_mayusculas_del_correo(self):
        from django.conf import settings

        for _ in range(settings.LOGIN_MAX_INTENTOS):
            self._intentar('incorrecta')
        response = self.client.post(self.url, {'username': 'PLAN@VILAS.CL', 'password': 'ClaveCorrecta123'})
        self.assertContains(response, 'Demasiados intentos fallidos')


class PermisosPorRolTest(TestCase):
    """Control de acceso por rol (OWASP A01): solo planificador o administrador modifican datos."""

    URLS_ESCRITURA_SIN_PK = [
        'mantencion:crear_plan', 'mantencion:crear_servicio', 'mantencion:crear_orden',
        'flota:crear_equipo', 'flota:crear_tipo_equipo', 'arriendos:crear_arriendo',
        'horometros:crear_solicitud', 'insumos:crear_insumo', 'cuentas:crear_cliente',
        'cuentas:crear_usuario',
    ]
    URLS_ESCRITURA_CON_PK = [
        'mantencion:editar_plan', 'mantencion:borrar_plan', 'mantencion:editar_servicio',
        'mantencion:borrar_servicio', 'mantencion:editar_orden', 'mantencion:iniciar_orden',
        'mantencion:borrar_orden', 'mantencion:registrar_insumo', 'mantencion:cerrar_orden',
        'flota:editar_equipo', 'flota:marcar_disponible', 'flota:cambiar_estado',
        'arriendos:cerrar_arriendo', 'horometros:registrar_lectura', 'horometros:borrar_solicitud',
    ]
    URLS_CONSULTA = [
        'mantencion:planes', 'mantencion:ordenes_trabajo', 'flota:equipos',
        'arriendos:arriendos', 'horometros:index', 'insumos:insumos', 'cuentas:dashboard',
    ]

    def setUp(self):
        Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.rol_consulta = Rol.objects.create(nombre='consulta', descripcion='Solo lectura')
        self.planificador = Usuario.objects.create_user(
            email='plan@vilas.cl', password='test1234', nombre='Planificador'
        )
        self.consulta = Usuario.objects.create_user(
            email='consulta@vilas.cl', password='test1234', nombre='Consulta'
        )
        self.consulta.rol = self.rol_consulta
        self.consulta.save(update_fields=['rol'])

    def test_rol_sin_permiso_recibe_403_al_crear(self):
        self.client.force_login(self.consulta)
        for nombre in self.URLS_ESCRITURA_SIN_PK:
            with self.subTest(url=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)
                self.assertEqual(self.client.post(reverse(nombre), {}).status_code, 403)

    def test_rol_sin_permiso_recibe_403_al_editar_o_borrar(self):
        self.client.force_login(self.consulta)
        for nombre in self.URLS_ESCRITURA_CON_PK:
            with self.subTest(url=nombre):
                respuesta = self.client.post(reverse(nombre, args=[1]), {})
                self.assertEqual(respuesta.status_code, 403)

    def test_rol_sin_permiso_no_borra_una_orden(self):
        tipo = TipoEquipo.objects.create(nombre='Generador', unidad_medida=TipoEquipo.UnidadMedida.HORAS)
        equipo = Equipo.objects.create(tipo_equipo=tipo, codigo='GEN-001')
        orden = OrdenTrabajo.objects.create(
            equipo=equipo, numero_ot='OT-0001', tipo=OrdenTrabajo.Tipo.CORRECTIVA
        )
        self.client.force_login(self.consulta)
        respuesta = self.client.post(reverse('mantencion:borrar_orden', args=[orden.pk]))
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(OrdenTrabajo.objects.filter(pk=orden.pk).exists())

    def test_rol_sin_permiso_puede_consultar(self):
        self.client.force_login(self.consulta)
        for nombre in self.URLS_CONSULTA:
            with self.subTest(url=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)

    def test_planificador_puede_abrir_los_formularios(self):
        self.client.force_login(self.planificador)
        for nombre in self.URLS_ESCRITURA_SIN_PK:
            with self.subTest(url=nombre):
                self.assertNotEqual(self.client.get(reverse(nombre)).status_code, 403)

    def test_superusuario_siempre_puede_gestionar(self):
        from cuentas.permisos import puedeGestionar

        self.consulta.is_superuser = True
        self.consulta.save(update_fields=['is_superuser'])
        self.assertTrue(puedeGestionar(self.consulta))


class CorreccionesCuentasTest(TestCase):
    """Regresiones: primer código de verificación, búsqueda y panel."""

    def setUp(self):
        Rol.objects.get_or_create(nombre='planificador', defaults={'descripcion': 'Planificador'})
        self.usuario = Usuario.objects.create_user(
            email='plan@vilas.cl', password='test1234', nombre='Planificador'
        )
        self.tipo = TipoEquipo.objects.create(nombre='Generador', unidad_medida=TipoEquipo.UnidadMedida.HORAS)

    def _sin_verificar(self):
        nueva = Usuario.objects.create_user(
            email='nueva@vilas.cl', password='test1234', nombre='Nueva', email_verificado=False
        )
        self.client.force_login(nueva)
        return nueva

    def test_la_pantalla_de_verificacion_envia_el_primer_codigo(self):
        from django.core import mail

        nueva = self._sin_verificar()
        respuesta = self.client.get(reverse('cuentas:verificar'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        nueva.refresh_from_db()
        self.assertIn(nueva.codigo_verificacion, mail.outbox[0].body)

        # Con un código vigente, volver a abrir la pantalla no manda otro.
        self.client.get(reverse('cuentas:verificar'))
        self.assertEqual(len(mail.outbox), 1)

    def test_una_falla_del_correo_no_es_un_error_500(self):
        from unittest import mock

        self._sin_verificar()
        with mock.patch('cuentas.views.enviarCodigoVerificacion', side_effect=RuntimeError('caído')), \
                self.assertLogs('cuentas.views', level='ERROR'):
            respuesta = self.client.get(reverse('cuentas:verificar'))
            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, 'No pudimos enviar el código')

            respuesta = self.client.post(reverse('cuentas:reenviar_codigo'))
            self.assertRedirects(
                respuesta, f"{reverse('cuentas:verificar')}?enviado=0", fetch_redirect_response=False
            )

    def test_la_busqueda_no_repite_el_prefijo_de_la_ot(self):
        self.client.force_login(self.usuario)
        equipo = Equipo.objects.create(tipo_equipo=self.tipo, codigo='EQ-001')
        OrdenTrabajo.objects.create(equipo=equipo, tipo=OrdenTrabajo.Tipo.PREVENTIVA, numero_ot='OT-0042')

        datos = self.client.get(reverse('cuentas:buscar'), {'q': 'OT-0042', 'formato': 'json'}).json()
        self.assertEqual([orden['titulo'] for orden in datos['ordenes']], ['OT-0042'])

    def test_el_panel_lista_los_equipos_sin_devolver(self):
        self.client.force_login(self.usuario)
        cliente = Cliente.objects.create(rut='11111111-1', razon_social='Cliente X')
        equipo = Equipo.objects.create(tipo_equipo=self.tipo, codigo='EQ-001')
        equipo.cambiarEstado(Equipo.Estado.EN_FAENA)
        arriendo = Arriendo.objects.create(equipo=equipo, cliente=cliente, fecha_inicio=date(2026, 1, 5))
        arriendo.cerrar(date(2026, 6, 30))

        respuesta = self.client.get(reverse('cuentas:dashboard'))
        self.assertContains(respuesta, '1 equipo sin devolver')

    def test_el_donut_cubre_toda_la_flota(self):
        self.client.force_login(self.usuario)
        for numero, estado in enumerate(
            [Equipo.Estado.DISPONIBLE, Equipo.Estado.EN_FAENA, Equipo.Estado.INTERNO], start=1
        ):
            Equipo.objects.create(tipo_equipo=self.tipo, codigo=f'EQ-{numero}', estado=estado)

        donut = self.client.get(reverse('cuentas:dashboard')).context['flota_donut']
        self.assertTrue(donut.endswith(' 100.0%'), donut)
