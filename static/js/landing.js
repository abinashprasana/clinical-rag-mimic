// The landing page works without this file. It adds movement, and every
// movement ends in the state the page already shows without it.
(() => {
    "use strict";

    const root = document.documentElement;
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const wide = matchMedia("(min-width: 900px)");
    const $ = (selector, within = document) => within.querySelector(selector);
    const $$ = (selector, within = document) => [...within.querySelectorAll(selector)];
    const clamp = (value) => Math.min(1, Math.max(0, value));
    const OUT = "cubic-bezier(.16, 1, .3, 1)";
    const IN_OUT = "cubic-bezier(.65, 0, .35, 1)";

    const hero = $(".hero");
    const follow = $(".follow");
    const stops = $$(".stop");
    const cabinet = $(".cabinet");
    const close = $(".close");

    // ---- Scroll: one read, one write per frame
    let queued = false;
    function onScroll() {
        if (!queued) { queued = true; requestAnimationFrame(paint); }
    }
    function paint() {
        queued = false;
        if (calm.matches) return;
        const height = innerHeight;
        const top = hero.getBoundingClientRect();
        if (top.bottom > 0) hero.style.setProperty("--s", clamp(-top.top / top.height).toFixed(4));

        const f = follow.getBoundingClientRect();
        if (f.top < height && f.bottom > 0) {
            if (getComputedStyle(follow.firstElementChild).position === "sticky") {
                const at = clamp(-f.top / (f.height - height)) * (stops.length - 1);
                // Rest at each stop: ease between whole numbers.
                const whole = Math.floor(at), part = clamp((at - whole - .22) / .56);
                const eased = whole + part * part * (3 - 2 * part);
                follow.style.setProperty("--w", `${(-eased * .46 * innerWidth).toFixed(1)}px`);
                stops.forEach((stop, i) => {
                    const d = Math.max(-1, Math.min(1, i - eased));
                    stop.style.setProperty("--d", d.toFixed(3));
                    stop.style.setProperty("--a", Math.abs(d).toFixed(3));
                });
            } else {
                const run = f.height - 300;
                follow.style.setProperty("--v", `${(clamp((height * .55 - f.top - 240) / run) * run).toFixed(0)}px`);
            }
        }
        const c = cabinet.getBoundingClientRect();
        if (c.top < height && c.bottom > 0) cabinet.style.setProperty("--p", clamp((height - c.top) / (height + c.height)).toFixed(4));

        const e = close.getBoundingClientRect();
        if (e.top < height) {
            const t = clamp((-e.top / (e.height - height) - .08) / .6);
            close.style.setProperty("--t", t.toFixed(3));
            close.style.setProperty("--c", clamp((t - .55) / .35).toFixed(3));
        }
    }

    // ---- Pointer: the room shifts slightly with the mouse
    function onPointer(event) {
        if (calm.matches || event.pointerType !== "mouse" || !wide.matches) return;
        hero.style.setProperty("--x", ((event.clientX / innerWidth - .5) * 2).toFixed(3));
        hero.style.setProperty("--y", ((event.clientY / innerHeight - .5) * 2).toFixed(3));
    }

    // ---- Hero: slip to carrier, carrier up the tube, folder off the shelf
    let run = 0;
    let playing = [];
    const status = $("#hero-status");

    function play(element, frames, options) {
        const animation = element.animate(frames, { fill: "backwards", easing: OUT, ...options });
        playing.push(animation);
        return animation;
    }

    async function send(input, announce = true) {
        const mine = ++run;
        playing.forEach((animation) => animation.cancel());
        playing = [];
        const folder = $(`[data-folder="${input.value}"]`);
        const answer = $(".answer p:nth-child(2)", folder).textContent;
        if (!calm.matches) {
            const cover = $(".folder__cover", folder);
            const marks = $$("mark", folder);
            const slip = $(".answer", folder);
            if (wide.matches) {
                const box = hero.getBoundingClientRect();
                const from = input.parentElement.getBoundingClientRect();
                const world = $(".hero .scene__world").getBoundingClientRect();
                const carrier = $(".carrier--hero");
                // The wall station, where the art has it.
                const x = world.left - box.left + world.width * .9335 - 68, y = world.top - box.top + world.height * .5;
                const sx = from.right - box.left - 100, sy = from.top - box.top;
                play(carrier, [
                    { opacity: 0, transform: `translate(${sx}px, ${sy}px) scale(.8)` },
                    { opacity: 1, transform: `translate(${sx + 40}px, ${sy - 24}px) scale(1)`, offset: .18 },
                    { opacity: 1, transform: `translate(${x}px, ${y}px) rotate(-90deg) scale(.6)`, offset: .74, easing: "cubic-bezier(.6, 0, 1, .6)" },
                    { opacity: 1, transform: `translate(${x}px, -90px) rotate(-90deg) scale(.6)` },
                ], { duration: 900, easing: IN_OUT, fill: "none" });
                play(folder, [
                    { opacity: 0, transform: "translate(-34%, -92%) rotateY(-58deg) scale(.3)" },
                    { opacity: 1, transform: "translate(-52%, -70%) rotateY(-24deg) scale(.5)", offset: .35 },
                    { opacity: 1, transform: "rotateX(13deg) rotateZ(-1.2deg)" },
                ], { duration: 750, delay: 700, easing: IN_OUT });
                play(cover, [{ transform: "rotateY(0deg)" }, { transform: "rotateY(-176deg)" }], { duration: 600, delay: 1420, easing: IN_OUT });
                play(slip, [{ opacity: 0 }, { opacity: 1 }], { duration: 250, delay: 1850 });
                marks.forEach((mark) => play(mark, [{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: 400, delay: 2150 }));
            } else {
                play(folder, [{ opacity: 0, transform: "translateY(24px)" }, { opacity: 1, transform: "none" }], { duration: 350 });
                marks.forEach((mark) => play(mark, [{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: 400, delay: 350 }));
            }
            await Promise.allSettled(playing.map((animation) => animation.finished));
        }
        if (announce && mine === run) status.textContent = answer;
    }
    $$('[name="hero"]').forEach((input) => input.addEventListener("change", () => send(input)));

    // ---- Results: the picked card
    function read() {
        const card = $('[name="card"]:checked');
        if (!card) return;
        $("#reader-q").textContent = card.dataset.q;
        $("#reader-a").textContent = card.dataset.a;
        const { now, before } = card.dataset;
        $("#reader-v").textContent = now === before ? `${now === "right" ? "Right" : "Wrong"} now, and ${before} before.` : `${now === "right" ? "Right" : "Wrong"} now, ${before} before.`;
    }
    // One group of 40 needs one tab stop, so the cards share a name.
    $$('[name="card"]').forEach((card) => card.addEventListener("change", read));

    // ---- Once, when they come into view
    const seen = new IntersectionObserver((entries) => entries.forEach(({ isIntersecting, target }) => {
        if (!isIntersecting) return;
        seen.unobserve(target);
        target.classList.add("in");
        if (target.matches(".rack__row")) setTimeout(() => target.classList.add("done"), 1400);
        if (target.matches(".bell") && !calm.matches) {
            target.animate([0, -9, 8, -6, 4, -2, 0].map((r) => ({ rotate: `${r}deg` })), { duration: 600, delay: 250 });
        }
    }), { threshold: .3 });

    function setMotion() {
        root.classList.toggle("motion", !calm.matches);
        if (calm.matches) {
            playing.forEach((animation) => animation.cancel());
            [hero, follow, cabinet, close, ...stops].forEach((element) => element.removeAttribute("style"));
        }
        onScroll();
    }

    $$(".exchange, .checker__head, .claim, .results__head, .misses, .cabinet__copy").forEach((element) => element.classList.add("rise"));
    setMotion();
    // On a phone the row scrolls: start with the open folder in view.
    const row = $(".rack__row"), open = $(".tab:has(:checked)");
    row.scrollLeft = open.offsetLeft - (row.clientWidth - open.offsetWidth) / 2;
    $$(".rise, .rack__row, .bell, .drawers").forEach((element) => seen.observe(element));
    calm.addEventListener("change", setMotion);
    addEventListener("scroll", onScroll, { passive: true });
    addEventListener("resize", onScroll);
    hero.addEventListener("pointermove", onPointer, { passive: true });
    // A reload or a link further down the page shouldn't start the hero.
    if (scrollY < 80) send($('[name="hero"]:checked'), false);
})();
