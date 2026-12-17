// study 1 task page: what people learn about their own taste from seeing rooms
//
// flow: consent -> enter id -> welcome -> slider tutorial -> options tutorial + quiz -> three tasks (4 rounds each, random order) -> save -> thank you
// (CONFIG.onePart = true instead gives each participant one task, 8 rounds)
// at the end, participants download their answers; the file holds the id they entered
//   task 1 (single rooms)  read a room, rate -> see it, rate again -> rate 3 similar rooms from text
//   task 2 (comparisons)   see a room, rate -> read 1 or 2 other rooms, rate -> see them all with the first room, rate again
//   task 3 (features)      see a room, rate -> read 3 versions with one feature changed, rate
//                          -> see the 3 options on their own with the first room, rate the versions again
//
// ratings are ranges on a -50 (strongly dislike) to +50 (strongly like) scale
// when a room is rated again, the earlier answer is shown faintly
//
// url options
//   ?block=feature        which task(s) to run (otherwise one is picked at random)
//   ?skip=1               skip the welcome page and tutorials (for testing)
//   ?tasks=2              tasks per block
//   ?wording=90           ask for a range people are "90% sure" about
//   ?debug=1              short version (one task per block, no waiting)
//   ?viz=1                split screen: task on the left, the model's graphs on the right (starts at the task; &full=1 keeps the intro)
//   ?seed=123             fixed randomisation
//   ?PROLIFIC_PID=... or ?pid=...   participant id (otherwise a random one)
import { FEATURES, LEVELS, DESCRIPTIONS, FEATURE_NAMES, ROOM_SETTINGS, roomPicture } from "./room.js?v=8";

// ---------------------------------------------------------------- settings
const CONFIG = {
  // saving: dataPipeId = experiment id from pipe.jspsych.org (saves each file to osf)
  // saveUrl = any other address that takes the data as json
  dataPipeId: "",
  saveUrl: "",
  // firebase (firestore): answers saved after every round and at the end; also hands out the tasks in turn
  firebase: {
    apiKey: "AIzaSyAoynj9L3kRnWsSRZi1bQTt8aT9Kht4GU8",
    authDomain: "project-assistive-elicitation.firebaseapp.com",
    projectId: "project-assistive-elicitation",
    storageBucket: "project-assistive-elicitation.firebasestorage.app",
    messagingSenderId: "1084297992215",
    appId: "1:1084297992215:web:b6f871dde7bea0d7ada452",
  },
  emailUrl: "",            // google apps script web app that emails the answers to the researcher (tools/email_answers.gs)
  completionUrl: "",       // not used
  consent: true,           // first screen: informed consent form with an "I agree" button
  dercRef: "",             // derc approval reference, shown on the consent form once issued
  askId: true,             // then the participant types their id
  downloadAtEnd: true,     // end screen: a button to download the answers (file named and tagged with the id)
  minFeatureViewMs: 5000,  // min time on each options screen
  minRoomViewMs: 3000,     // min time on each screen with room pictures
  // rounds per task (max 8 each); no room appears in two rounds
  // with 4 rounds per task, the first four rooms of each list are used, and no room appears in two tasks either
  // with 4 feature rounds each feature is changed once (one of two balanced room sets)
  counts: { single: 4, preference: 4, feature: 4 },
  onePart: false,                  // true: each participant does one task (from the firebase counter, or random)
  prefAlternatives: [1, 1, 2, 2],  // other rooms per comparison: 1 or 2
  featureStep3: "options",         // "options": first room + each option on its own;
                                   // "rooms": first room + the three changed rooms in full
  similarRooms: [3, 2, 0],         // similar rooms after a single room: number of options shared with it
  featurePick: false,              // end feature tasks with "which do you like best?"
  featureReminder: true,           // show all options again before the feature tasks
  blockOrder: "random",   // task order shuffled per participant (or a fixed order, e.g. "single,preference,feature")
  optionCheck: true,               // after the options screens, name one option per feature
  demographics: false,             // survey at the end: age, gender, ethnicity
  rangeWording: "range",           // "range": lowest and highest; "90": 90% sure
  roomWindow: true,                // window in the complete rooms
  roomExposure: 0.9,               // room brightness
};

// ---------------------------------------------------------------- participant and randomisation
const params = new URLSearchParams(location.search);
const DEBUG = params.has("debug");
const VIZ = params.has("viz");
const ONLY = params.get("block");                  // ?block=feature,single
const FULL = !params.has("skip") && (!VIZ || params.has("full"));   // ?skip=1 skips the intro
if (params.get("wording")) CONFIG.rangeWording = params.get("wording");
ROOM_SETTINGS.window = CONFIG.roomWindow;
ROOM_SETTINGS.exposure = CONFIG.roomExposure;

// question wording: "think you would like" for rooms read about, "like" for rooms seen
const QUESTION = "How much do you think you would like this room?";
const Q = {
  read: QUESTION,
  readMany: "How much do you think you would like each of these rooms?",
  readVersions: "How much do you think you would like each version of the room?",
  seen: "How much do you actually like this room?",
  seenMany: "How much do you actually like each of these rooms?",
  options: "Now that you can see the new options, how much do you think you would like each version of the room?",
};
const HINT = CONFIG.rangeWording === "90"
  ? "Give a range you are 90% sure your rating would fall in."
  : "Give the lowest and highest rating you think you could end up giving it.";
// shown under the slider until it is used
const HOW_TO = "To set your range, press on the line and drag the slider.";
const SCALE = [[-50, "Strongly dislike"], [-25, "Dislike"], [0, "Neutral"], [25, "Like"], [50, "Strongly like"]];

