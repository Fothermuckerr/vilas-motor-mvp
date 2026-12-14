/*
 * Servicio y tipo de una OT según el equipo elegido.
 *
 * Cada opción del select de equipos trae su tipo de equipo y el servicio que
 * le toca según el pronóstico (data-tipo-equipo, data-servicio-sugerido), y
 * cada servicio trae el tipo de equipo de su plan. Al elegir el equipo:
 *   - el select de servicios queda solo con los del plan de ese equipo, que
 *     ya vienen en su unidad (horas o km);
 *   - se marca el servicio que le toca;
 *   - el tipo pasa a preventiva, o a correctiva si el equipo no tiene plan.
 * Todo se puede cambiar a mano antes de guardar.
 */
(function () {
    'use strict';

    function primerServicio(select) {
        for (var i = 0; i < select.options.length; i++) {
            if (select.options[i].value) {
                return select.options[i].value;
            }
        }
        return '';
    }

    function iniciar(equipo) {
        var formulario = equipo.form;
        var servicio = formulario ? formulario.querySelector('[data-servicio-de-ot]') : null;
        if (!servicio) {
            return;
        }
        var tipo = formulario.querySelector('[data-tipo-de-ot]');
        var todas = Array.prototype.map.call(servicio.options, function (opcion) {
            return opcion.cloneNode(true);
        });

        function opcionDelEquipo() {
            var opcion = equipo.options[equipo.selectedIndex];
            return opcion && opcion.value ? opcion : null;
        }

        // Deja solo los servicios del tipo del equipo. Sin equipo elegido queda
        // solo "sin servicio": primero se elige la máquina.
        function armarServicios() {
            var opcion = opcionDelEquipo();
            var idTipo = opcion ? opcion.getAttribute('data-tipo-equipo') : null;
            var elegido = servicio.value;
            servicio.innerHTML = '';
            todas.forEach(function (original) {
                if (!original.value || (idTipo && original.getAttribute('data-tipo-equipo') === idTipo)) {
                    servicio.appendChild(original.cloneNode(true));
                }
            });
            servicio.value = elegido;
            if (servicio.value !== elegido) {
                servicio.value = '';
            }
        }

        function sugerirServicio() {
            var opcion = opcionDelEquipo();
            var sugerido = opcion ? opcion.getAttribute('data-servicio-sugerido') : null;
            servicio.value = sugerido || '';
            if (!servicio.value) {
                servicio.value = primerServicio(servicio);
            }
            if (tipo) {
                tipo.value = servicio.value ? 'PREVENTIVA' : 'CORRECTIVA';
            }
        }

        equipo.addEventListener('change', function () {
            armarServicios();
            sugerirServicio();
        });

        armarServicios();
        if (equipo.hasAttribute('data-sugerir-al-cargar')) {
            sugerirServicio();
        }
    }

    document.querySelectorAll('[data-equipo-de-ot]').forEach(iniciar);
}());
