/*
 * Etiqueta del intervalo en el formulario de servicios de un plan.
 *
 * El intervalo se mide en la unidad del tipo de equipo del plan: horas de uso
 * para las máquinas con horómetro y kilómetros para las que llevan odómetro.
 * Cada opción del select de planes trae esa unidad en data-unidad (la pone el
 * servidor), así que al elegir el plan la etiqueta cambia sin pedirle nada.
 */
(function () {
    'use strict';

    var plan = document.querySelector('[data-plan-con-unidad]');
    var intervalo = document.querySelector('[data-intervalo-con-unidad]');
    if (!plan || !intervalo) {
        return;
    }

    var etiqueta = document.querySelector('label[for="' + intervalo.id + '"]');
    if (!etiqueta) {
        return;
    }

    function actualizar() {
        var opcion = plan.options[plan.selectedIndex];
        var unidad = opcion ? opcion.getAttribute('data-unidad') : null;
        etiqueta.textContent = unidad ? 'Intervalo (' + unidad + '):' : 'Intervalo:';
    }

    plan.addEventListener('change', actualizar);
    actualizar();
}());
