/**
 * شفق حجمی هیرو — نور، نه ذرات شلوغ
 *
 * @package Hesabix2
 */
(function () {
    'use strict';

    var canvas = document.getElementById('fp-hero-canvas');
    if (!canvas) {
        return;
    }

    var ctx = canvas.getContext('2d');
    if (!ctx) {
        return;
    }

    var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var stars = [];
    var raf = 0;
    var dpr = 1;
    var width = 0;
    var height = 0;
    var t = 0;
    var visible = true;

    function resize() {
        var parent = canvas.parentElement;
        if (!parent) {
            return;
        }
        dpr = Math.min(window.devicePixelRatio || 1, 1.5);
        width = parent.clientWidth;
        height = parent.clientHeight;
        canvas.width = Math.max(1, Math.floor(width * dpr));
        canvas.height = Math.max(1, Math.floor(height * dpr));
        canvas.style.width = width + 'px';
        canvas.style.height = height + 'px';
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        seed();
    }

    function seed() {
        var count = reducedMotion ? 24 : (width < 640 ? 42 : 72);
        stars = [];
        for (var i = 0; i < count; i++) {
            stars.push({
                x: Math.random() * width,
                y: Math.random() * height,
                r: 0.4 + Math.random() * 1.4,
                a: 0.08 + Math.random() * 0.28,
                p: Math.random() * Math.PI * 2,
                s: 0.04 + Math.random() * 0.12
            });
        }
    }

    function nebula() {
        var gx = width * (0.78 + Math.sin(t * 0.6) * 0.04);
        var gy = height * (0.18 + Math.cos(t * 0.45) * 0.05);
        var g = ctx.createRadialGradient(gx, gy, 20, gx, gy, width * 0.55);
        g.addColorStop(0, 'rgba(56, 189, 248, 0.22)');
        g.addColorStop(0.35, 'rgba(14, 165, 233, 0.08)');
        g.addColorStop(1, 'rgba(0, 24, 112, 0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, width, height);

        var g2 = ctx.createRadialGradient(
            width * (0.18 + Math.cos(t * 0.35) * 0.03),
            height * (0.78 + Math.sin(t * 0.4) * 0.04),
            8,
            width * 0.2,
            height * 0.8,
            width * 0.4
        );
        g2.addColorStop(0, 'rgba(249, 115, 22, 0.1)');
        g2.addColorStop(1, 'rgba(0, 12, 48, 0)');
        ctx.fillStyle = g2;
        ctx.fillRect(0, 0, width, height);
    }

    function drawStars(moving) {
        stars.forEach(function (p) {
            if (moving) {
                p.y -= p.s;
                if (p.y < -4) {
                    p.y = height + 4;
                    p.x = Math.random() * width;
                }
            }
            ctx.beginPath();
            ctx.fillStyle = 'rgba(186, 230, 253,' + p.a + ')';
            ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
            ctx.fill();
        });
    }

    function drawStatic() {
        ctx.clearRect(0, 0, width, height);
        nebula();
        drawStars(false);
    }

    function frame() {
        if (!visible) {
            raf = 0;
            return;
        }
        t += 0.0035;
        ctx.clearRect(0, 0, width, height);
        nebula();
        drawStars(true);
        raf = window.requestAnimationFrame(frame);
    }

    function start() {
        if (reducedMotion) {
            drawStatic();
            return;
        }
        if (!raf) {
            raf = window.requestAnimationFrame(frame);
        }
    }

    function stop() {
        if (raf) {
            window.cancelAnimationFrame(raf);
            raf = 0;
        }
    }

    resize();
    start();

    window.addEventListener('resize', function () {
        stop();
        resize();
        start();
    });

    if ('IntersectionObserver' in window) {
        var io = new IntersectionObserver(function (entries) {
            visible = entries[0] && entries[0].isIntersecting;
            if (visible) {
                start();
            } else {
                stop();
            }
        }, { threshold: 0.05 });
        io.observe(canvas);
    }
})();