const seed = Number(params.get("seed")) || Math.floor(Math.random() * 2 ** 31);
function mulberry32(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const random = mulberry32(seed);
function shuffle(list) { const a = [...list]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
function newId() {
  const bytes = new Uint8Array(6); (window.crypto || window.msCrypto).getRandomValues(bytes);
  return "p-" + Date.now().toString(36) + "-" + [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// rooms are option labels 1-4 for (furniture, lighting, wall, decor)
// which real option is 1, 2, ... is shuffled per participant below
// each set of 4 rooms uses every option once
// within each task, no room (first room, similar room, alternative or version) appears in two rounds
const SINGLE_ROOMS = ["1234", "2311", "4122", "3443", "3332", "4213", "1424", "2141"];
const PREF_ROOMS = ["4232", "3313", "1141", "2424", "1412", "4133", "2221", "3344"];
const FEATURE_ROOMS = ["1223", "2431", "3312", "4144", "1442", "2214", "3133", "4321"];   // each option twice
// first four and last four are each a balanced set (every option once, k-th room changes feature k)
// one set is picked at random per participant

// move the room `code` on by `step` options in the features `feats` (0-based)
function change(code, feats, step) { return code.split("").map((d, f) => (feats.includes(f) ? String(((Number(d) - 1 + step) % 4) + 1) : d)).join(""); }
const shared = (a, b) => [...a].filter((d, i) => d === b[i]).length;

// tasks in design order, t is 0-based
// neighbours: the k-th changes feature f + k by NEIGHBOUR_STEP[t] options (no neighbour is used in another task)
const NEIGHBOUR_STEP = [1, 1, 1, 2];
function singleQuery(code, t) {
  const f = t % 4, g = (k) => (f + k) % 4;
  if (CONFIG.similarRooms.every((n) => n === 3)) {
    const neighbours = CONFIG.similarRooms.map((_, k) => change(code, [g(k)], NEIGHBOUR_STEP[t % 4]));
    return { kind: "single", design: t + 1, shown: [code], neighbours };
  }
  const all = [change(code, [f], 1), change(code, [g(1), g(2)], 2), change(code, [f, g(1), g(2)], 3), change(code, [0, 1, 2, 3], 2)];
  return { kind: "single", design: t + 1, shown: [code], neighbours: all.filter((n) => CONFIG.similarRooms.includes(shared(n, code))) };
}
// comparison: the first room, then 1 or 2 other rooms, each sharing 2 options with it
function prefQuery(code, t) {
  const f = t % 4, g = (k) => (f + k) % 4, k = CONFIG.prefAlternatives[t % CONFIG.prefAlternatives.length];
  const alternatives = [change(code, [f, g(1)], 1), change(code, [g(2), g(3)], 1)].slice(0, k);
  return { kind: "preference", design: t + 1, original: code, alternatives, shown: [code, ...alternatives] };
}
function featureQuery(code, t) {
  const f = t % 4;
  const variants = [1, 2, 3, 4].filter((v) => String(v) !== code[f]).map((v) => code.slice(0, f) + v + code.slice(f + 1));
  return { kind: "feature", design: t + 1, feature: FEATURES[f], f, base: code, variants, shown: [code, ...variants] };
}

const mapping = Object.fromEntries(FEATURES.map((f) => [f, shuffle(LEVELS[f])]));
const roomOptions = (code) => Object.fromEntries(FEATURES.map((f, i) => [f, mapping[f][Number(code[i]) - 1]]));

// blocks: one kind of task each, tasks shuffled within a block
const BLOCK_KINDS = ["single", "preference", "feature"];
const featureSet = random() < 0.5 ? 0 : 1;
function makeBlocks(forced) {
  const n = (kind) => (DEBUG ? 1 : Number(params.get("tasks")) || CONFIG.counts[kind]);
  const tasks = {
    // up to 4 rounds: only the first four rooms, so no room is shared between tasks
    single: shuffle(SINGLE_ROOMS.slice(0, n("single") > 4 ? 8 : 4).map(singleQuery)).slice(0, n("single")),
    preference: shuffle(PREF_ROOMS.slice(0, n("preference") > 4 ? 8 : 4).map(prefQuery)).slice(0, n("preference")),
    feature: n("feature") > 4 ? shuffle(FEATURE_ROOMS.map(featureQuery)).slice(0, n("feature"))
      : shuffle(FEATURE_ROOMS.slice(4 * featureSet, 4 * featureSet + 4).map((code, t) => ({ ...featureQuery(code, t), design: 4 * featureSet + t + 1 }))).slice(0, n("feature")),
  };
  let order = ONLY ? ONLY.split(",").map((x) => x.trim())
    : CONFIG.blockOrder === "random" ? shuffle(BLOCK_KINDS) : CONFIG.blockOrder.split(",").map((x) => x.trim());
  if (CONFIG.onePart && !ONLY) order = [forced ?? shuffle(BLOCK_KINDS)[0]];   // one task per participant (forced: from the firebase counter)
  return order.filter((kind) => tasks[kind]?.length).map((kind) => ({ kind, tasks: tasks[kind] }));
}
let blocks = makeBlocks();

// the same sequence as "events" (what is on screen), for the graphs and the model code
// comparison and feature tasks are two events: the first room alone, then the rest
// (the first room is on screen again there but is not a new impression: read = false)
const makeEvents = (blocks) => blocks.flatMap((b) => b.tasks.flatMap((q) => {
  if (q.kind === "single") return [{ kind: "single", block: b.kind, shown: q.shown, read: [true], neighbours: q.neighbours }];
  const first = q.shown[0], rest = q.shown.slice(1);
  return [{ kind: "base", block: b.kind, shown: [first], read: [true], neighbours: [] },
          { kind: q.kind, block: b.kind, feature: q.feature, shown: q.shown, read: [false, ...rest.map(() => true)], neighbours: [] }];
}));
let EVENTS = makeEvents(blocks);

const data = {
  study: "study1", version: 6, seed, debug: DEBUG, viz: VIZ, config: CONFIG, scale: [-50, 50],
  question: QUESTION, hint: HINT,
  participant: params.get("PROLIFIC_PID") || params.get("pid") || newId(),
  urlParams: Object.fromEntries(params), userAgent: navigator.userAgent,
  startedAt: new Date().toISOString(), mapping,
  blockOrder: blocks.map((b) => b.kind), featureSet,
  practice: null, check: [], features: [], optionCheck: [], reminders: [], events: [], records: [], demographics: null, finishedAt: null,
};
function backup() { try { localStorage.setItem(`study1-${data.participant}`, JSON.stringify(data)); } catch (e) { /* carry on */ } }

// ---------------------------------------------------------------- helpers
const screenEl = document.querySelector("#screen");
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) { if (k === "class") node.className = v; else if (k === "text") node.textContent = v; else if (k === "html") node.innerHTML = v; /* our own fixed strings only */ else node.setAttribute(k, v); }
  node.append(...children);
  return node;
}
// a new screen; `where` is shown at the top
function newCard(where, { wide = false } = {}) {
  screenEl.replaceChildren();
  const card = el("div", { class: wide ? "card wide" : "card" });
  if (where) card.append(el("div", { class: "where", text: where }));
  screenEl.append(card); if (!VIZ) window.scrollTo(0, 0);
  return card;
}
function setProgress(x) { const f = document.querySelector("#progressFill"); if (f) f.style.width = `${Math.round(100 * x)}%`; }
function nextButton(card, { label = "Continue", minMs = 0, ready = () => true } = {}) {
  const error = el("div", { class: "error" });
  const button = el("button", { class: "button", text: label });
  card.append(error, el("div", { class: "actions" }, button));
  const shown = performance.now(); const wait = DEBUG || VIZ ? 0 : minMs;
  if (wait > 0) { button.disabled = true; setTimeout(() => { button.disabled = false; }, wait); }
  return new Promise((resolve) => { button.onclick = () => { const p = ready(); if (p !== true) { error.textContent = p; return; } resolve(Math.round(performance.now() - shown)); }; });
}

// picture of a complete room (options) or of one option alone ({feature, option})
function picture(parent, what) {
  const v = el("div", { class: "room-view" }, el("img", { src: roomPicture(what), alt: "" }));
  parent.append(v); return v;
}

// ---------------------------------------------------------------- the range slider
// one line from -50 to +50 with two handles (lowest, highest)
// press and drag on the line to set the range; afterwards a press moves the nearer handle
// prev() shows the earlier answer faintly; ref() marks another answer in a different colour
// onChange(value) is called as the range changes
const fmt = (v) => (v > 0 ? `+${v}` : `${v}`);
const clampScale = (v) => Math.max(-50, Math.min(50, Math.round(v)));
const pos = (v) => `${v + 50}%`;
function rangeSlider({ question = "", hint = "" } = {}, onChange) {
  const lo = el("input", { type: "range", min: "-50", max: "50", step: "1", value: "0", "aria-label": "lowest" });
  const hi = el("input", { type: "range", min: "-50", max: "50", step: "1", value: "0", "aria-label": "highest" });
  const fill = el("div", { class: "fill" });
  const prevBand = el("div", { class: "prev", hidden: "" });
  const refBand = el("div", { class: "ref", hidden: "" });
  const track = el("div", { class: "track" }, refBand, prevBand, fill, lo, hi);
  const scale = el("div", { class: "scale" }, ...SCALE.map(([v, word], i) =>
    el("span", { class: i === 0 ? "first" : i === SCALE.length - 1 ? "last" : "", style: `left:${pos(v)}` }, el("b", { text: fmt(v) }), el("br"), word)));
  const readout = el("div", { class: "readout" });
  const prevText = el("div", { class: "prev-text", hidden: "" });
  const refText = el("div", { class: "ref-text", hidden: "" });
  const node = el("div", { class: "range untouched" },
    question ? el("div", { class: "question", text: question }) : "", hint ? el("div", { class: "subtitle", text: hint }) : "",
    track, scale, el("div", { class: "below" }, readout, prevText, refText));
  let touched = false, anchor = 0, dragging = false;
  const draw = () => {
    let a = Number(lo.value), b = Number(hi.value);
    if (a > b) { [a, b] = [b, a]; lo.value = a; hi.value = b; }
    fill.style.left = pos(a); fill.style.width = `${b - a}%`;
    readout.textContent = touched ? (a === b ? `Exactly ${fmt(a)}` : `From ${fmt(a)} to ${fmt(b)}`) : HOW_TO;
  };
  const changed = () => { draw(); if (touched) onChange?.({ low: Number(lo.value), high: Number(hi.value) }); };
  const setRange = (p, q) => { lo.value = Math.min(p, q); hi.value = Math.max(p, q); touched = true; node.classList.remove("untouched"); changed(); };
  const valueAt = (x) => { const box = track.getBoundingClientRect(); return clampScale(-50 + (100 * (x - box.left)) / box.width); };
  track.addEventListener("pointerdown", (e) => {
    if (e.target === lo || e.target === hi) return;               // dragging a handle: the browser handles it
    e.preventDefault();
    const v = valueAt(e.clientX);
    if (!touched) anchor = v;
    else { const a = Number(lo.value), b = Number(hi.value); anchor = Math.abs(v - a) <= Math.abs(v - b) ? b : a; }
    setRange(anchor, v); dragging = true; track.setPointerCapture(e.pointerId);
  });
  track.addEventListener("pointermove", (e) => { if (dragging) setRange(anchor, valueAt(e.clientX)); });
  const stop = () => { dragging = false; };
  track.addEventListener("pointerup", stop); track.addEventListener("pointercancel", stop);
  lo.addEventListener("input", changed); hi.addEventListener("input", changed);
  draw();
  const band = (bandEl, textEl, r, label) => {
    const a = clampScale(r[0]), b = clampScale(r[1]);
    bandEl.hidden = false; bandEl.style.left = pos(a); bandEl.style.width = `${Math.max(b - a, 0.8)}%`;
    textEl.hidden = false; textEl.textContent = `${label}: ${fmt(a)} to ${fmt(b)}`;
  };
  return {
    node,
    value: () => (touched ? { low: Number(lo.value), high: Number(hi.value) } : null),
    prev(r) { if (r) band(prevBand, prevText, [r.low, r.high], "Your earlier answer"); },
    ref(r, label) { if (r) band(refBand, refText, [r.low, r.high], label); },
    example(a, b) { setRange(a, b); node.classList.add("example"); readout.textContent = ""; },   // a fixed picture of a range
  };
}
// an earlier rating as a band on a fixed scale
function ratingScale(r, label) {
  const s = rangeSlider(); s.node.classList.add("static"); s.ref(r, label); return s.node;
}
const answered = (...s) => () => (s.every((x) => x.value() !== null) ? true : "Please answer every question by pressing on its line.");
function describe(options, only = FEATURES) {
  return el("table", { class: "description" }, ...only.map((f) =>
    el("tr", {}, el("th", { text: FEATURE_NAMES[f] }), el("td", { text: DESCRIPTIONS[options[f]] }))));
}
const LETTERS = ["A", "B", "C"];
// a room given only in words
function textRoom(options, only = FEATURES) { return describe(options, only); }
// one cell of a side-by-side row: heading, picture or text, optional slider
function roomCell(grid, label, body) { const cell = el("div", { class: "cell" }, el("div", { class: "room-label", text: label })); cell.append(body); grid.append(cell); return cell; }
const rangeText = (v) => (v ? `${fmt(v.low)} to ${fmt(v.high)}` : "");

// latest answer for each room, shown faintly when rated again
const lastAnswer = {};
function slider(parent, room, { question = QUESTION, hint = HINT } = {}) {
  const s = rangeSlider({ question, hint }, (v) => viz?.live(room, v)); s.prev(lastAnswer[room]); parent.append(s.node); return s;
}
// the question once, above several rooms with their own scales
function questionOnce(card, question) {
  card.append(el("div", { class: "question-once" }, el("div", { class: "question", text: question }), el("div", { class: "subtitle", text: HINT })));
}
const asRange = (v) => (v ? [v.low, v.high] : null);
const remember = (room, v) => { if (v) lastAnswer[room] = v; return asRange(v); };

// the room seen earlier in a task, kept on screen
// its rating is a band on its own scale (not on the new room's scale, to avoid anchoring)
// text = true adds its description (task 1)
function keptRoom(parent, code, label, { text = false } = {}) {
  const box = el("div", { class: "kept" }, el("div", { class: "room-label", text: label }));
  picture(box, roomOptions(code)); if (text) box.append(describe(roomOptions(code)));
  const r = lastAnswer[code];
  if (r) box.append(ratingScale(r, "You rated this room"));
  parent.append(box); return box;
}

// ---------------------------------------------------------------- graphs of your answers (viz mode only)
let viz = null;
let eventIndex = -1;
const nextEvent = () => ++eventIndex;

// ---------------------------------------------------------------- screens: introduction
// first screen: informed consent form; continuing requires "I agree"
const CONSENT = [
  ["1. Purpose of the research", ["You are invited to take part in a research study on how people learn their own preferences as they see more of a design. The findings will contribute to research in computer science and cognitive science."]],
  ["2. Eligibility", ["You must be 21 years of age or older to take part."]],
  ["3. Procedures", ["If you agree to take part, you will:"], [
    "Complete a short tutorial on how to give your ratings.",
    "Read descriptions of living rooms and see pictures of them, and rate how much you think you would like each room using a slider.",
    "Rate the same rooms again as you see more of them."],
    ["The study takes about 25 to 30 minutes to complete."]],
  ["4. Voluntary participation and right to withdraw", ["Your participation is completely voluntary. You may choose not to take part, or stop at any time by closing this page, without penalty."]],
  ["5. Risks", ["The risks of this study are minimal: no greater than those of everyday computer use. You may take a break or stop at any time if you feel uncomfortable."]],
  ["6. Confidentiality", ["Your answers are collected anonymously. The participant ID you enter is used only to link your answers together and cannot be linked to your identity. No names, email addresses or other personally identifiable information are collected. Your anonymised answers will be stored securely by the NUS research team for at least 10 years and may be used in publications."]],
  ["7. Compensation", ["Compensation details, if applicable, have been given to you when you were recruited (for example, on Prolific)."]],
  ["8. Contact information", ["If you have questions about the study, please contact the principal investigator, Tan Zhi Xuan (xuan.cs@nus.edu.sg).",
    "This study has been reviewed by the School of Computing Departmental Ethics Review Committee (DERC), National University of Singapore{REF}. If you have questions about your rights as a research participant, you may contact the Institutional Review Board of the National University of Singapore at irb@nus.edu.sg."]],
  ["9. Consent", ["By clicking \"I agree\" below, you confirm that:"], [
    "You have read and understood this consent form.",
    "You are 21 years of age or older.",
    "You voluntarily agree to take part in this study.",
    "You understand that you may withdraw at any time without penalty."],
    ["If you do not agree, please close this page."]],
];

async function consent() {
  const card = newCard(); card.classList.add("welcome", "consent");
  const box = el("div", { class: "consent-box" },
    el("h2", { text: "Informed consent form" }),
    el("p", { class: "consent-title", text: "Study title: How People Learn Their Own Preferences" }));
  const ref = CONFIG.dercRef ? ` (reference ${CONFIG.dercRef})` : "";
  for (const [head, paras, list, after] of CONSENT) {
    box.append(el("h3", { text: head }), ...paras.map((t) => el("p", { text: t.replace("{REF}", ref) })));
    if (list) box.append(el("ul", {}, ...list.map((t) => el("li", { text: t }))));
    if (after) box.append(...after.map((t) => el("p", { text: t })));
  }
  card.append(box);
  await nextButton(card, { label: "I agree" });
  data.consent = { agreed: true, at: new Date().toISOString(), dercRef: CONFIG.dercRef };
  backup();
}

// then the participant types their id (letters, numbers, - and _)
async function askId() {
  const card = newCard(); card.classList.add("welcome");
  const input = el("input", { type: "text", class: "pid", maxlength: "40", "aria-label": "Participant ID", autocomplete: "off" });
  input.value = params.get("PROLIFIC_PID") || params.get("pid") || "";
  card.append(lead("Please enter your participant ID."), input);
  input.focus();
  await nextButton(card, { label: "Next", ready: () => {
    const id = input.value.trim();
    if (!id) return "Please enter your participant ID.";
    if (!/^[A-Za-z0-9_-]+$/.test(id)) return "Please use only letters, numbers, - and _.";
    return true;
  } });
  data.participant = input.value.trim();
  data.idEntered = true;
  backup();
}

async function welcome() {
  const card = newCard(); card.classList.add("welcome");   // centred on the page
  card.append(lead("Welcome to our study on how people learn their own preferences!"),
    lead("In this study, we will show you descriptions and images of various rooms, and ask you to judge how much you like these rooms as more information about each room is provided. Please imagine each room as the living room of your own home. Remember: there are no right or wrong answers, we want your opinions."),
    lead("The rooms are not chosen based on your answers, so you may see features you don't like more than once."),
    lead("The task should take about 25 to 30 minutes to complete. Before you begin, you will be asked to complete a short tutorial. Press next to continue!"));
  await nextButton(card, { label: "Next" });
}

// tutorial: same header on every tutorial screen
const TUT_SLIDER = "Tutorial: Using the slider", TUT_FEATURES = "Tutorial: Room features";
const lead = (text) => el("p", { class: "lead", text });
const numbered = (items) => el("ol", { class: "steps" }, ...items.map((t) => el("li", { text: t })));

// numbered points: first sentence bold, details in grey, optional picture
function points(items) {
  return el("ol", { class: "points" }, ...items.map(([main, detail, extra]) =>
    el("li", {}, el("div", { class: "point-main", text: main }), detail ? el("div", { class: "point-detail", text: detail }) : "", extra ?? "")));
}

// slider tutorial uses a kitchen, whose features aren't in the study's rooms
const KITCHEN = [["Cabinets", "red cabinets"], ["Island", "a white marble island with three bar stools"],
  ["Floor", "wooden floorboards"], ["Range hood", "a copper hood above the stove"]];
const exampleTable = (rows) => el("table", { class: "description" }, ...rows.map(([k, v]) => el("tr", {}, el("th", { text: k }), el("td", { text: v }))));
// tutorial page layout: "Tutorial" on the left, example in the middle with Next under it, explanation on the right
// what the slider means, as short points (slider tutorial and after a wrong quiz answer)
function sliderPoints() {
  return el("ul", { class: "how" },
    el("li", { text: "Please rate how much you like it using this range slider." }),
    el("li", { text: "−50 means you absolutely hate it, +50 means you absolutely love it, and 0 means you have no inclination either way." }),
    el("li", { text: "Mark a range: the lower end is the lowest rating you could give, the upper end the highest." }),
    el("li", { text: "If you are completely certain of one rating, mark a single point." }));
}
function tutCard(step, head = "Tutorial:") {
  // "Tutorial" on the left, the example on the right
  const card = newCard(null, { wide: true });
  const center = el("div", { class: "tut-center" });
  card.append(el("div", { class: "tut" }, el("div", { class: "tut-title" }, el("div", { text: head }), el("div", { class: "tut-section", text: step })), center));
  return { center, col: center };
}
// tutorial advice, in colour, after the slider's subtitle
function tip(slider, html) { const sub = slider.node.querySelector(".subtitle"); sub.append(" ", el("span", { class: "tip", html })); }

async function instructions() {}   // explanation is on the example pages

// slider practice, two steps: middle column looks like the task, right column explains the slider
async function practice() {
  // step 1: description only
  let t = tutCard("Using the slider");
  t.center.append(lead("Read the given description of a kitchen, and try to picture what it might look like."), exampleTable(KITCHEN));
  // what the scale and the ends of the range mean, under the question
  const how = sliderPoints();
  const s1 = rangeSlider({ question: "How much do you think you would like this kitchen?" });
  s1.node.querySelector(".question").after(how);
  t.center.append(s1.node);
  const ms1 = await nextButton(t.col, { ready: answered(s1) });
  const first = s1.value();
  // step 2: the kitchen picture, earlier answer on the slider
  t = tutCard("Using the slider");
  t.center.append(lead("You will now see a picture of the kitchen below."));
  picture(t.center, { scene: "kitchen" });
  const s2 = rangeSlider({ question: "How much do you actually like this kitchen?",
    hint: "Give the lowest and highest rating you think you could end up giving it. Your earlier answer is the green band above the line." });
  s2.prev(first);
  t.center.append(s2.node);
  const ms2 = await nextButton(t.col, { ready: answered(s2), minMs: CONFIG.minRoomViewMs });
  data.practice = { first: { ...first, ms: ms1 }, second: { ...s2.value(), ms: ms2 } };
}

// multiple-choice questions on one screen. items: [{ q, a: [answers], right, picture? }]
function questionsCard(card, items) {
  const groups = items.map((item, i) => {
    const box = el("div", { class: "choices" }, el("p", { class: "question", text: `${i + 1}. ${item.q}` }));
    const answers = el("div", { class: "answers" });
    item.a.forEach((txt, j) => answers.append(el("label", {}, el("input", { type: "radio", name: `q${i}`, value: String(j) }), ` ${txt}`)));
    if (item.picture) { const row = el("div", { class: "pic-answers" }); picture(row, item.picture); row.append(answers); box.append(row); }   // picture beside the answers, no scrolling
    else box.append(answers);
    return box;
  });
  const pick = (i) => { const c = groups[i].querySelector("input:checked"); return c ? Number(c.value) : null; };
  return { groups, pick, ready: () => (items.every((_, i) => pick(i) !== null) ? true : `Please answer ${items.length === 2 ? "both" : "all"} questions.`) };
}

async function check() {
  const qs = [
    { q: "You are completely sure you would rate a room +20. What do you do?", a: ["Mark a single point at +20", "Mark a range from −50 to +50", "Mark a range from 0 to +20"], right: 0 },
    { q: "You have no idea whether you would like a room. What do you do?", a: ["Mark a single point at 0", "Mark a wide range, for example −40 to +40", "Mark a narrow range around 0"], right: 1 },
  ];
  for (let attempt = 1; ; attempt++) {
    const t = tutCard("Using the slider");
    const { groups, pick, ready } = questionsCard(t.center, qs);
    t.center.append(...groups);
    t.center.prepend(el("p", { class: "lead tip", text: "Before moving to the next section of the tutorial, answer two questions about the slider." }));
    await nextButton(t.col, { ready });
    const ok = qs.every((item, i) => pick(i) === item.right);
    data.check.push({ attempt, answers: qs.map((_, i) => pick(i)), ok });
    if (ok) return;
    const again = tutCard("Using the slider");
    again.center.append(el("p", { class: "lead tip", text: "Not quite. As a reminder, here is how the slider works:" }), sliderPoints(),
      el("p", { class: "lead", text: "You will be asked to answer the tutorial questions once again." }));
    await nextButton(again.col, { label: "Continue" });
  }
}

const PARTS = 1 + blocks.length;   // part 1: the options; then one part per block
function optionGrid(parent, f, order, cls = "row-grid") {
  const grid = el("div", { class: cls }); parent.append(grid);
  for (const option of order) {
    const cell = el("div", {}); grid.append(cell);
    picture(cell, { feature: f, option });
    cell.append(el("div", { class: "option-name", text: DESCRIPTIONS[option] }));
  }
}
async function features() {
  const intro = tutCard("Room features");
  intro.center.append(lead("Each room shown in this study has four features: the furniture, the lighting, the walls and the decor."),
    lead("Each feature has four options. You will now be shown each of these options as they would look in an otherwise empty room."),
    lead("Afterwards, you will be asked two questions about them."));
  await nextButton(intro.col);
  for (const [i, f] of shuffle(FEATURES).entries()) {
    setProgress(0.03 + 0.1 * (i / 4));
    const card = tutCard("Room features").center;
    card.append(lead(`The four options for the ${FEATURE_NAMES[f].toLowerCase()} are shown below. The words accompanying each picture will be used to describe options in the study.`));
    const order = shuffle(LEVELS[f]);
    optionGrid(card, f, order, "row-grid two options");   // 2x2, larger pictures
    const ms = await nextButton(card, { minMs: CONFIG.minFeatureViewMs });
    data.features.push({ feature: f, order, ms }); backup();
  }
}

// check that the options were looked at: two questions, each on a random feature and option
// after a wrong answer: show that feature's options, then two new questions, until both are right
async function optionCheck() {
  const feats = shuffle(FEATURES).slice(0, 2);
  const asked = Object.fromEntries(feats.map((f) => [f, []]));
  for (let attempt = 1; ; attempt++) {
    const items = feats.map((f) => {
      const left = LEVELS[f].filter((o) => !asked[f].includes(o));
      const pool = left.length ? left : LEVELS[f];
      const option = pool[Math.floor(random() * pool.length)];
      asked[f].push(option);
      const a = shuffle(LEVELS[f]);
      return { f, option, choices: a, q: `Which option for the ${FEATURE_NAMES[f].toLowerCase()} is shown in this picture?`, a: a.map((o) => DESCRIPTIONS[o]), right: a.indexOf(option), picture: { feature: f, option } };
    });
    const card = tutCard("Room features").center;
    card.append(lead("Answer two questions about the options you just saw."));
    const { groups, pick, ready } = questionsCard(card, items);
    card.append(...groups);
    const ms = await nextButton(card, { ready });
    const wrong = [];
    items.forEach((it, i) => {
      const ok = pick(i) === it.right;
      data.optionCheck.push({ feature: it.f, option: it.option, answer: it.choices[pick(i)], ok, attempt, ms });
      if (!ok) wrong.push(it);
    });
    backup();
    if (!wrong.length) return;
    const again = tutCard("Room features").center;
    again.append(lead(`Not quite. ${wrong.map((it) => `The ${FEATURE_NAMES[it.f].toLowerCase()} picture showed ${DESCRIPTIONS[it.option]}.`).join(" ")} Please look at the options again below; you will then be asked two new questions.`));
    for (const it of wrong) { again.append(el("div", { class: "room-label", text: FEATURE_NAMES[it.f] })); optionGrid(again, it.f, LEVELS[it.f], "row-grid two options"); }
    await nextButton(again, { label: "Try again", minMs: CONFIG.minRoomViewMs });
  }
}

// all sixteen options again, one row per feature (before the feature tasks)
async function reminder(where) {
  const card = newCard(where, { wide: true });
  card.append(el("p", { class: "lead", text: "All the options for room configurations are shown below once again as a refresher." }),
    el("p", { class: "lead", text: "In this part, you will be asked to change one feature of a room at a time." }));
  const table = el("div", { class: "reminder" }); card.append(table);
  for (const f of FEATURES) {
    const row = el("div", { class: "reminder-row" }, el("div", { class: "reminder-name", text: FEATURE_NAMES[f] }));
    for (const option of LEVELS[f]) {
      const cell = el("div", {}); picture(cell, { feature: f, option });
      cell.append(el("div", { class: "option-name small", text: DESCRIPTIONS[option] })); row.append(cell);
    }
    table.append(row);
  }
  const ms = await nextButton(card, { minMs: CONFIG.minRoomViewMs });
  data.reminders.push({ ms }); backup();
}

// ---------------------------------------------------------------- recording
// one record per rated room per event, in the layout the model code reads
// roles: "shown" (new impression), "original" (first room, on screen again), "neighbour" (rated from text after a single room)
function record(ev, kind, rows, picked, onScreen) {
  const block = EVENTS[ev]?.block ?? kind;
  for (const r of rows) data.records.push({ event: ev + 1, block, kind, room: r.room, role: r.role, read: r.read, onScreen, before: r.before, after: r.after, picked });
  data.events.push({ event: ev + 1, block, kind, rows, picked, onScreen }); backup();
}

// ---------------------------------------------------------------- the three kinds of task
// after a single room: similar rooms from text, with the seen room on screen
async function rateNeighbours(q, where, ev, rows) {
  const order = shuffle(q.neighbours);
  for (const [i, n] of order.entries()) {
    viz?.goTo(ev, "neighbours", n);
    const card = newCard(where, { wide: true });
    card.append(el("p", { class: "lead", text: "Please read the description of the room given below on the right. You will not be seeing these rooms afterwards." }),
      el("p", { class: "lead", text: "The initial room is shown on the left." }));
    questionOnce(card, Q.read);
    const grid = el("div", { class: "row-grid two" }); card.append(grid);
    keptRoom(grid, q.shown[0], "Initial room", { text: true }).classList.add("cell");
    const right = roomCell(grid, `New room (${i + 1} of ${order.length})`, textRoom(roomOptions(n)));
    const s = slider(right, n, { question: "", hint: "" });
    const ms = await nextButton(card, { ready: answered(s) });
    rows.push({ room: n, role: "neighbour", shared: shared(n, q.shown[0]), read: false, before: null, after: remember(n, s.value()), msAfter: ms });
  }
}

// first room of a comparison or feature task: seen, rated once
async function firstRoom(code, where) {
  const options = roomOptions(code), ev = nextEvent();
  viz?.goTo(ev, "see");
  const card = newCard(where);
  card.append(el("p", { class: "lead", text: "Please see the room shown below." }));
  picture(card, options);
  card.append(describe(options));
  const s = slider(card, code, { question: Q.seen });
  const ms = await nextButton(card, { minMs: CONFIG.minRoomViewMs, ready: answered(s) });
  const after = remember(code, s.value());
  record(ev, "base", [{ room: code, role: "shown", read: true, before: null, after, msAfter: ms }], code, 1);
  return after;
}

async function singleRoom(q, where) {
  const code = q.shown[0], options = roomOptions(code), ev = nextEvent();
  viz?.goTo(ev, "before");
  let card = newCard(where);
  card.append(el("p", { class: "lead", text: "Please carefully read the given description of a room, and try to picture what the room might look like." }), describe(options));
  let s = slider(card, code, { question: Q.read });
  const msBefore = await nextButton(card, { ready: answered(s), label: "See the room" });
  const before = remember(code, s.value());

  viz?.goTo(ev, "see");
  card = newCard(where);
  card.append(el("p", { class: "lead", text: "Please see the room shown below." }));
  picture(card, options);   // picture only
  s = slider(card, code, { question: Q.seen });
  const msAfter = await nextButton(card, { minMs: CONFIG.minRoomViewMs, ready: answered(s) });
  const rows = [{ room: code, role: "shown", shared: 4, read: true, before, after: remember(code, s.value()), msBefore, msAfter }];
  await rateNeighbours(q, where, ev, rows);
  record(ev, "single", rows, code, 1);
}

async function preferenceTask(q, where) {
  const orig = q.original, alts = q.alternatives, k = alts.length;
  const origOpts = roomOptions(orig), altOpts = alts.map(roomOptions);
  const label = (i) => (k === 1 ? "New room" : `New room ${LETTERS[i]}`);

  // 1. one room, as a picture
  const first = await firstRoom(orig, where);

  // 2. the other room(s) as text, with the first room on screen
  const ev = nextEvent(); viz?.goTo(ev, "before");
  let card = newCard(where, { wide: true });
  card.append(el("p", { class: "lead", text: k === 1
      ? "Please read the description of the new room given below on the right. You will be shown this room afterwards."
      : "Please read the descriptions of the two new rooms given below on the right. You will be shown these rooms afterwards." }),
    el("p", { class: "lead", text: "The initial room is shown on the left." }));
  // first room as a picture, each new room as a text card of the same size, side by side (fits without scrolling)
  questionOnce(card, k === 1 ? Q.read : Q.readMany);
  const row = el("div", { class: `row-grid ${k === 1 ? "two" : "three"}` }); card.append(row);
  keptRoom(row, orig, "Initial room").classList.add("cell");
  let sliders = alts.map((code, i) => slider(roomCell(row, label(i), textRoom(altOpts[i])), code, { question: "", hint: "" }));
  const msBefore = await nextButton(card, { ready: answered(...sliders), label: k === 1 ? "See it" : "See them" });
  const before = sliders.map((s, i) => remember(alts[i], s.value()));

  // 3. all as pictures, first room included; every room rated again
  viz?.goTo(ev, "see");
  card = newCard(where, { wide: true });
  card.append(el("p", { class: "lead", text: `Please see all the rooms shown below, including the initial room.` }));
  questionOnce(card, Q.seenMany);
  const grid = el("div", { class: `row-grid ${k === 1 ? "two" : "three"}` }); card.append(grid);
  const cellFor = (code, opts, name) => {
    const cell = el("div", { class: "cell" }, el("div", { class: "room-label", text: name }));
    picture(cell, opts); if (code !== orig) cell.append(describe(opts));   // first room: picture only
    grid.append(cell); return slider(cell, code, { question: "", hint: "" });
  };
  const sOrig = cellFor(orig, origOpts, "Initial room");
  sliders = alts.map((code, i) => cellFor(code, altOpts[i], label(i)));
  const msAfter = await nextButton(card, { minMs: CONFIG.minRoomViewMs, ready: answered(sOrig, ...sliders) });
  const rows = [{ room: orig, role: "original", shared: 4, read: false, before: first, after: remember(orig, sOrig.value()), msAfter },
    ...alts.map((code, i) => ({ room: code, role: "shown", shared: shared(code, orig), read: true, before: before[i], after: remember(code, sliders[i].value()), msBefore, msAfter }))];
  const mids = rows.map((r) => (r.after[0] + r.after[1]) / 2);
  record(ev, "preference", rows, rows[mids.indexOf(Math.max(...mids))].room, k + 1);   // picked: the one rated highest
}

// first room of a feature task, above the versions (picture only)
function initialTop(card, opts, rating) {
  const top = el("div", { class: "original-top" }, el("div", { class: "room-label", text: "Initial room" }));
  picture(top, opts);
  top.append(el("p", { class: "small", text: `You rated this room ${rangeText(rating)}.` }));
  card.append(top);
}

async function featureRooms(q, where) {
  const f = q.feature, fname = FEATURE_NAMES[f].toLowerCase(), fixed = FEATURES.filter((x) => x !== f);
  const base = q.base, baseOpts = roomOptions(base);
  const versions = shuffle(q.variants), vOpts = versions.map(roomOptions);

  // 1. one room, as a picture
  await firstRoom(base, where);
  const baseRating = lastAnswer[base];

  // 2. three versions with one feature changed, as text, with the room on screen
  const ev = nextEvent(); viz?.goTo(ev, "before");
  let card = newCard(where, { wide: true });
  // same layout as the next screen: first room on top, versions in a row below, its rating on each version's scale
  card.append(el("p", { class: "lead", text: `Please see the initial room shown below, and read the descriptions of the three versions below it.` }));
  initialTop(card, baseOpts, baseRating);
  card.append(el("p", { text: `Each version is the initial room with different ${fname}; everything else stays exactly the same.` }));
  questionOnce(card, Q.readVersions);
  const row = el("div", { class: "row-grid three" }); card.append(row);
  let sliders = versions.map((code, i) => {
    const s = slider(roomCell(row, `Version ${LETTERS[i]}`, textRoom(vOpts[i], [f])), code, { question: "", hint: "" });
    s.ref(baseRating, "Your rating of the initial room"); return s;
  });
  const msBefore = await nextButton(card, { ready: answered(...sliders), label: "See them" });
  const before = sliders.map((s, i) => remember(versions[i], s.value()));

  // 3. the first room again, large, with each option on its own below
  //    (featureStep3 = "rooms": the three changed rooms in full)
  //    versions rated again, first room's rating marked on each scale; optionally pick the best
  viz?.goTo(ev, "see");
  const asOptions = CONFIG.featureStep3 === "options";
  card = newCard(where, { wide: true });
  card.append(el("p", { class: "lead", text: `Please see the initial room shown below, and the new ${fname} options below it.` }));
  initialTop(card, baseOpts, baseRating);
  card.append(el("p", { text: asOptions
    ? `Below, each picture shows only the new ${fname}, in the place it would be in the room. Imagine the room above with that ${fname} instead; everything else stays the same.`
    : `Each room below is the room above with different ${fname}.` }));
  questionOnce(card, asOptions ? Q.options : Q.seenMany);
  const grid = el("div", { class: "row-grid three" }); card.append(grid);
  sliders = versions.map((code, i) => {
    const cell = el("div", { class: "cell" }, el("div", { class: "room-label", text: `Version ${LETTERS[i]}` }));
    picture(cell, asOptions ? { feature: f, option: vOpts[i][f] } : vOpts[i]);
    cell.append(describe(vOpts[i], [f])); grid.append(cell);
    const s = slider(cell, code, { question: "", hint: "" });
    s.ref(baseRating, "Your rating of the initial room"); return s;
  });
  let picked = () => null;
  if (CONFIG.featurePick) {
    const choice = el("div", { class: "choices pick" }, el("p", { class: "question", text: "Which of the four do you like best?" }));
    [base, ...versions].forEach((code, i) => choice.append(el("label", {}, el("input", { type: "radio", name: "best", value: code }), i === 0 ? " The room above" : ` Version ${LETTERS[i - 1]}`)));
    choice.addEventListener("change", (e) => viz?.pick(e.target.value));
    card.append(choice);
    picked = () => choice.querySelector("input:checked")?.value ?? null;
  }
  const msAfter = await nextButton(card, { minMs: CONFIG.minRoomViewMs,
    ready: () => (answered(...sliders)() !== true ? answered(...sliders)() : !CONFIG.featurePick || picked() ? true : "Please pick the room you like best.") });
  const rows = versions.map((code, i) => ({ room: code, role: "shown", shared: 3, read: true, position: LETTERS[i], before: before[i], after: remember(code, sliders[i].value()), msBefore, msAfter }));
  let best = picked();
  if (!best) { const mids = rows.map((r) => (r.after[0] + r.after[1]) / 2); best = rows[mids.indexOf(Math.max(...mids))].room; }
  record(ev, "feature", rows, best, 4);
}

// intros to the three blocks; n = number of rounds
const NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight"];
const total = (n) => `In total, there ${n === 1 ? "is one round" : `are ${NUM[n] ?? n} rounds`} in this task.`;
const STEPS_N = ["", "one step", "two steps", "three steps"];
const STEPS = "In each round of this task, there are STEPS to follow:";
const BLOCK_INTRO = {
  single: { title: "Observing individual rooms",
    text: (n) => [STEPS, ["You will be asked to read a description of a room and rate it. Following this, you will be shown the actual room, and asked to rate it again.",
      "You will be asked to read descriptions of a few other rooms and rate each of them. The original room will remain on the screen as you complete this step."],
      total(n)] },
  preference: { title: "Comparing rooms",
    text: (n) => [STEPS, ["You will be shown a room and asked to rate it.",
      "You will be asked to read descriptions of one or two other rooms and rate them. The original room will remain on the screen as you complete this step.",
      "You will be shown all of the rooms together, including the original one, and asked to rate each of them again."],
      total(n)] },
  feature: { title: "Changing one feature of a room",
    text: (n) => [STEPS, ["You will be shown a room and asked to rate it.",
      "You will be asked to read about three versions of that room, each with one feature changed (for example, the lighting), and rate them. The original room will remain on the screen as you complete this step.",
      "You will be shown each new option on its own, together with the original room, and asked to rate the versions again."],
      total(n)] },
};
// intro page for each task, laid out like the tutorial ("Task 1:" and its name on the left)
async function taskIntro(head, title, paragraphs) {
  const t = tutCard(title, head);
  t.center.parentElement.classList.add("task-intro");   // long task names wrap
  t.center.append(...paragraphs.map((x, k) => Array.isArray(x)
    ? el("ol", { class: "steps" }, ...x.map((y) => el("li", { text: y })))
    : lead(x === STEPS ? STEPS.replace("STEPS", STEPS_N[paragraphs[k + 1].length]) : x)));
  await nextButton(t.col, { label: "Start" });
}
// pop-up over the page (between rounds)
function popup(title, paragraphs, label = "Start") {
  screenEl.replaceChildren(); if (!VIZ) window.scrollTo(0, 0);
  const button = el("button", { class: "button", text: label });
  const box = el("div", { class: "modal", role: "dialog", "aria-modal": "true" },
    el("h2", { text: title }),
    ...paragraphs.map((t, k) => t instanceof Node ? t : Array.isArray(t)
      ? el("ol", { class: "steps" }, ...t.map((x) => el("li", { text: x })))
      : el("p", { text: t === STEPS ? STEPS.replace("STEPS", STEPS_N[paragraphs[k + 1].length]) : t })),
    el("div", { class: "actions" }, button));
  const back = el("div", { class: "modal-back" }, box);
  document.body.append(back); button.focus();
  return new Promise((resolve) => { button.onclick = () => { back.remove(); resolve(); }; });
}
const TITLE = "Experiment 1 of Assistive Elicitation";   // browser tab title
async function runBlocks() {
  const total = blocks.reduce((n, b) => n + b.tasks.length, 0);
  let done = 0;
  for (const [bi, b] of blocks.entries()) {
    const one = blocks.length === 1;   // one task: no task numbers
    const part = one ? BLOCK_INTRO[b.kind].title : `Task ${bi + 1} of ${blocks.length}: ${BLOCK_INTRO[b.kind].title}`;
    document.title = one ? TITLE : `Task ${bi + 1} | ${TITLE}`;
    await taskIntro(one ? "Task:" : `Task ${bi + 1}:`, BLOCK_INTRO[b.kind].title, BLOCK_INTRO[b.kind].text(b.tasks.length));
    if (b.kind === "feature" && CONFIG.featureReminder) await reminder(part);
    for (const [i, q] of b.tasks.entries()) {
      const where = `${part} (round ${i + 1} of ${b.tasks.length})`;
      // between rounds: one round is over, a new room is coming
      if (i > 0) await popup(`Round ${i} of ${b.tasks.length} complete`,
        [`Next is round ${i + 1} of ${b.tasks.length}. It starts with a new room, and the steps are the same as before.`],
        `Start round ${i + 1}`);
      setProgress(0.15 + 0.83 * (done / total));
      if (q.kind === "single") await singleRoom(q, where);
      else if (q.kind === "preference") await preferenceTask(q, where);
      else await featureRooms(q, where);
      done++;
      firebaseSave(false);   // after every round (not awaited)
    }
  }
  document.title = TITLE;
}

// ---------------------------------------------------------------- demographics
// age, gender, ethnicity, to check the sample isn't badly skewed; every question has "prefer not to say"
async function demographics() {
  const card = newCard();
  card.append(lead("Finally, please tell us a little about yourself. This is only used to describe the group of people who took part."));
  const age = el("input", { type: "number", min: "18", max: "120", class: "age", "aria-label": "Age" });
  const ageNo = el("input", { type: "checkbox" });
  const radios = (name, options) => el("div", { class: "choices" }, ...options.map((o) => el("label", {}, el("input", { type: "radio", name, value: o }), ` ${o}`)));
  const selfText = el("input", { type: "text", class: "self", "aria-label": "Gender, in your own words" });
  const gender = radios("gender", ["Woman", "Man", "Non-binary", "Prefer to self-describe", "Prefer not to say"]);
  gender.children[3].append(" ", selfText);
  const eth = radios("ethnicity", ["Asian", "Black", "Mixed", "White", "Other", "Prefer not to say"]);
  card.append(el("p", { class: "question", text: "1. What is your age?" }), el("div", { class: "choices" }, age, el("label", { class: "inline" }, ageNo, " Prefer not to say")),
    el("p", { class: "question", text: "2. What is your gender?" }), gender,
    el("p", { class: "question", text: "3. What is your ethnicity?" }), eth);
  const pick = (name) => card.querySelector(`input[name=${name}]:checked`)?.value ?? null;
  await nextButton(card, { label: "Finish", ready: () => {
    const a = Number(age.value);
    if (!ageNo.checked && !(a >= 18 && a <= 120)) return "Please give your age (or tick \"Prefer not to say\").";
    if (!pick("gender") || !pick("ethnicity")) return "Please answer every question.";
    return true;
  } });
  const g = pick("gender");
  data.demographics = { age: ageNo.checked ? null : Number(age.value), gender: g === "Prefer to self-describe" ? `self: ${selfText.value.trim()}` : g, ethnicity: pick("ethnicity") };
  backup();
}

// ---------------------------------------------------------------- saving
// ---------------------------------------------------------------- firebase
// every save is a new record in the "study1" collection (the rules allow only creating records):
//   participant, session, saveNo, final, task, savedAt, json (all the answers as text)
// take each session's record with the highest saveNo when analysing
// the counter "counters/study1" hands out the three tasks in turn
const FIREBASE_SDK = "https://www.gstatic.com/firebasejs/10.14.1";
const session = newId();
let firestore = null, saveNo = 0;
async function firebase() {
  if (!CONFIG.firebase || DEBUG) return null;
  if (!firestore) {
    const [{ initializeApp }, fs] = await Promise.all([import(`${FIREBASE_SDK}/firebase-app.js`), import(`${FIREBASE_SDK}/firebase-firestore.js`)]);
    firestore = { db: fs.getFirestore(initializeApp(CONFIG.firebase)), fs };
  }
  return firestore;
}
async function firebaseSave(final) {
  try {
    const fb = await firebase(); if (!fb) return false;
    saveNo += 1;
    await fb.fs.addDoc(fb.fs.collection(fb.db, "study1"), {
      participant: data.participant, session, saveNo, final, task: data.blockOrder.join(","),
      savedAt: new Date().toISOString(), json: JSON.stringify(data),
    });
    return true;
  } catch (e) { console.warn("firebase save failed", e); return false; }
}
// next task from the shared counter, in shuffled groups of three:
// every 3 arrivals get one of each task, in an order that changes from group to group
const ORDERS = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]];
const groupOrder = (g) => ORDERS[(Math.imul(g + 1, 2654435761) >>> 0) % ORDERS.length];   // fixed scramble of the group number
async function nextTask() {
  try {
    const fb = await firebase(); if (!fb) return null;
    const ref = fb.fs.doc(fb.db, "counters", "study1");
    const n = await fb.fs.runTransaction(fb.db, async (t) => {
      const snap = await t.get(ref);
      const n = snap.exists() ? snap.data().n : 0;
      t.set(ref, { n: n + 1 });
      return n;
    });
    return BLOCK_KINDS[groupOrder(Math.floor(n / 3))[n % 3]];
  } catch (e) { console.warn("firebase counter failed", e); return null; }
}

