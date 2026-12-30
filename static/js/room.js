// The records room. Everything from a note or an answer goes in as text,
// never as HTML.
(() => {
    "use strict";

    const $ = (id) => document.getElementById(id);
    const isPublic = document.body.dataset.public === "true";
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    const phone = matchMedia("(max-width: 759px)");
    const wideDesk = matchMedia("(min-width: 1181px)");
    const { clamp, mix, spring, curve, OUT, IN_OUT } = window.motion;
    const SETTLE = spring(.22);
    const SLOW_AFTER = 15000;

    const folders = new Map();     // fabricated folders by id; empty with real notes
    const notes = new Map();       // notes already fetched
    let real = false;              // real notes: opened by number, never listed
    let open = null;               // id of the open folder
    let shown = null;              // the answer whose lines are marked
    let waiting = null;            // AbortController of the question under way
    let thread = newThread();
    let asked = new Set();
    let opening = 0;
    let started = false;           // the first folder is already on the desk

    function newThread() {
        if (crypto.randomUUID) return crypto.randomUUID();
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        bytes[6] = bytes[6] & 15 | 64;
        bytes[8] = bytes[8] & 63 | 128;
        const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
        return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
    }
    function make(tag, className, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined) element.textContent = text;
        return element;
    }
    function button(className, text, action) {
        const element = make("button", className, text);
        element.type = "button";
        element.addEventListener("click", action);
        return element;
    }
    const say = (text) => { $("status").textContent = ""; requestAnimationFrame(() => { $("status").textContent = text; }); };
    const lower = (label) => label[1] === label[1].toUpperCase() ? label : label.toLowerCase();
    function who(id) {
        const folder = folders.get(id);
        return folder ? `${folder.age} year old, ${lower(folder.label)}` : `Admission ${id}`;
    }

    // ---- Which part is in front, on a phone
    function show(view) {
        $("desk").dataset.view = view;
        document.querySelectorAll(".views button").forEach((tab) => {
            if (tab.dataset.to === view) tab.setAttribute("aria-current", "true");
            else tab.removeAttribute("aria-current");
        });
    }
    document.querySelectorAll(".views button").forEach((tab) => tab.addEventListener("click", () => { show(tab.dataset.to); if (tab.dataset.to === "note") findLine(); }));

    // ---- Folders
    function pick(id, age, label) {
        const row = make("label", id ? "pick" : "pick pick--any");
        const input = make("input");
        input.type = "radio";
        input.name = "folder";
        input.value = id;
        const face = make("span");
        if (age) face.append(make("b", null, age));
        face.append(label);
        row.append(input, face);
        input.addEventListener("change", () => {
            shown = null;
            openFolder(id || null, { record: true }).catch(() => {});
        });
        // On a phone, a tap means "take me to it". Arrow keys only choose.
        row.addEventListener("click", (event) => { if (event.detail && phone.matches) show(id ? "note" : "ask"); });
        return row;
    }

    async function loadNote(id) {
        if (!notes.has(id)) {
            const response = await fetch(`/notes/${encodeURIComponent(id)}`);
            if (!response.ok) throw new Error(response.status === 404 ? "none" : "failed");
            notes.set(id, await response.json());
        }
        return notes.get(id);
    }

    // Opens a folder, or none. answer: the reply whose lines to mark.
    async function openFolder(id, { record = false, answer = null, sentence = null } = {}) {
        const mine = ++opening;
        const before = open, changed = id !== open;
        let note = null;
        if (id) {
            try { note = await loadNote(id); }
            catch (error) {
                if (mine === opening) {
                    // The drawer must never point at a patient whose note isn't the one on the desk.
                    const still = document.querySelector(`[name="folder"][value="${open || ""}"]`);
                    if (still) still.checked = true;
                    const words = real ? "That folder couldn't be opened." : `The ${who(id)} folder couldn't be opened. Try it again.`;
                    if (!real) {
                        $("no-line").textContent = words;
                        $("no-line").hidden = false;
                        $("paper").scrollTop = 0;
                    }
                    say(words);
                }
                throw error;
            }
            if (mine !== opening) return;
        }
        open = id;
        const choice = document.querySelector(`[name="folder"][value="${id || ""}"]`);
        if (choice) {
            choice.checked = true;
            if (changed) reveal(choice.parentElement, $("folders"));
        }
        // Real admission numbers stay out of the address and the history.
        if (record && changed && !real) history.pushState(null, "", id ? `/room?folder=${id}` : "/room");
        $("note-title").textContent = id ? who(id) : "No folder open";
        $("empty").hidden = Boolean(id);
        $("question-label").textContent = id ? `Ask about: ${lower(who(id))}` : "Ask about anyone. Say who you mean";
        document.querySelector(".talk__title").textContent = id ? "Ask this folder something." : "Ask about any patient.";
        drawNote(note, answer, sentence);
        drawSuggestions(note);
        if (changed && started) fetchFolder(before);
        if (answer) drawMarks(changed && started ? 330 : 0);
    }

    // ---- Movement. It never holds anything up: the page is already in its
    // new state, and any new action cuts the old movement short.
    const drop = (...elements) => elements.forEach((element) => element.getAnimations().forEach((animation) => animation.cancel()));
    const between = (from, to) => ({
        x: from.left - to.left, y: from.top + from.height / 2 - to.top - to.height / 2, sx: from.width / to.width, sy: from.height / to.height,
    });

    // The closed folder slides out of the drawer and opens. The one that was
    // on the desk goes back to its place.
    function fetchFolder(before, arriving = false) {
        const cover = $("cover"), away = $("put-away"), body = document.querySelector(".folder__body"), tab = document.querySelector(".folder__tab");
        drop(cover, away, body, tab);
        if (calm.matches || !cover.offsetParent) return;
        const slot = (id) => document.querySelector(`[name="folder"][value="${id}"]`)?.parentElement.getBoundingClientRect();
        const place = cover.getBoundingClientRect(), from = open && slot(open), back = before && slot(before);
        const inSlot = (box) => {
            const d = between(box, place);
            return `perspective(2600px) translate3d(${d.x}px, ${d.y}px, 0) rotateZ(-2deg) scale(${d.sx}, ${d.sy})`;
        };
        if (back) away.animate([
            { visibility: "visible", transform: "perspective(2600px) translate3d(0, 0, 0) rotateZ(0deg) scale(1, 1)" },
            { visibility: "visible", transform: inSlot(back) },
        ], { duration: 240, easing: "cubic-bezier(.5, 0, .8, .5)" });
        if (!open) return;
        const start = arriving ? "perspective(2600px) translate3d(0, 115%, 0) rotateZ(5deg) scale(1, 1)"
            : from ? inSlot(from) : "perspective(2600px) translate3d(-40%, 0, 0) rotateZ(-2deg) scale(.6, .6)";
        const travel = arriving ? 480 : 230, turn = arriving ? 420 : 260, wait = arriving ? 150 : back ? 60 : 0;
        const total = wait + travel + turn, landed = (wait + travel) / total;
        cover.animate([
            { visibility: "visible", transform: start, easing: OUT },
            { visibility: "visible", transform: start, offset: wait / total, easing: OUT },
            { visibility: "visible", transform: "perspective(2600px) translate3d(0, 0, 0) rotateZ(0deg) scale(1, 1) rotateY(0deg)", offset: landed, easing: "cubic-bezier(.45, 0, .4, 1)" },
            { visibility: "visible", transform: "perspective(2600px) translate3d(0, 0, 0) rotateZ(0deg) scale(1, 1) rotateY(-102deg)" },
        ], { duration: total });
        [body, tab].forEach((part) => part.animate([{ opacity: 0 }, { opacity: 0, offset: landed - .02 }, { opacity: 1, offset: landed }, { opacity: 1 }], { duration: total }));
        $("pencil").animate([{ opacity: 0 }, { opacity: 0, offset: landed }, { opacity: 1 }], { duration: total });
    }

    // The note glides to its line, so where the line is now isn't where it will be.
    let stillToScroll = 0;

    // The yellow pencil draws along the marked words, then lies down again.
    function drawMarks(delay = 0) {
        const marks = [...document.querySelectorAll("#note mark[data-current]")], pencil = $("pencil");
        drop(pencil);
        if (calm.matches || !marks.length) return;
        const shift = stillToScroll;
        stillToScroll = 0;
        if (Math.abs(shift) > 40) delay = Math.max(delay, 220);
        const lines = [...marks[0].getClientRects()].map((line) => ({ left: line.left, right: line.right, width: line.width, height: line.height, top: line.top - shift, bottom: line.bottom - shift }));
        const length = lines.reduce((sum, line) => sum + line.width, 0) || 1;
        const stroke = clamp(length * .75, 280, 700), reach = 200;
        marks.forEach((mark) => mark.animate([{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: stroke, delay: delay + reach, easing: "linear", fill: "backwards" }));
        const rest = pencil.getBoundingClientRect(), view = $("paper").getBoundingClientRect();
        if (!rest.width || lines[0].top > view.bottom || lines[0].bottom < view.top) return;
        // The picture's tip is at its left end, and it is held at an angle.
        const total = reach + stroke + 260, hold = -52;
        const at = (x, y) => `translate(${x - rest.left}px, ${y - rest.top - rest.height / 2}px) rotate(${hold}deg)`;
        const frames = [{ transform: "none", transformOrigin: "2% 50%", easing: IN_OUT }];
        let done = 0;
        lines.forEach((line) => {
            const y = line.top + line.height * .62;
            frames.push({ transform: at(line.left, y), transformOrigin: "2% 50%", offset: (reach + done * stroke + .01) / total });
            done += line.width / length;
            frames.push({ transform: at(line.right, y), transformOrigin: "2% 50%", offset: (reach + done * stroke) / total });
        });
        frames.at(-1).easing = OUT;
        frames.push({ transform: "none", transformOrigin: "2% 50%" });
        pencil.animate(frames, { duration: total, delay }).id = "draw";
    }

    // The slip is rolled into the carrier and goes up the tube.
    function sendSlip() {
        const tube = $("tube"), carrier = $("carrier");
        $("pane-ask").classList.add("is-waiting");
        drop(carrier, ...tube.querySelectorAll("img"));
        if (calm.matches || !wideDesk.matches) return;
        const pane = $("pane-ask").getBoundingClientRect(), box = $("question").getBoundingClientRect(), mouth = tube.getBoundingClientRect();
        const width = carrier.offsetWidth, height = carrier.offsetHeight;
        const from = { x: box.left - pane.left + box.width / 2 - width / 2, y: box.top - pane.top + box.height / 2 - height / 2 };
        const to = { x: mouth.left - pane.left + mouth.width / 2 - width / 2, y: mouth.bottom - pane.top - height / 2 - 14 };
        carrier.animate(curve(from, { x: to.x, y: mix(from.y, to.y, .15) }, to, (x, y, p) => ({
            visibility: "visible", opacity: p < .06 ? 0 : p > .96 ? 0 : 1,
            transform: `translate(${x}px, ${y}px) rotate(${mix(0, -90, clamp(p * 1.3))}deg) scale(${p < .15 ? mix(.6, 1, p / .15) : mix(1, .7, (p - .15) / .85)})`,
        })), { duration: 430, easing: "cubic-bezier(.4, 0, .5, 1)" });
        tube.querySelector(".tube__glass img").animate([{ transform: "translateX(-9rem)" }, { transform: "none" }], { duration: 260, delay: 390, easing: OUT, fill: "backwards" });
    }

    // The reply comes down and unrolls.
    function unroll(reply) {
        $("pane-ask").classList.remove("is-waiting");
        if (calm.matches) return;
        const height = reply.offsetHeight, time = clamp(180 + height * .7, 260, 460);
        const roll = make("div", "reply__roll");
        reply.append(roll);
        roll.animate([{ transform: `translateY(${18 - height}px)`, opacity: 1 }, { transform: "none", opacity: 1, offset: .9 }, { transform: "none", opacity: 0 }], { duration: time, easing: OUT }).finished.finally(() => roll.remove());
        reply.animate([{ clipPath: `inset(-20px -20px ${height - 18}px -20px)` }, { clipPath: "inset(-20px -20px -30px -20px)" }], { duration: time, easing: OUT });
    }

    function ring() {
        if (calm.matches) return;
        document.querySelectorAll("#bell img").forEach((bell) => bell.animate(
            [0, -11, 9, -7, 5, -3, 1.5, 0].map((r) => ({ transform: `rotate(${r}deg) scale(${1 + Math.abs(r) / 160})` })), { duration: 800, easing: "linear" }));
    }

    // The light on the desk shifts a little with the mouse.
    $("desk").addEventListener("pointermove", (event) => {
        if (event.pointerType !== "mouse" || calm.matches) return;
        $("desk").style.setProperty("--x", (event.clientX / innerWidth * 2 - 1).toFixed(2));
        $("desk").style.setProperty("--y", (event.clientY / innerHeight * 2 - 1).toFixed(2));
    }, { passive: true });

    // ---- The note
    // text cut at the marks: positions are in the passage, offset is where the
    // section's own text starts in it.
    function marked(section, marks, currentMarks) {
        const pieces = [];
        let at = 0;
        marks.filter((mark) => mark.chunk_idx === section.chunk_idx).sort((a, b) => a.start - b.start).forEach((mark) => {
            const start = Math.max(at, mark.start - section.offset), end = mark.end - section.offset;
            if (end <= start) return;
            const line = make("mark", null, section.text.slice(start, end));
            if (currentMarks.includes(mark)) line.dataset.current = "true";
            pieces.push(section.text.slice(at, start), line);
            at = end;
        });
        pieces.push(section.text.slice(at));
        return pieces;
    }

    function drawNote(note, answer, sentence) {
        const body = $("note"), jump = $("jump"), hint = $("no-line");
        const top = answer || !note ? null : 0;
        body.replaceChildren();
        jump.replaceChildren();
        jump.hidden = !note;
        hint.hidden = true;
        document.querySelectorAll(".reply.is-shown").forEach((reply) => reply.classList.remove("is-shown"));
        document.querySelectorAll(".said[aria-current]").forEach((link) => link.removeAttribute("aria-current"));
        shown = answer;
        if (!note) return;

        const marks = answer ? answer.evidence.flatMap((e) => e.marks) : [];
        const current = sentence === null ? marks : answer.evidence[sentence].marks;
        const passages = answer ? (sentence === null
            ? [...answer.quoted, ...(marks.length ? [] : answer.evidence.map((e) => e.passage))]
            : [answer.evidence[sentence].passage]).filter((index) => index !== null) : [];
        note.sections.forEach((section, i) => {
            const part = make("section", passages.includes(section.chunk_idx) ? "part is-passage" : "part");
            part.id = `part-${i}`;
            const heading = make("h3", null, section.section || "Note");
            heading.id = `part-${i}-title`;
            part.setAttribute("aria-labelledby", heading.id);
            const text = make("p", "note");
            text.append(...marked(section, marks, current));
            part.append(heading, text);
            body.append(part);
            const link = make("a", null, section.section || `Part ${i + 1}`);
            link.href = `#part-${i}`;
            link.addEventListener("click", (event) => {
                event.preventDefault();
                bringUp(heading);
            });
            jump.append(link);
        });
        if (answer) {
            answer.element.classList.add("is-shown");
            if (sentence !== null) answer.links[sentence]?.setAttribute("aria-current", "true");
            else if (marks.length) answer.links.forEach((link) => link?.setAttribute("aria-current", "true"));
            if (passages.length && !answer.quoted.length) {
                hint.textContent = "No single line says this. The closest part of the note is outlined.";
                hint.hidden = false;
            }
        }
        const target = markedLine();
        if (!target) onLine = null;
        if (target) bringUp(target);
        else if (top === 0) $("paper").scrollTo({ top: 0, behavior: "instant" });
        followSections();
    }

    // Scrolls only the given box, never the page around it.
    function reveal(element, box) {
        const at = element.getBoundingClientRect(), frame = box.getBoundingClientRect();
        if (!frame.height) return;
        if (box.scrollWidth > box.clientWidth) box.scrollLeft += at.left - frame.left - (frame.width - at.width) / 2;
        if (at.top < frame.top || at.bottom > frame.bottom) box.scrollTop += at.top - frame.top;
    }

    // The section's heading at the top, unless its line would then be out of sight.
    function bringUp(target) {
        const paper = $("paper"), part = target.closest(".part");
        if (!paper.clientHeight) return;
        onLine = part;
        // In a very short window the page scrolls and the paper doesn't.
        if (getComputedStyle(paper).overflowY === "visible") {
            if (!phone.matches || $("desk").dataset.view === "note") target.scrollIntoView({ block: "center" });
            return;
        }
        const top = part.offsetTop - 16;
        const deep = target.getBoundingClientRect().bottom - part.getBoundingClientRect().top;
        const to = clamp(deep > paper.clientHeight * .75 ? top + deep - paper.clientHeight * .5 : top, 0, paper.scrollHeight - paper.clientHeight);
        stillToScroll = to - paper.scrollTop;
        paper.scrollTop = to;
    }
    const markedLine = () => document.querySelector("#note mark[data-current]") || document.querySelector("#note .is-passage");
    function findLine() {
        const line = shown && markedLine();
        if (line) bringUp(line);
    }
    let resized = 0;
    addEventListener("resize", () => { clearTimeout(resized); resized = setTimeout(findLine, 150); });

    // For a reply that isn't from the note: what was marked belongs to an older one.
    function clearMarks() {
        shown = null;
        $("no-line").hidden = true;
        document.querySelectorAll("#note mark").forEach((mark) => mark.replaceWith(mark.textContent));
        document.querySelectorAll(".part.is-passage").forEach((part) => part.classList.remove("is-passage"));
        document.querySelectorAll(".reply.is-shown").forEach((reply) => reply.classList.remove("is-shown"));
        document.querySelectorAll(".said[aria-current]").forEach((link) => link.removeAttribute("aria-current"));
    }

    let sectionWatch = null, onLine = null;
    ["wheel", "touchmove", "keydown", "pointerdown"].forEach((kind) => $("paper").addEventListener(kind, () => { onLine = null; }, { passive: true }));
    function followSections() {
        sectionWatch?.disconnect();
        const links = [...$("jump").children], seen = new Set();
        sectionWatch = new IntersectionObserver((entries) => {
            entries.forEach((entry) => seen[entry.isIntersecting ? "add" : "delete"](entry.target.id));
            const first = links.findIndex((_, i) => onLine?.isConnected ? onLine.id === `part-${i}` : seen.has(`part-${i}`));
            links.forEach((link, i) => {
                if (i === first) link.setAttribute("aria-current", "true");
                else link.removeAttribute("aria-current");
            });
            const link = links[first];
            if (link) $("jump").scrollLeft = link.offsetLeft - $("jump").offsetLeft - 60;
        }, { root: $("paper"), rootMargin: "0px 0px -65% 0px" });
        document.querySelectorAll(".part").forEach((part) => sectionWatch.observe(part));
    }

    // ---- Suggested questions
    function drawSuggestions(note) {
        const box = $("suggest");
        const left = (note?.suggested || []).filter((question) => !asked.has(`${note.note_id} ${question}`));
        box.replaceChildren(...left.map((question) => button(null, question, () => {
            ask(question);
            // The button is gone now; carry on from the question box.
            if (!phone.matches) $("question").focus();
        })));
        box.hidden = !left.length;
    }

    // ---- Answers
    function sentences(answer, box) {
        let at = 0;
        const text = answer.text;
        answer.links = answer.evidence.map((e, i) => {
            box.append(text.slice(at, e.start));
            at = e.end;
            if (!e.marks.length && e.passage === null) {
                box.append(text.slice(e.start, e.end));
                return null;
            }
            const link = make("a", e.marks.length ? "said" : "said said--passage", text.slice(e.start, e.end));
            link.href = "#pane-note";
            link.addEventListener("click", (event) => { event.preventDefault(); showAnswer(answer, i); });
            box.append(link);
            return link;
        });
        box.append(text.slice(at));
    }

    async function showAnswer(answer, sentence = null, move = true) {
        try { await openFolder(answer.noteId, { record: true, answer, sentence }); } catch { return; }
        if (move && phone.matches) {
            show("note");
            findLine();
        }
        if (move) say("The line is highlighted in the note.");
    }

    const sectionOf = (answer, index) => {
        const passage = answer.citations.find((c) => c.chunk_idx === index);
        const header = passage && /^\[([^\]]+)\]\s*/.exec(passage.chunk_text);
        return { name: header ? header[1] : "the note", text: passage ? passage.chunk_text.slice(header ? header[0].length : 0) : "" };
    };

    function sourceLink(answer, indexes) {
        const names = [...new Set(indexes.map((index) => sectionOf(answer, index).name))];
        const line = make("p", "reply__from");
        const link = make("a", null, `Show it in ${names.join(" and ")}`);
        link.href = "#pane-note";
        link.addEventListener("click", (event) => { event.preventDefault(); showAnswer(answer); });
        line.append(link);
        return line;
    }

    function checkDetails(answer) {
        const box = make("details");
        const read = [...new Set(answer.citations.map((c) => sectionOf(answer, c.chunk_idx).name))];
        box.append(make("summary", null, "What was checked"),
            make("p", null, `Numbers, drug names and every "no" in the answer were compared with ${read.length} sections of this note: ${read.join(", ")}.`),
            make("p", null, "That catches some mistakes and misses others. The highlighted line is the thing to trust."));
        return box;
    }

    // For readers who don't use these words at work. The answer itself stays as written.
    function plainly(text) {
        const words = plainWords(text);
        if (!words.length) return [];
        const box = make("dl", "plain");
        box.append(make("dt", "plain__head", "In plain words"));
        words.forEach(([word, means]) => {
            const line = make("dd");
            line.append(make("b", null, word), `: ${means}`);
            box.append(line);
        });
        return [box];
    }

    function chooser(answer, question) {
        const listed = answer.choices.length ? answer.choices : [...folders.keys()];
        const ids = answer.askedIn && !listed.includes(answer.askedIn) ? [...listed, answer.askedIn] : listed;
        const box = make("div", "choices");
        ids.forEach((id) => {
            const folder = folders.get(id);
            const choice = button("choice", folder ? undefined : `Admission ${id}`, () => {
                openFolder(id, { record: true }).then(() => ask(question, { confirmed: true }), () => {});
                $("question").focus();
            });
            if (folder) choice.append(make("b", null, folder.age), folder.label);
            box.append(choice);
        });
        return box;
    }

    function labelCard(label) {
        const box = make("div", "label");
        const tidy = (text) => typeof text === "string" && text.replace(/\[[^\]]{1,160}\]/g, " ").replace(/\s+/g, " ").trim() || "The label doesn't say.";
        box.append(make("p", "reply__head", `Drug label: ${label.matched_brand_name || label.matched_generic_name || label.drug_name}`),
            make("p", null, "This is the official label. It isn't from any patient's note."));
        [["Dosage and administration", label.dosage_and_administration], ["Contraindications", label.contraindications], ["Warnings", label.warnings]]
            .forEach(([title, text]) => box.append(make("h4", null, title), make("p", null, tidy(text))));
        try {
            const url = new URL(label.label_url);
            if (url.protocol === "https:" && url.hostname === "labels.fda.gov") {
                const link = make("a", null, "Open the label at the FDA");
                link.href = url.href;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                box.append(link);
            }
        } catch { /* no usable address, no link */ }
        return box;
    }

    // Fills one reply and returns the sentence a screen reader should hear.
    function drawReply(reply, answer, question, quietly = false) {
        const text = make("p", "reply__text");
        if (answer.kind === "which") {
            const bell = make("img");
            Object.assign(bell, { src: "/static/room/bell.webp", alt: "", width: 48, height: 45 });
            const box = make("div", "which"), side = make("div", "reply__side");
            text.textContent = answer.text;
            side.append(text, chooser(answer, question));
            box.append(bell, side);
            reply.append(box);
            if (!quietly) ring();
            return answer.text;
        }
        if (answer.kind === "label") {
            reply.append(labelCard(answer.label));
            return "Here is the drug label.";
        }
        if (answer.kind === "quote") {
            const head = answer.degraded ? "The writing service is busy, so there's no written answer." : "I couldn't confirm a written answer.";
            reply.append(make("p", "reply__head", head), make("p", null, "This is the closest part of the note, word for word. It may not answer the question."));
            answer.quoted.forEach((index) => {
                const part = sectionOf(answer, index), box = make("blockquote", "quote");
                box.append(make("p", "sheet__section", part.name), make("p", "note", part.text));
                reply.append(box);
            });
            reply.append(...plainly(answer.quoted.map((index) => sectionOf(answer, index).text).join(" ")), sourceLink(answer, answer.quoted));
            return `${head} The closest part of the note is shown.`;
        }
        if (answer.kind === "missing") {
            reply.append(make("p", "reply__head", "That isn't in this folder."),
                make("p", null, /^I cannot find this information in the provided notes\.?$/.test(answer.text)
                    ? "I looked through the note and didn't find it." : answer.text));
            return "That isn't in this folder.";
        }
        sentences(answer, text);
        reply.append(text, ...plainly(answer.text));
        const found = answer.evidence.flatMap((e) => e.marks.length ? e.marks.map((m) => m.chunk_idx) : e.passage === null ? [] : [e.passage]);
        if (found.length) reply.append(sourceLink(answer, found));
        if (answer.kind === "answer" && answer.citations.length) reply.append(checkDetails(answer));
        return answer.text;
    }

    // ---- Asking
    function busy(on) {
        $("send").hidden = on;
        $("stop").hidden = !on;
        $("pane-ask").setAttribute("aria-busy", String(on));
    }

    const TROUBLE = {
        network: ["The connection dropped.", "Check your internet and try again."],
        failed: ["Something went wrong on this side.", "Nothing is wrong with your question. Try it again."],
        stopped: ["Stopped.", ""],
    };

    const toAnswer = (data, askedIn, element) => ({
        kind: data.kind, text: data.answer || "", evidence: data.evidence || [], quoted: data.quoted || [], choices: data.choices || [],
        citations: data.citations || [], label: data.fda_result, degraded: data.degraded, noteId: data.note_id && String(data.note_id),
        askedIn, element, links: [],
    });
    function makeSlip(question, folder) {
        const slip = make("p", "turn__q");
        if (folder) slip.append(make("small", null, who(folder)));
        slip.append(question);
        return slip;
    }

    // The talk is kept for this tab, so a look at the test results doesn't
    // lose it. Never with real notes: nothing from them is stored.
    let talked = [];
    function keep(question, askedIn, data) {
        if (real) return;
        talked = [...talked, { question, askedIn, data }].slice(-30);
        try { sessionStorage.setItem("talk", JSON.stringify({ thread, talked })); } catch { /* no storage: it just isn't kept */ }
    }
    function bringBack() {
        let saved = null;
        try { saved = JSON.parse(sessionStorage.getItem("talk")); } catch { /* nothing usable */ }
        if (!saved?.talked?.length) return;
        ({ thread, talked } = saved);
        talked.forEach(({ question, askedIn, data }) => {
            const turn = make("li", "turn"), reply = make("div", "reply");
            drawReply(reply, toAnswer(data, askedIn, reply), question, true);
            turn.append(makeSlip(question, askedIn || (data.note_id && String(data.note_id))), reply);
            $("turns").append(turn);
            if (askedIn) asked.add(`${askedIn} ${question}`);
        });
        $("first").hidden = true;
        $("talk").scrollTop = $("talk").scrollHeight;
    }

    async function ask(raw, { confirmed = false } = {}) {
        const question = raw.trim();
        if (!question || waiting) return;
        const askedIn = open;
        waiting = new AbortController();
        const mine = waiting;
        busy(true);
        $("first").hidden = true;
        if (askedIn) asked.add(`${askedIn} ${question}`);
        drawSuggestions(notes.get(askedIn));

        const turn = make("li", "turn");
        const slip = makeSlip(question, askedIn);
        const wait = make("div", "wait");
        const tube = make("div", "wait__tube"), capsule = make("img");
        Object.assign(capsule, { src: "/static/room/carrier.webp", alt: "" });
        tube.setAttribute("aria-hidden", "true");
        tube.append(capsule);
        const waitText = make("p", null, isPublic ? "Reading the note…" : "Reading the note on this computer…");
        wait.append(tube, waitText);
        turn.append(slip, wait);
        $("turns").append(turn);
        toEnd(turn);
        sendSlip();
        say("Reading the note.");
        const slow = setTimeout(() => { waitText.textContent = "Still working on it…"; say("Still working on it."); }, SLOW_AFTER);

        const reply = make("div", "reply");
        let heard;
        try {
            const body = { question, thread_id: thread };
            if (askedIn) body.note_id = askedIn;
            if (askedIn && confirmed) body.confirmed = true;
            const response = await fetch("/ask", {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: mine.signal,
            }).catch((error) => { throw error.name === "AbortError" ? error : Object.assign(error, { kind: "network" }); });
            const data = await response.json().catch(() => null);
            if (response.status === 429) {
                // Vercel's own block doesn't say how long is left; its window is ten minutes.
                const minutes = Math.max(1, Math.ceil(Number(response.headers.get("Retry-After") || 600) / 60));
                throw Object.assign(new Error(), { words: ["That's a lot of questions at once.", `Try again in ${minutes === 1 ? "a minute" : `${minutes} minutes`}.`] });
            }
            if (!response.ok || !data) throw Object.assign(new Error(), { kind: "failed" });
            const answer = toAnswer(data, askedIn, reply);
            keep(question, askedIn, data);
            heard = drawReply(reply, answer, question);
            wait.replaceWith(reply);
            unroll(reply);
            // Bring its lines up beside it, unless another folder was opened meanwhile.
            if (answer.noteId && (open === askedIn || open === answer.noteId)) await showAnswer(answer, null, false);
            else if (!answer.noteId) clearMarks();
            if (!askedIn && answer.noteId) slip.prepend(make("small", null, who(answer.noteId)));
        } catch (error) {
            const [head, more] = error.words || TROUBLE[error.name === "AbortError" ? "stopped" : error.kind || "failed"];
            heard = `${head} ${more}`;
            if (error.name !== "AbortError") reply.classList.add("reply--error");
            reply.append(make("p", "reply__head", head));
            if (more) reply.append(make("p", null, more));
            reply.append(button("again", "Ask it again", () => {
                if (waiting) return;
                turn.remove();
                const again = () => ask(question, { confirmed });
                if (open === askedIn) again(); else openFolder(askedIn, { record: true }).then(again, () => {});
                $("question").focus();
            }));
            wait.replaceWith(reply);
            unroll(reply);
        } finally {
            clearTimeout(slow);
            if (waiting === mine) {
                waiting = null;
                busy(false);
            }
        }
        if (!turn.isConnected) return;   // started over meanwhile
        toEnd(turn);
        say(heard);
    }

    // The newest question at the top of the view when its answer is long.
    function toEnd(turn) {
        const talk = $("talk");
        const top = turn.offsetTop - talk.offsetTop - 16;
        talk.scrollTo({ top, behavior: calm.matches ? "instant" : "smooth" });
    }

    $("composer").addEventListener("submit", (event) => {
        event.preventDefault();
        const box = $("question");
        if (waiting) return;
        if (!box.value.trim()) { box.focus(); return; }
        ask(box.value);
        box.value = "";
        grow();
    });
    $("question").addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            $("composer").requestSubmit();
        }
    });
    function grow() {
        const box = $("question");
        if (CSS.supports("field-sizing", "content")) return;
        box.style.height = "auto";
        box.style.height = `${box.scrollHeight + 4}px`;
    }
    $("question").addEventListener("input", grow);
    $("stop").addEventListener("click", () => { waiting?.abort(); $("question").focus(); });

    $("start-over").addEventListener("click", () => {
        waiting?.abort();
        thread = newThread();
        asked = new Set();
        talked = [];
        try { sessionStorage.removeItem("talk"); } catch { /* nothing was kept */ }
        $("turns").replaceChildren();
        $("first").hidden = false;
        shown = null;
        drawNote(notes.get(open), null, null);
        drawSuggestions(notes.get(open));
        $("question").value = "";
        $("question").focus();
        say("Started over.");
    });

    $("find").addEventListener("submit", async (event) => {
        event.preventDefault();
        const id = $("admission").value.trim();
        const status = $("find-status");
        status.textContent = "";
        if (!/^\d+$/.test(id)) { status.textContent = "Admission numbers only have digits."; return; }
        try {
            await openFolder(id);
            if (phone.matches) show("note");
        } catch (error) {
            status.textContent = error.message === "none" ? "There is no folder with that number." : "That folder couldn't be opened. Try again.";
        }
    });

    // ---- Start
    const fromAddress = () => {
        const id = new URLSearchParams(location.search).get("folder");
        return folders.has(id) ? id : null;
    };
    addEventListener("popstate", () => { if (!real) openFolder(fromAddress()).catch(() => {}); });

    (async () => {
        try {
            const response = await fetch("/notes");
            if (!response.ok) throw new Error("failed");
            const listed = await response.json();
            real = listed.by_id_only;
            listed.folders.forEach((folder) => folders.set(folder.note_id, folder));
        } catch {
            $("folders").append(make("p", "rack__small", "The folders didn't load. Reload the page to try again."));
            await openFolder(null);
            return;
        }
        if (real) {
            $("find").hidden = false;
            await openFolder(null);
            return;
        }
        $("made-up").hidden = false;
        folders.forEach((folder) => $("folders").append(pick(folder.note_id, folder.age, folder.label)));
        $("folders").append(pick("", null, "Any folder"));
        bringBack();
        const wanted = new URLSearchParams(location.search).has("folder") ? fromAddress() : [...folders.keys()][0];
        await openFolder(wanted).catch(() => {});
        started = true;
        // Sitting down, once a visit: the folder is laid in front of you.
        let seated = true;
        try { seated = sessionStorage.getItem("seated"); sessionStorage.setItem("seated", "1"); } catch { /* no storage, no entrance */ }
        if (!seated && open) fetchFolder(null, true);
    })();
})();
