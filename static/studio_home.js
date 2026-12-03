/*
  Shepiitko Studio — admin home.
  The intro and reveals are pure CSS (studio_home.css); this file only
  remembers that the intro was seen, lets a click or key skip it, and counts
  today's figures up once they appear.
*/
(function () {
    'use strict';

    var root = document.documentElement;
    var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var intro = root.classList.contains('studio-intro');
    var INTRO_MS = 2450;   // matches --d in the CSS
    var FIGURES_MS = 450;  // first figure starts rising after the greeting
    var counted = false;
    var timer = 0;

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

    function finishIntro() {
        try { sessionStorage.setItem('studio-intro-seen', '1'); } catch (e) {}
    }

    function skip() {
        if (!intro || root.classList.contains('studio-skip')) return;
        root.classList.add('studio-skip');
        window.clearTimeout(timer);
        timer = window.setTimeout(countUp, FIGURES_MS);
        finishIntro();
    }

    function init() {
        if (intro) {
            finishIntro();
            timer = window.setTimeout(countUp, INTRO_MS + FIGURES_MS);
            document.addEventListener('pointerdown', skip, { once: true });
            document.addEventListener('keydown', skip, { once: true });
        } else {
            timer = window.setTimeout(countUp, FIGURES_MS);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