// datapipe saves one file per participant to osf; saveUrl is any other endpoint
async function save() {
  const body = JSON.stringify(data);
  // offline, a firebase save waits until the connection is back: give up waiting after 20 s
  // (the save stays queued and still goes through if the page is left open and the connection returns)
  const atMost = (promise, ms) => Promise.race([promise, new Promise((r) => setTimeout(() => r(false), ms))]);
  const [stored, emailed] = await Promise.all([atMost(firebaseSave(true), 20000), atMost(emailAnswers(body), 20000)]);
  if (stored || emailed) return true;
  if (CONFIG.dataPipeId) {
    try {
      const res = await fetch("https://pipe.jspsych.org/api/data/", {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "*/*" },
        body: JSON.stringify({ experimentID: CONFIG.dataPipeId, filename: `${data.participant}.json`, data: body }),
      });
      if (res.ok) return true;
    } catch (e) { /* fall through */ }
  }
  if (CONFIG.saveUrl) {
    try { if ((await fetch(CONFIG.saveUrl, { method: "POST", headers: { "Content-Type": "application/json" }, body })).ok) return true; } catch (e) { /* fall through */ }
  }
  return false;
}

// email the answers via the apps script (sent as plain text, so the browser doesn't need apps script to allow a pre-check)
async function emailAnswers(body) {
  if (!CONFIG.emailUrl) return false;
  try { const res = await fetch(CONFIG.emailUrl, { method: "POST", body }); return res.ok && (await res.json()).ok === true; }
  catch (e) { return false; }
}

