/*
  Shepiitko Studio — admin home.
  The reveals are pure CSS (studio_home.css); this file counts today's
  figures up once they appear.
*/
(function () {
    'use strict';

    var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var FIGURES_MS = 450;  // first figure starts rising after the greeting
    var counted = false;

    function format(value, decimals) {
        var fixed = value.toFixed(decimals);
        var parts = fixed.split('.');
        parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
        return parts.join(',');
    }

    function countUp() {
        if (counted) return;
        counted = true;
        var nodes = document.querySelectorAll('.studio-stat__number[data-count]');
        Array.prototype.forEach.call(nodes, function (node, index) {
            if (node.textContent.trim() === '—') return;
            var target = parseFloat(node.getAttribute('data-count')) || 0;
            var decimals = parseInt(node.getAttribute('data-decimals'), 10) || 0;
            var final = node.textContent;
            if (reduce || target === 0) return;

            var duration = 1100;
            var start = 0;
            node.textContent = format(0, decimals);
            window.setTimeout(function () {
                function step(now) {
                    if (!start) start = now;
                    var t = Math.min(1, (now - start) / duration);
                    var eased = 1 - Math.pow(1 - t, 3);
                    node.textContent = t < 1 ? format(target * eased, decimals) : final;
                    if (t < 1) window.requestAnimationFrame(step);
                }
                window.requestAnimationFrame(step);
            }, index * 100);
        });
    }

    function init() {
        window.setTimeout(countUp, FIGURES_MS);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
