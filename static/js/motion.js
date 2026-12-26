// Movement shared by the landing page and the workspace: springs and curves.
window.motion = (() => {
    "use strict";

    const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
    const mix = (a, b, share) => a + (b - a) * share;
    const smooth = (value) => value * value * (3 - 2 * value);
    const OUT = "cubic-bezier(.16, 1, .3, 1)";
    const IN_OUT = "cubic-bezier(.65, 0, .35, 1)";

    // A damped spring as a CSS easing. bounce 0 arrives without overshoot.
    function spring(bounce) {
        if (!CSS.supports("animation-timing-function", "linear(0, 1)")) return OUT;
        const damping = 1 - bounce, speed = 7 / damping, wave = speed * Math.sqrt(1 - damping * damping);
        const points = Array.from({ length: 31 }, (_, i) => {
            const t = i / 30, fade = Math.exp(-damping * speed * t);
            return 1 - fade * (Math.cos(wave * t) + (wave ? damping * speed / wave * Math.sin(wave * t) : speed * t));
        });
        points[30] = 1;
        return `linear(${points.map((p) => p.toFixed(4)).join()})`;
    }

    // Keyframes along a curve: nothing thrown by hand moves in a straight line.
    function curve(from, bend, to, frameAt, steps = 14) {
        return Array.from({ length: steps + 1 }, (_, i) => {
            const p = i / steps, q = 1 - p;
            const x = q * q * from.x + 2 * q * p * bend.x + p * p * to.x;
            const y = q * q * from.y + 2 * q * p * bend.y + p * p * to.y;
            return frameAt(x, y, p);
        });
    }

    return { clamp, mix, smooth, spring, curve, OUT, IN_OUT };
})();