// end screen: if the answers were sent, just thanks; otherwise a download button (CONFIG.downloadAtEnd, or ?debug=1)
async function finish() {
  setProgress(0.98);
  data.finishedAt = new Date().toISOString();
  backup();
  const sending = newCard(); sending.append(el("p", { text: "Saving your answers…" }));
  const trying = Boolean(CONFIG.dataPipeId || CONFIG.saveUrl || CONFIG.emailUrl || (CONFIG.firebase && !DEBUG));
  const saved = trying ? await save() : false;
  data.saved = saved; backup();
  setProgress(1);
  const done = newCard(); done.append(el("h1", { text: "Thank you" }), el("p", { text: "You have completed the study." }));
  if (saved) done.append(el("p", { text: "Your answers have been sent." }));
  if ((CONFIG.downloadAtEnd && !saved) || DEBUG) {
    const file = new Blob([JSON.stringify(data, null, 1)], { type: "application/json" });
    if (DEBUG) done.append(el("p", { class: "small", text: saved ? "(debug) Answers saved." : "(debug) Answers were not sent." }));
    done.append(el("p", { text: "Please download your answers." }),
      el("a", { class: "button", href: URL.createObjectURL(file), download: `study1-${data.participant}.json`, text: "Download answers" }));
  }
  // no link back to prolific on the end screen for now
}

// ---------------------------------------------------------------- run
window.study1 = data;
if (CONFIG.consent) await consent();
if (CONFIG.askId) await askId();
// one task per participant: take the next one from the firebase counter (random if that fails)
if (CONFIG.onePart && !ONLY && CONFIG.firebase && !DEBUG) {
  const task = await nextTask();
  if (task) { blocks = makeBlocks(task); EVENTS = makeEvents(blocks); data.blockOrder = [task]; data.taskFrom = "counter"; }
  else data.taskFrom = "random";
}
if (VIZ) {
  document.body.classList.add("viz");
  const panel = document.querySelector("#vizPanel");
  const { createViz } = await import("./study1_viz.js?v=11");
  viz = createViz(panel, { queries: EVENTS, mapping });
}
if (FULL) {
  await welcome();
  await instructions();
  await practice();
  await check();
  await features();
  if (CONFIG.optionCheck) await optionCheck();
}
await runBlocks();
if (CONFIG.demographics) await demographics();
await finish();
