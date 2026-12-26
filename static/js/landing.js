// The landing page works without this file. It adds movement, and every
// movement ends in the state the page already shows without it.
(() => {
    "use strict";

    const root = document.documentElement;
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const wide = matchMedia("(min-width: 900px)");
    const touch = matchMedia("(pointer: coarse)");
    const $ = (selector, within = document) => within.querySelector(selector);
    const $$ = (selector, within = document) => [...within.querySelectorAll(selector)];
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
    const SETTLE = spring(.22), LAND = spring(.12);

    const hero = $(".hero");
    const follow = $(".follow");
    const stops = $$(".stop");
    const cabinet = $(".cabinet");
    const close = $(".close");

    // ---- Scroll and pointer -------------------------------------------------
    // Values ease towards where the page is, by elapsed time, so a mouse wheel
    // doesn't move things in steps and every refresh rate looks the same.
    // Touch follows the finger exactly.
    const now = { s: 0, at: 0, p: 0, t: 0, x: 0, y: 0 };
    const goal = { ...now };
    const LAG = { s: 90, at: 110, p: 120, t: 110, x: 170, y: 170 };
    const swing = { angle: 0, speed: 0 };
    let frame = 0, last = 0, travelled = 0, kicked = false;

    function aim() {
        const height = innerHeight;
        const top = hero.getBoundingClientRect();
        goal.s = clamp(-top.top / top.height);
        const f = follow.getBoundingClientRect();
        goal.at = clamp(-f.top / (f.height - height)) * (stops.length - 1);
        const c = cabinet.getBoundingClientRect();
        goal.p = clamp((height - c.top) / (height + c.height));
        const e = close.getBoundingClientRect();
        goal.t = clamp(-e.top / (e.height - height));
        // Off screen there is nothing to ease: be there already.
        if (top.bottom < 0) now.s = goal.s;
        if (f.top > height || f.bottom < 0) now.at = goal.at;
        if (c.top > height || c.bottom < 0) now.p = goal.p;
        if (e.top > height) now.t = goal.t;
        if (!kicked && f.top < height * .45 && f.bottom > 0) { kicked = true; swing.speed = 26; }
        return { height, f };
    }

    function wake() {
        if (!frame && !calm.matches) { last = 0; frame = requestAnimationFrame(tick); }
    }

    function tick(time) {
        const { height, f } = aim();
        const step = last ? Math.min(time - last, 50) : 16;
        last = time;
        let moving = false;
        for (const key in now) {
            const gap = goal[key] - now[key];
            if (touch.matches || Math.abs(gap) < .0004) now[key] = goal[key];
            else { now[key] += gap * (1 - Math.exp(-step / LAG[key])); moving = true; }
        }
        hero.style.setProperty("--s", now.s.toFixed(4));
        hero.style.setProperty("--x", now.x.toFixed(4));
        hero.style.setProperty("--y", now.y.toFixed(4));
        cabinet.style.setProperty("--p", now.p.toFixed(4));

        if (f.top < height && f.bottom > 0) {
            if (getComputedStyle(follow.firstElementChild).position === "sticky") {
                // Rest at each stop: ease between whole numbers.
                const whole = Math.floor(now.at), eased = whole + smooth(clamp((now.at - whole - .2) / .6));
                const speed = (eased - travelled) / step * 1000;   // stops a second
                travelled = eased;
                // The cards hang from the pipe, so they trail and then settle.
                const dt = step / 1000;
                for (let i = 0; i < 4; i++) {
                    swing.speed += (-95 * (swing.angle - clamp(speed * 3.2, -7, 7)) - 7.5 * swing.speed) * dt / 4;
                    swing.angle += swing.speed * dt / 4;
                }
                if (Math.abs(swing.angle) + Math.abs(swing.speed) > .03) moving = true;
                else swing.angle = swing.speed = 0;
                follow.style.setProperty("--w", `${(-eased * .46 * innerWidth).toFixed(1)}px`);
                follow.style.setProperty("--swing", `${swing.angle.toFixed(3)}deg`);
                follow.style.setProperty("--lead", `${(clamp(speed, -2.4, 2.4) * 16).toFixed(1)}px`);
                stops.forEach((stop, i) => {
                    const d = clamp(i - eased, -1, 1);
                    stop.style.setProperty("--d", d.toFixed(3));
                    stop.style.setProperty("--a", Math.abs(d).toFixed(3));
                });
            } else {
                const run = f.height - 300;
                follow.style.setProperty("--v", `${(clamp((height * .55 - f.top - 240) / run) * run).toFixed(0)}px`);
            }
        }
        // Daylight goes first. Then the lamp is switched on.
        close.style.setProperty("--t", smooth(clamp((now.t - .06) / .5)).toFixed(3));
        close.classList.toggle("lit", now.t > .6);
        frame = moving ? requestAnimationFrame(tick) : 0;
    }

    function onPointer(event) {
        if (event.pointerType !== "mouse" || !wide.matches) return;
        goal.x = (event.clientX / innerWidth - .5) * 2;
        goal.y = (event.clientY / innerHeight - .5) * 2;
        wake();
    }
    function onLeave() { goal.x = goal.y = 0; wake(); }

    // ---- Hero: slip to carrier, carrier into the wall, folder off the shelf --
    const REST = "rotateX(13deg) rotateZ(-1.2deg)";
    const OPEN = "rotateY(-176deg)";
    const carrier = $(".carrier--hero");
    const glint = $(".scene__glint");
    const status = $("#hero-status");
    let run = 0, playing = [], shown = null;

    function play(element, frames, options) {
        const animation = element.animate(frames, { fill: "backwards", easing: OUT, ...options });
        playing.push(animation);
        return animation;
    }
    const middle = (box, x, y) => ({ x: box.left + box.width * x, y: box.top + box.height * y });

    // Keyframes along a curve: nothing thrown by hand moves in a straight line.
    function curve(from, bend, to, frameAt, steps = 14) {
        return Array.from({ length: steps + 1 }, (_, i) => {
            const p = i / steps, q = 1 - p;
            const x = q * q * from.x + 2 * q * p * bend.x + p * p * to.x;
            const y = q * q * from.y + 2 * q * p * bend.y + p * p * to.y;
            return frameAt(x, y, p);
        });
    }

    // Where a folder stands on the shelf, relative to where it comes to rest.
    function shelf(folder) {
        const world = $(".scene__world", hero).getBoundingClientRect();
        const stack = $(".hero__folders").getBoundingClientRect();
        const from = middle(world, .735, .36);
        return { x: from.x - (stack.right - folder.offsetWidth / 2), y: from.y - (stack.top + folder.offsetHeight / 2) };
    }
    const onShelf = (x, y) => `translate3d(${x}px, ${y}px, 0) rotateX(0deg) rotateY(-62deg) rotateZ(0deg) scale(.13)`;

    // The folder on the desk closes and goes back, from wherever it had got to.
    function putBack(folder) {
        const cover = $(".folder__cover", folder);
        const from = getComputedStyle(folder).transform, lid = getComputedStyle(cover).transform;
        const seen = getComputedStyle(folder).opacity;
        return () => {
            const to = shelf(folder);
            folder.classList.add("leaving");
            const shut = play(cover, [{ transform: lid }, { transform: "rotateY(-1deg)" }], { duration: 300, easing: IN_OUT, fill: "both" });
            const gone = play(folder, [
                { transform: from },
                { transform: `translate3d(${to.x * .45}px, ${to.y * .72}px, 0) rotateX(6deg) rotateY(-26deg) rotateZ(1deg) scale(.5)`, offset: .6 },
                { transform: onShelf(to.x, to.y) },
            ], { duration: 460, delay: 110, easing: "cubic-bezier(.5, 0, .75, .4)", fill: "both" });
            // Solid until it is back in its place.
            play(folder, [{ opacity: seen }, { opacity: 0 }], { duration: 70, delay: 500, fill: "both" });
            const end = () => { folder.classList.remove("leaving"); shut.cancel(); };
            gone.finished.then(() => { end(); folder.getAnimations().forEach((animation) => animation.cancel()); }, end);
        };
    }

    async function send(input, announce = true) {
        const mine = ++run;
        const folder = $(`[data-folder="${input.value}"]`);
        const leaving = !calm.matches && wide.matches && shown && shown !== folder ? shown : null;
        // Read where things are before the old animations are dropped.
        leaving?.classList.add("leaving");
        const back = leaving && putBack(leaving);
        playing.forEach((animation) => animation.cancel());
        playing = [];
        $$(".leaving").forEach((other) => other !== leaving && other.classList.remove("leaving"));
        folder.classList.remove("leaving");
        shown = folder;

        const marks = $$("mark", folder);
        const sweep = (delay) => marks.forEach((mark) => play(mark, [{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: 420, delay, easing: IN_OUT }));
        if (!calm.matches && wide.matches) {
            back?.();
            const box = hero.getBoundingClientRect();
            const chip = input.parentElement.getBoundingClientRect();
            const world = $(".scene__world", hero).getBoundingClientRect();
            const half = carrier.offsetWidth / 2, tall = carrier.offsetHeight / 2;
            const at = (point) => ({ x: point.x - box.left - half, y: point.y - box.top - tall });
            // Beside the slip, not on top of its words, then into the mouth of the wall station.
            const from = at({ x: chip.right + half * .55, y: chip.top + chip.height / 2 });
            const to = at(middle(world, .9425, .49));
            const bend = { x: mix(from.x, to.x, .72), y: Math.min(from.y, to.y) - 150 };
            play(carrier, curve(from, bend, to, (x, y, p) => ({
                transform: `translate(${x}px, ${y}px) rotate(${mix(0, -78, smooth(p))}deg) scale(${p < .12 ? mix(.7, 1, p / .12) : mix(1, .3, smooth((p - .12) / .88))})`,
                opacity: p < .1 ? p * 10 : p > .97 ? 0 : 1,
            })), { duration: 620, easing: "cubic-bezier(.45, .05, .45, 1)", fill: "none" });
            play(glint, [{ transform: "translateY(0)", opacity: 0 }, { opacity: 1, offset: .15 }, { opacity: 1, offset: .8 }, { transform: "translateY(-1300%)", opacity: 0 }],
                { duration: 380, delay: 570, easing: "cubic-bezier(.4, 0, .9, .7)", fill: "none" });

            const start = shelf(folder), begin = 560;
            play(folder, curve(start, { x: start.x * .95 - 40, y: start.y * .55 }, { x: 0, y: 0 }, (x, y, p) => ({
                transform: `translate3d(${x}px, ${y}px, 0) rotateX(${mix(0, 13, p)}deg) rotateY(${mix(-62, 0, smooth(clamp(p * 1.25)))}deg) rotateZ(${mix(3.5, -1.2, p)}deg) scale(${mix(.13, 1, p)})`,
                opacity: p === 0 ? 0 : 1,
            })), { duration: 780, delay: begin, easing: LAND });
            // The cover is already opening as the folder lands.
            play($(".folder__cover", folder), [{ transform: "rotateY(0deg)" }, { transform: OPEN }], { duration: 760, delay: begin + 270, easing: "cubic-bezier(.45, 0, .15, 1)" });
            play($(".answer", folder), [{ transform: "translateY(-9px) rotate(-2.5deg)" }, { transform: "none" }], { duration: 520, delay: begin + 640, easing: SETTLE });
            play($(".sheet", folder), [{ transform: "translateY(6px) rotate(.8deg)" }, { transform: "none" }], { duration: 600, delay: begin + 480, easing: SETTLE });
            sweep(begin + 860);
        } else if (!calm.matches) {
            play(folder, [{ opacity: 0, transform: "translateY(18px)" }, { opacity: 1, transform: "none" }], { duration: 420, easing: LAND });
            sweep(260);
        }
        const mineOnly = playing.filter((animation) => !leaving?.contains(animation.effect.target));
        await Promise.allSettled(mineOnly.map((animation) => animation.finished));
        if (announce && mine === run) status.textContent = $(".answer p:nth-child(2)", folder).textContent;
    }
    $$('[name="hero"]').forEach((input) => input.addEventListener("change", () => send(input)));

    // ---- Folders: the sheet comes out under the folder it belongs to ---------
    const row = $(".rack__row");
    const tray = $(".rack__out");
    function placeSheet() {
        const open = $(".tab:has(:checked)");
        const sheet = $(`[data-out="${$("input", open).value}"]`);
        const from = open.getBoundingClientRect(), box = tray.getBoundingClientRect();
        const edge = parseFloat(getComputedStyle(tray).paddingLeft);
        const room = Math.max(0, (box.width - 2 * edge - sheet.offsetWidth) / 2);
        tray.style.setProperty("--at", wide.matches ? `${clamp(from.left + from.width / 2 - box.left - box.width / 2, -room, room).toFixed(0)}px` : "0px");
        return sheet;
    }
    row.addEventListener("change", () => {
        const sheet = placeSheet();
        if (!calm.matches) sheet.animate([{ transform: "translateY(-22px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 480, easing: SETTLE });
    });

    // ---- Results ------------------------------------------------------------
    const drawers = $(".drawers");
    const score = $(".score--now b");
    function read() {
        const card = $('[name="card"]:checked');
        const { now: after, before, q, a } = card.dataset;
        $("#reader-q").textContent = q;
        $("#reader-a").textContent = a;
        $("#reader-v").textContent = `${after === "right" ? "Right" : "Wrong"} now, ${after === before ? "and " : ""}${before} before.`;
        if (!calm.matches) $$(".reader p").forEach((line, i) => line.animate([{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: 220, delay: i * 35, easing: OUT, fill: "backwards" }));
    }
    $$('[name="card"]').forEach((card) => card.addEventListener("change", read));
    // The flip runs across the table like a hand over the cards.
    function setWave() {
        const box = drawers.getBoundingClientRect();
        $$(".card").forEach((card) => {
            const at = card.getBoundingClientRect();
            card.style.setProperty("--wait", `${Math.round((at.left - box.left) * .55 + (at.top - box.top) * .75)}ms`);
        });
    }
    function countUp() {
        const end = Number(score.textContent), start = $(".score--before b").textContent * 1, began = performance.now();
        (function next(time) {
            const p = clamp((time - began) / 1050);
            score.textContent = Math.round(mix(start, end, smooth(p)));
            if (p < 1) requestAnimationFrame(next);
        })(began);
    }

    // ---- Once, when they come into view --------------------------------------
    const seen = new IntersectionObserver((entries) => entries.forEach(({ isIntersecting, target }) => {
        if (!isIntersecting) return;
        seen.unobserve(target);
        target.classList.add("in");
        if (target === row) setTimeout(() => row.classList.add("done"), 1500);
        if (calm.matches) return;
        if (target === drawers) countUp();
        if (target.matches(".exchange")) {
            // Struck, then ringing down.
            $(".bell").animate([0, -10, 8, -6, 4.5, -3, 2, -1, 0].map((r) => ({ transform: `rotate(${r}deg)` })), { duration: 900, delay: 380, easing: "linear" });
        }
    }), { threshold: .15, rootMargin: "0px 0px -8% 0px" });

    function setMotion() {
        root.classList.toggle("motion", !calm.matches);
        if (calm.matches) {
            cancelAnimationFrame(frame);
            frame = 0;
            playing.forEach((animation) => animation.cancel());
            [hero, follow, cabinet, close, ...stops].forEach((element) => element.removeAttribute("style"));
        }
        wake();
    }

    $$(".rack__head > div:first-child, .checker__head, .claim, .results__head, .slips-up__lead, .miss, .cabinet__copy").forEach((element) => element.classList.add("rise"));
    $$(".tab").forEach((tab, i) => tab.style.setProperty("--i", i));
    setMotion();
    setWave();
    // On a phone the row scrolls: start with the open folder in view.
    const open = $(".tab:has(:checked)");
    row.scrollLeft = open.offsetLeft - (row.clientWidth - open.offsetWidth) / 2;
    placeSheet();
    $$(".rise, .exchange, .rack__row, .drawers").forEach((element) => seen.observe(element));
    calm.addEventListener("change", setMotion);
    addEventListener("scroll", wake, { passive: true });
    addEventListener("resize", () => { setWave(); placeSheet(); wake(); });
    hero.addEventListener("pointermove", onPointer, { passive: true });
    hero.addEventListener("pointerleave", onLeave);
    // A reload or a link further down the page shouldn't start the hero.
    shown = $(`[data-folder="${$('[name="hero"]:checked').value}"]`);
    if (scrollY < 80) send($('[name="hero"]:checked'), false);
})();
