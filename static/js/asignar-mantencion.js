/*
 * Drawer "Asignar mantención" de la lista de equipos.
 *
 * El botón de la fila lleva el equipo, su tipo y el próximo servicio del plan.
 * El select de servicios se arma solo con los servicios del tipo de ese equipo
 * (datos embebidos por el servidor) y queda marcado el servicio sugerido.
 * El POST lo sigue resolviendo la vista crear_orden de mantencion.
 */
(function () {
    'use strict';

    var drawer = document.getElementById('drawer-mantencion');
    var formulario = document.getElementById('formulario-mantencion');
    var campoEquipo = document.getElementById('id_equipo');
    var equipoTitulo = document.getElementById('drawer-mantencion-equipo');
    var selectServicio = document.getElementById('id_servicio_plan');
    var selectTipo = document.getElementById('id_tipo');
    var campoFecha = document.getElementById('id_fecha_programada');
    var campoObservaciones = document.getElementById('id_observaciones');
    var avisoSinPlan = document.getElementById('mantencion-sin-plan');
    var enlacePlan = document.getElementById('mantencion-enlace-plan');
    var avisoOTAbierta = document.getElementById('mantencion-ot-abierta');
    var detalleOTAbierta = document.getElementById('mantencion-ot-detalle');
    var enlaceOTAbierta = document.getElementById('mantencion-ot-enlace');
    var botonEnviar = document.getElementById('boton-asignar-mantencion');
    var fuenteDatos = document.getElementById('servicios-por-tipo');

    if (!drawer || !formulario || !fuenteDatos || !selectServicio) {
        return;
    }

    var serviciosPorTipo = JSON.parse(fuenteDatos.textContent);

    function serviciosDelTipo(tipoEquipo) {
        return serviciosPorTipo[String(tipoEquipo)] || [];
    }

    function llenarServicios(tipoEquipo, servicioSugerido) {
        var servicios = serviciosDelTipo(tipoEquipo);
        selectServicio.innerHTML = '';

        var sinServicio = document.createElement('option');
        sinServicio.value = '';
        sinServicio.textContent = 'Sin servicio (correctiva)';
        selectServicio.appendChild(sinServicio);

        servicios.forEach(function (servicio) {
            var opcion = document.createElement('option');
            opcion.value = servicio.id;
            opcion.textContent = servicio.intervalo
                ? servicio.nombre + ' · cada ' + servicio.intervalo + ' ' + servicio.unidad
                : servicio.nombre;
            selectServicio.appendChild(opcion);
        });

        selectServicio.disabled = servicios.length === 0;
        if (servicios.length > 0) {
            var existeSugerido = servicioSugerido &&
                servicios.some(function (servicio) { return String(servicio.id) === String(servicioSugerido); });
            selectServicio.value = existeSugerido ? String(servicioSugerido) : String(servicios[0].id);
        }

        if (avisoSinPlan) {
            avisoSinPlan.hidden = servicios.length > 0;
        }
    }

    document.querySelectorAll('[data-asignar-mantencion]').forEach(function (boton) {
        boton.addEventListener('click', function () {
            campoEquipo.value = boton.dataset.equipoId;
            equipoTitulo.textContent = boton.dataset.equipoCodigo + ' · ' + boton.dataset.equipoDetalle;
            llenarServicios(boton.dataset.equipoTipo, boton.dataset.servicio);
            selectTipo.value = 'PREVENTIVA';
            campoFecha.value = '';
            campoObservaciones.value = '';
            if (enlacePlan) {
                enlacePlan.href = boton.dataset.planUrl;
            }

            // Una máquina con OT abierta no acepta otra mantención: se explica
            // en el drawer y el formulario queda bloqueado.
            var ordenAbierta = boton.dataset.otNumero || '';
            if (avisoOTAbierta) {
                avisoOTAbierta.hidden = !ordenAbierta;
            }
            if (ordenAbierta) {
                detalleOTAbierta.textContent =
                    boton.dataset.otNumero + ' · ' + boton.dataset.otServicio + ' · ' + boton.dataset.otEstado;
                enlaceOTAbierta.href = boton.dataset.otUrl;
            }
            selectTipo.disabled = Boolean(ordenAbierta);
            campoFecha.disabled = Boolean(ordenAbierta);
            campoObservaciones.disabled = Boolean(ordenAbierta);
            botonEnviar.disabled = Boolean(ordenAbierta);
            selectServicio.disabled = Boolean(ordenAbierta) || serviciosDelTipo(boton.dataset.equipoTipo).length === 0;

            drawer.showModal();
        });
    });

    drawer.querySelectorAll('[data-cerrar-drawer]').forEach(function (boton) {
        boton.addEventListener('click', function () {
            drawer.close();
        });
    });
})();
