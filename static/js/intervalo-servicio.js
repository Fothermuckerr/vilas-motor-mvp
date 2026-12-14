/*
 * Unidad del intervalo en el formulario de servicios de un plan.
 *
 * El intervalo se escribe en dos campos: la cantidad y la unidad. La unidad
 * no se elige a mano: es la del tipo de equipo del plan (horas para las
 * máquinas con horómetro, kilómetros para las que llevan odómetro). Cada
 * opción del select de planes trae esa unidad en data-unidad (la pone el
 * servidor), así que al elegir el plan la unidad se marca sola.
 */
(function () {
    'use strict';

    var plan = document.querySelector('[data-plan-con-unidad]');
    var unidad = document.querySelector('[data-unidad-del-plan]');
    if (!plan || !unidad) {
        return;
    }

    function actualizar() {
        var opcion = plan.options[plan.selectedIndex];
        unidad.value = (opcion && opcion.getAttribute('data-unidad')) || '';
    }

    plan.addEventListener('change', actualizar);
    actualizar();
}());
