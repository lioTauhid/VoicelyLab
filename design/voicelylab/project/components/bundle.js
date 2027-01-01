/* @ds-bundle: {"format":4,"namespace":"VoicelyLab","components":[{"name":"Button"},{"name":"IconButton"},{"name":"PlayButton"},{"name":"Waveform"},{"name":"Clip"},{"name":"Select"},{"name":"Check"},{"name":"Segmented"},{"name":"Badge"},{"name":"Progress"},{"name":"Menu"},{"name":"Confirm"},{"name":"VoiceStage"},{"name":"Composer"},{"name":"ModelRow"},{"name":"SampleRow"},{"name":"SampleCard"},{"name":"ScriptBooth"},{"name":"Sidebar"},{"name":"Timeline"}]} */
(function () {
'use strict';
var R = window.React, useState = R.useState, useEffect = R.useEffect, useRef = R.useRef;
// h('div.row.gap3', {props}, ...children): the props may be left out
function h(sel, props) {
  var kids = [].slice.call(arguments, 2);
  if (props && (typeof props !== 'object' || Array.isArray(props) || props.$$typeof)) { kids.unshift(props); props = null; }
  if (typeof sel === 'string' && sel.indexOf('.') > 0) {
    var p = sel.split('.'); sel = p.shift();
    props = Object.assign({}, props, { className: p.concat(props && props.className || []).join(' ') });
  }
  return R.createElement.apply(R, [sel, props].concat(kids));
}
var cx = function () { return [].filter.call(arguments, Boolean).join(' '); };
var clock = function (s) { s = Math.floor(s + .001); return Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2); };
var still = function () { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; };
/** True while the computer asks for less motion; follows the setting when it changes. */
function useStill() {
  var s = useState(still);
  useEffect(function () { var m = window.matchMedia('(prefers-reduced-motion: reduce)'), f = function () { s[1](m.matches); }; m.addEventListener('change', f); return function () { m.removeEventListener('change', f); }; }, []);
  return s[0];
}

/* ---------- icons: 20px, 1.5 stroke, round ends ---------- */
var ICONS = {
  play: '<path fill="currentColor" stroke="none" d="M7 4.6v10.8c0 .5.5.8 1 .5l8-5.4c.4-.2.4-.8 0-1L8 4.1c-.5-.3-1 0-1 .5z"/>',
  pause: '<path fill="currentColor" stroke="none" d="M6 4.5h2.6v11H6zM11.4 4.5H14v11h-2.6z"/>',
  stop: '<rect fill="currentColor" stroke="none" x="5.5" y="5.5" width="9" height="9" rx="1.6"/>',
  trash: '<path d="M4 6h12M8 6V4.2h4V6M5.7 6l.7 9.8h7.2l.7-9.8M8.5 9v4M11.5 9v4"/>',
  clone: '<path d="M3 8v4M6 5v8M9 7v4M12 9v5M15 6.500v9M18 9v4"/>',
  speak: '<path d="M3.500 5h9M3.500 9h6M3.500 13h4M12 10.500v5M14.700 8.500v9M17.400 11v4"/>',
  dub: '<rect x="2.800" y="4" width="14.400" height="12" rx="2"/><path d="M2.800 12.500h14.400M7 8.200v0M9 6.800v2.800M11 7.500v1.400M13 6.800v2.800"/>',
  transcribe: '<path d="M3 7v6M5.700 5v10M8.400 8v4M11.500 6h5.500M11.500 10h5.500M11.500 14h3.500"/>',
  voices: '<circle cx="7.500" cy="7" r="2.700"/><path d="M2.800 16c.4-2.900 2.200-4.400 4.700-4.400s4.300 1.500 4.700 4.400M14 6.500v5M16.700 5v8"/>',
  models: '<path d="M10 3 17 6.500 10 10 3 6.500zM3 10l7 3.500L17 10M3 13.500 10 17l7-3.500"/>',
  settings: '<path d="M3 6h7M14 6h3M3 14h3M10 14h7"/><circle cx="12" cy="6" r="2"/><circle cx="8" cy="14" r="2"/>',
  mic: '<rect x="7.500" y="2.800" width="5" height="9" rx="2.500"/><path d="M4.500 9.500a5.500 5.500 0 0 0 11 0M10 15v2.500"/>',
  file: '<path d="M10 13V4M6.500 7.500 10 4l3.500 3.500M3.500 13v3h13v-3"/>',
  save: '<path d="M10 4v9M6.500 9.500 10 13l3.500-3.500M3.500 13v3h13v-3"/>',
  plus: '<path d="M10 4v12M4 10h12"/>',
  check: '<path d="m4.500 10.500 3.500 3.500 7.500-8"/>',
  down: '<path d="m6 8 4 4 4-4"/>',
  back: '<path d="m12 5-5 5 5 5"/>',
  again: '<path d="M15.800 8A6.200 6.200 0 1 0 16 11.500M16 4v4h-4"/>',
  warn: '<path d="M10 3.500 17.500 16h-15zM10 8v3.500M10 13.700v.1"/>',
  more: '<path d="M5 10h.01M10 10h.01M15 10h.01" stroke-width="2.4"/>',
  chip: '<rect x="5" y="5" width="10" height="10" rx="2"/><path d="M8 2.500V5M12 2.500V5M8 15v2.500M12 15v2.500M2.500 8H5M2.500 12H5M15 8h2.500M15 12h2.500"/>'
};
function Icon(p) {
  return h('svg.ico', { width: p.size || 20, height: p.size || 20, viewBox: '0 0 20 20', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true, dangerouslySetInnerHTML: { __html: ICONS[p.name] } });
}
/** The app icon, as in kontholab/ui/icon.svg, without the empty edge around it. */
var MARK = '<defs><linearGradient id="vl-tile" x1="512" y1="100" x2="512" y2="924" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#0f5f49"/><stop offset="1" stop-color="#042017"/></linearGradient><radialGradient id="vl-glow" cx="400" cy="240" r="600" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#2fe6b6" stop-opacity="0.34"/><stop offset="1" stop-color="#2fe6b6" stop-opacity="0"/></radialGradient><linearGradient id="vl-letter" x1="512" y1="258" x2="512" y2="772" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#c4f5e5"/></linearGradient><linearGradient id="vl-sound" x1="512" y1="258" x2="512" y2="772" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#3df2c4"/><stop offset="1" stop-color="#00b88c"/></linearGradient></defs><rect x="100" y="100" width="824" height="824" rx="186" fill="url(#vl-tile)"/><rect x="100" y="100" width="824" height="824" rx="186" fill="url(#vl-glow)"/><path d="M290 318 L478 712" stroke="url(#vl-letter)" stroke-width="120" stroke-linecap="round" fill="none"/><g fill="url(#vl-sound)"><rect x="551" y="540" width="66" height="232" rx="33"/><rect x="639" y="400" width="66" height="272" rx="33"/><rect x="727" y="258" width="66" height="274" rx="33"/></g>';
function Mark(p) {
  return h('svg', { width: p.size, height: p.size, viewBox: '100 100 824 824', 'aria-hidden': true, dangerouslySetInnerHTML: { __html: MARK } });
}

/* ---------- controls ---------- */
function Button(p) {
  var q = Object.assign({}, p); ['variant', 'icon', 'size', 'wide', 'shortcut', 'children'].forEach(function (k) { delete q[k]; });
  return h('button', Object.assign({ type: 'button' }, q, { className: cx('vl btn', p.variant, p.size, p.wide && 'wide') }), p.icon && h(Icon, { name: p.icon }), p.children, p.shortcut && h('span.kbd', p.shortcut));
}
function IconButton(p) { return h('button', { type: 'button', className: cx('vl ib', p.expanded && 'turn'), 'aria-label': p.label, title: p.label, 'aria-expanded': p.expanded, onClick: p.onClick }, h(Icon, { name: p.icon })); }
function PlayButton(p) { return h('button', { type: 'button', className: cx('vl play', p.size, p.quiet && 'quiet'), 'aria-label': (p.playing ? 'Stop ' : 'Play ') + (p.name || ''), onClick: p.onClick }, h(Icon, { name: p.playing ? 'stop' : 'play', size: p.size === 'lg' ? 30 : 20 })); }

/** Bars that depend only on the seed, so one voice always draws the same shape. */
function bars(seed, n) {
  var out = [], x = seed * 9301 + 49297;
  for (var i = 0; i < n; i++) {
    x = (x * 9301 + 49297) % 233280; var r = x / 233280;
    var phrase = Math.abs(Math.sin((i + seed * 7) / (5 + seed % 4)) * Math.cos((i + seed) / 17));
    out.push(Math.max(.07, Math.min(1, phrase * .75 + r * .35 - (r < .12 ? .4 : 0))));
  }
  return out;
}
function Waveform(p) {
  var box = useRef(null), fit = useState(90), n = p.bars || fit[0];
  useEffect(function () { // one bar every 5px: a wider window shows more bars, never thinner ones
    if (p.bars) return;
    var o = new ResizeObserver(function (e) { fit[1](Math.max(8, Math.floor(e[0].contentRect.width / 5))); });
    o.observe(box.current); return function () { o.disconnect(); };
  }, [p.bars]);
  var a = p.level ? p.level.slice(-n) : bars(p.seed || 1, n), at = p.progress == null ? 1 : p.progress;
  return h('div', { ref: box, className: cx('vl wave', p.tone), style: { height: p.height }, role: 'img', 'aria-label': p.label || 'Waveform' },
    a.map(function (v, i) { return h('i', { key: i, className: i / n < at ? 'on' : '' }, h('b', { style: { height: v * 100 + '%' } })); }));
}
/** Pretends to play: moves from 0 to 1 over `seconds`. The real app feeds it the player's position. Starting one sound stops the one before it. */
var sounding = null;
function usePlay(seconds) {
  var s = useState(null), at = s[0], set = s[1], me = useRef(null);
  if (!me.current) me.current = function () { set(null); };
  var stop = function () { set(null); if (sounding === me.current) sounding = null; };
  useEffect(function () {
    if (at == null) return;
    var t = setTimeout(function () { at >= 1 ? stop() : set(at + .1 / seconds); }, 100);
    return function () { clearTimeout(t); };
  }, [at]);
  useEffect(function () { return function () { if (sounding === me.current) sounding = null; }; }, []);
  return [at, function () { if (at != null) return stop(); if (sounding) sounding(); sounding = me.current; set(0); }];
}
function Clip(p) {
  var pl = usePlay(p.seconds);
  return h('div.vl.row.gap3', h(PlayButton, { playing: pl[0] != null, onClick: pl[1], name: p.name, quiet: p.quiet, size: p.size }),
    h('div.grow', h(Waveform, { seed: p.seed, progress: pl[0], bars: p.bars, height: p.height, tone: p.tone, label: 'Waveform of ' + p.name })),
    h('span.t-cap', clock(pl[0] == null ? p.seconds : pl[0] * p.seconds)));
}
function Select(p) {
  return h('span.vl.sel', p.prefix && h('span.pre', { 'aria-hidden': true }, p.prefix),
    h('select', { 'aria-label': p.label, value: p.value, style: p.prefix && { paddingLeft: 18 + p.prefix.length * 8 }, onChange: function (e) { p.onChange && p.onChange(e.target.value); } }, p.options.map(function (o) { return h('option', { key: o }, o); })), h(Icon, { name: 'down', size: 16 }));
}
function Check(p) {
  return h('label.vl.chk', h('input', { type: 'checkbox', checked: !!p.checked, onChange: function (e) { p.onChange && p.onChange(e.target.checked); } }), h('span.box', h(Icon, { name: 'check', size: 16 })), h('span', { className: p.strong ? 't-label' : '' }, p.children));
}
function Segmented(p) {
  return h('div.vl.seg', { role: 'group', 'aria-label': p.label }, p.options.map(function (o) { return h('button', { key: o, type: 'button', 'aria-pressed': o === p.value, onClick: function () { p.onChange && p.onChange(o); } }, o); }));
}
function Badge(p) { return h('span', { className: cx('vl badge', p.tone) }, p.icon && h(Icon, { name: p.icon, size: 14 }), p.children); }
function Progress(p) { return h('div.vl.bar', { role: 'progressbar', 'aria-label': p.label, 'aria-valuenow': Math.round(p.value * 100), 'aria-valuemin': 0, 'aria-valuemax': 100 }, h('div', { style: { width: p.value * 100 + '%' } })); }
/** The … button: everything that can be done to one thing, out of the way until asked for. With `text` it is a link that opens a list. */
function Menu(p) {
  var O = useState(!!p.open), box = useRef(null), open = O[0], all = function () { return [].slice.call(box.current.querySelectorAll('[role=menuitem]')); };
  useEffect(function () {
    if (!open) return;
    if (!p.open) all()[0].focus();
    var out = function (e) { if (!box.current.contains(e.target)) O[1](false); };
    document.addEventListener('pointerdown', out); return function () { document.removeEventListener('pointerdown', out); };
  }, [open]);
  var key = function (e) {
    if (!open) return;
    if (e.key === 'Tab') O[1](false);
    if (e.key === 'Escape') { O[1](false); box.current.firstChild.focus(); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); var l = all(), i = l.indexOf(document.activeElement); l[(i + (e.key === 'ArrowDown' ? 1 : l.length - 1)) % l.length].focus(); }
  };
  var opener = { 'aria-haspopup': 'menu', 'aria-expanded': open, onClick: function () { O[1](!open); } };
  return h('span', { className: cx('vl menu', p.text && 'left'), ref: box, onKeyDown: key },
    p.text ? h(Button, Object.assign({ variant: 'link', 'aria-label': p.label }, opener), p.text) : h('button.ib', Object.assign({ type: 'button', 'aria-label': p.label, title: p.label }, opener), h(Icon, { name: 'more' })),
    open && h('div.pop', { role: 'menu', 'aria-label': p.label }, p.items.map(function (x) { return h('button', { key: x.name, type: 'button', role: 'menuitem', tabIndex: -1, className: x.danger ? 't-bad' : '', onClick: function () { O[1](false); x.onPick && x.onPick(); } }, x.name); })));
}
/** Asks once, in place, before something is lost. Keep has the focus, so Return never deletes by accident. */
function Confirm(p) {
  return h('div.vl.ask', { role: 'group', 'aria-label': p.text, onKeyDown: function (e) { if (e.key === 'Escape') p.onNo && p.onNo(); } }, h('p', p.text),
    h('div.row', h(Button, { variant: 'danger', onClick: p.onYes }, p.yes || 'Delete'), h(Button, { autoFocus: p.focus !== false, onClick: p.onNo }, 'Keep')));
}
/** One line of speech that can be corrected in place. Return or a click elsewhere keeps the change. */
function Line(p) {
  return h('div.t-tr.edit', { role: 'textbox', 'aria-label': p.label, contentEditable: true, suppressContentEditableWarning: true, spellCheck: false,
    onKeyDown: function (e) { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur(); } },
    onBlur: function (e) { var t = e.currentTarget.textContent.trim(); if (t !== p.text) p.onText(t); } }, p.children || p.text);
}

/* ---------- data ---------- */
var EVERY = 'every';
var MODELS = [
  { id: 'omnivoice', name: 'OmniVoice', speaks: EVERY, langs: 'Bangla, English and 600+ more', short: 'Clearest Bangla, closest voice', lic: 'CC BY-NC 4.0', free: false, size: '3.3 GB', took: 38, words: 97, seconds: 14, match: .81, seed: 31, ready: true },
  { id: 'chatterbox-bn', name: 'Chatterbox Bangla', speaks: ['Bangla'], langs: 'Bangla', short: 'Made for Bangla, nearly as close', lic: 'MIT', free: true, size: '3.5 GB', took: 24, words: 91, seconds: 13, match: .76, seed: 47, ready: true },
  { id: 'qwen3-tts-bn', name: 'Qwen3-TTS Bangla', speaks: ['Bangla'], langs: 'Bangla, Hindi and 9 more', short: 'As close as OmniVoice, much faster', lic: 'Apache 2.0', free: true, size: '2.7 GB', took: 12, words: 94, seconds: 14, match: .84, seed: 116, ready: true },
  { id: 'fish-s2', name: 'Fish Audio S2 Pro', speaks: EVERY, langs: 'Bangla, English and 80+ more', short: 'Close voice, the slowest one', lic: 'Fish Audio Research License', free: false, size: '6.4 GB', took: 71, words: 84, seconds: 15, match: .72, seed: 58, ready: true },
  { id: 'zonos3', name: 'ZONOS3 Mini', speaks: EVERY, langs: 'Bangla, English and 41 more', short: 'Four times as fast as OmniVoice', lic: 'Apache 2.0', free: true, size: '2.0 GB', took: 9, words: 88, seconds: 13, match: .69, seed: 63, ready: false },
  { id: 'chatterbox-en', name: 'Chatterbox', speaks: ['English'], langs: 'English', short: 'Closest voice in English', lic: 'MIT', free: true, size: '3.2 GB', took: 19, words: 98, seconds: 8, match: .84, seed: 71, ready: true },
  { id: 'voxcpm2', name: 'VoxCPM2', speaks: ['English'], langs: 'English, Hindi and 28 more', short: 'Close voice, clear English', lic: 'Apache 2.0', free: true, size: '3.6 GB', took: 26, words: 96, seconds: 8, match: .77, seed: 82, ready: true },
  { id: 'qwen3-tts', name: 'Qwen3-TTS', speaks: ['English'], langs: 'English, Chinese and 8 more', short: 'Clear English, faster than OmniVoice', lic: 'Apache 2.0', free: true, size: '2.7 GB', took: 13, words: 98, seconds: 8, match: .75, seed: 127, ready: true },
  { id: 'pocket', name: 'Pocket TTS', speaks: ['English'], langs: 'English', short: 'Small and very fast, partly alike', lic: 'CC BY 4.0', free: true, size: '500 MB', took: 4, words: 93, seconds: 7, match: .49, seed: 94, ready: true },
  { id: 'openvoice', name: 'OpenVoice V2', speaks: ['English'], langs: 'English', short: 'Small and fast, slightly alike', lic: 'MIT', free: true, size: '343 MB', took: 5, words: 95, seconds: 7, match: .41, seed: 105, ready: true }
];
var model = function (id) { return MODELS.filter(function (m) { return m.id === id; })[0]; };
var guess = function (text) { return /[\u0980-\u09ff]/.test(text) || !/[a-z]/i.test(text) ? 'Bangla' : 'English'; };
var voiceNames = function (p) { return p.voices.length ? p.voices.map(function (v) { return v.name; }) : ['No voice yet']; };
var speaks = function (m, l) { return m.speaks === EVERY || m.speaks.indexOf(l) >= 0; };
var near = function (v) { return v >= .7 ? 'very close' : v >= .54 ? 'close' : v >= .36 ? 'partly alike' : 'not alike'; };
var VOICES = [
  { id: 'v1', name: 'My voice', seed: 12, seconds: 13, lang: 'Bangla', used: 'Today', noise: true, words: 'আজকের এই প্রযুক্তি সময়ে আমাদের জীবনকে প্রতিনিয়ত পরিবর্তন করে দিচ্ছে বিশেষ করে আর্টিফিশিয়াল ইন্টেলিজেন্স' },
  { id: 'v2', name: 'Class narrator', seed: 25, seconds: 11, lang: 'Bangla', used: 'Yesterday', words: 'আজ সকালে হালকা বৃষ্টি হচ্ছিল, তাই ছাতা নিয়ে বের হলাম।' },
  { id: 'v3', name: 'Studio English', seed: 38, seconds: 9, lang: 'English', used: '21 Dec', words: 'This morning I walked to the market while it was still quiet.' },
  { id: 'v4', name: 'Story voice', seed: 51, seconds: 14, lang: 'Bangla', used: '18 Dec', words: 'মোড়ের দোকানে গরম চা খেয়ে মনটা একদম ভালো হয়ে গেল।' }
];
var TEXT = {
  Bangla: 'সুপ্রিয় শিক্ষার্থীরা, আজকের ক্লাসে তোমাদের সবাইকে স্বাগতম। আজ আমরা আমাদের মাতৃভাষা বাংলার জন্ম ও ক্রমবিকাশের ইতিহাস নিয়ে সংক্ষিপ্তভাবে আলোচনা করব।',
  English: 'I never said these words. A computer made them from a few seconds of my voice. Does it sound like me?'
};
VOICES.forEach(function (v) { v.heard = v.words; });
var BUILTIN = { id: 'v0', name: 'Built-in voice', seed: 44, seconds: 10, lang: 'English', used: 'Now', words: 'This morning I walked to the market while it was still quiet.', heard: 'This morning I walked to the market while it was still quiet.' };
var RUNS = [
  { id: 'r2', text: TEXT.Bangla, voice: VOICES[0], models: ['omnivoice', 'chatterbox-bn', 'fish-s2'], when: '27 Dec, 17:02' },
  { id: 'r1', text: 'আর ১৯৫২ সালের একুশে ফেব্রুয়ারি এই ভাষার জন্যই মানুষ প্রাণ দিয়েছিল।', voice: VOICES[1], models: ['omnivoice', 'chatterbox-bn'], when: '26 Dec, 21:40' }
];
var SCRIPTS = {
  Bangla: 'আজ সকালে ঝিরঝির বৃষ্টি হচ্ছিল, তাই ছাতা নিয়ে বের হলাম। হঠাৎ দেখি, ভিড়ের মধ্যে পুরোনো এক বন্ধু দাঁড়িয়ে আছে! সে হেসে জিজ্ঞেস করল, এই বৃষ্টিতে কোথায় যাচ্ছ? তারপর দুজনে গল্প করতে করতে ঘরে ফিরলাম।',
  English: 'This morning I walked to the market while it was still quiet. Then I saw an old friend by the bridge, for the first time in years! She laughed and asked, where are you going with that umbrella? So we took the long way home.'
}, READING = 15, BEST = '15 to 20 seconds';

/* ---------- composites ---------- */
function VoiceStage(p) {
  var v = p.voice, o = useState(false), L = useState(false), pl = usePlay(v.seconds);
  var fill = function () { L[1](true); setTimeout(function () { L[1](false); p.onWords(v.heard); }, 900); };
  return h('section.vl.stage', { 'aria-label': 'Selected voice' },
    h('div.row', h('h1.grow.clip', v.name), h(Button, { variant: 'link', onClick: function () { o[1](!o[0]); }, 'aria-expanded': o[0] }, o[0] ? 'Hide words' : 'Show words'), h(Button, { icon: 'mic', onClick: p.onNew }, 'New voice')),
    h('div.row.gap4', h(PlayButton, { size: 'lg', playing: pl[0] != null, onClick: pl[1], name: v.name }), h('div.grow', h(Waveform, { seed: v.seed, progress: pl[0], height: 72, label: 'Waveform of ' + v.name }))),
    h('div.row.gap4', h('span.t-cap', clock(pl[0] == null ? v.seconds : pl[0] * v.seconds) + ' · ' + v.lang),
      v.words.trim() ? h('span.t-cap.t-good.row', h(Icon, { name: 'check', size: 16 }), 'Words filled in') : h('span.t-cap.t-warn.row', h(Icon, { name: 'warn', size: 16 }), 'Words missing'),
      h('span.grow'), h(Check, { checked: p.clean, onChange: p.onClean }, 'Clean up background noise')),
    o[0] && h('div', { style: { display: 'grid', gap: 6 } }, h('label.lab', 'Words spoken in this clip', h('textarea.field', { rows: 2, value: v.words, onChange: function (e) { p.onWords(e.target.value); } })),
      h('div.row', h('span.t-cap.grow', 'Correct anything that differs from the clip. Some models need these words.'), h(Button, { variant: 'link', style: { marginRight: -8 }, disabled: L[0], onClick: fill }, L[0] ? 'Listening…' : 'Fill in for me'))));
}
var FEELINGS = { Happy: 'happy', Sad: 'sad', Angry: 'angry', Whisper: 'whisper', 'Normal again': 'normal' };
/** Puts a mark where the cursor is, for all that follows. With words selected only those get the feeling, and then it goes on as before. */
function mark(text, from, to, feeling) {
  var before = text.slice(0, from), words = text.slice(from, to).trim(), after = text.slice(to), was = (before.match(/\[(happy|sad|angry|whisper|normal)\]/g) || ['[normal]']).pop();
  if (words && after.trim()) words += ' ' + was + (/^\s/.test(after) ? '' : ' ');
  return before + (/\S$/.test(before) ? ' ' : '') + '[' + feeling + '] ' + words + after;
}
/** The text and all that is done with it. The line above the button counts, or says what is missing. */
function Composer(p) {
  var langs = ['Detected: ' + guess(p.text), 'Bangla', 'English'], n = p.text.trim().length, box = useRef(null);
  var add = function (what) { return h('span.w', h('span.long', 'Add a '), what); }; // in a narrow card only the last word stays
  var put = function (f) { var b = box.current; p.onText(mark(p.text, b.selectionStart, b.selectionEnd, f)); b.focus(); };
  return h('section.vl.panel.comp', { 'aria-label': 'Text to speak' },
    h('textarea', { ref: box, 'aria-label': 'Text to speak', value: p.text, placeholder: 'Type or paste what the voice should say', onChange: function (e) { p.onText(e.target.value); } }),
    h('div.under', h('span.t-cap.note', p.hint || n + (n === 1 ? ' character' : ' characters')),
      h('div.row', h(Select, { label: 'Language', value: p.lang || langs[0], options: langs, onChange: function (l) { p.onLang(l === langs[0] ? null : l); } }),
        h(Select, { label: 'Speed', prefix: 'Speed', value: p.speed, options: ['Slow', 'A little slower', 'Normal', 'A little faster', 'Fast'], onChange: p.onSpeed }),
        h('span.links', h(Button, { variant: 'link', onClick: function () { p.onText(p.text + ' [pause 1s] '); }, 'aria-label': 'Add a pause' }, add('pause')),
          h(Menu, { label: 'Add a feeling', text: add('feeling'), items: Object.keys(FEELINGS).map(function (name) { return { name: name, onPick: function () { put(FEELINGS[name]); } }; }) }))),
      p.onStop ? h(Button, { icon: 'stop', onClick: p.onStop }, 'Stop')
        : h(Button, { variant: 'primary', disabled: !!p.hint, shortcut: /Mac|iP/.test(navigator.platform) ? '⌘ Return' : 'Ctrl+Enter', onClick: p.onGenerate }, p.samples > 1 ? 'Generate ' + p.samples + ' samples' : 'Generate')));
}
function ModelRow(p) {
  var m = p.model;
  return h('div.vl.model', h('div.row', m.ready ? h('div.grow', h(Check, { checked: p.checked, onChange: p.onChange, strong: true }, m.name)) : h('span.grow.t-label', { style: { paddingLeft: 30 } }, m.name),
    !m.ready && p.progress == null && h(Button, { icon: 'save', onClick: p.onDownload, 'aria-label': 'Download ' + m.name + ', ' + m.size }, m.size)),
    h('span.t-cap', m.short), !m.free && h('span.t-cap', 'Not for commercial use'),
    p.progress != null && !m.ready && h(R.Fragment, null, h(Progress, { value: p.progress, label: 'Downloading ' + m.name }), h('span.t-cap', Math.round(p.progress * 100) + '% of ' + m.size)));
}
/** What one model made. The number comes first, because the user picks a sample, not a model. */
function SampleRow(p) {
  var m = p.model, d = p.progress, name = 'Sample ' + p.n + ' (' + m.name + ')', title = h('span.samp.clip', { title: name }, h('b', 'Sample ' + p.n), ' (' + m.name + ')');
  if (p.stopped) return h('div.vl.sample', h('div.row', title, h('span.grow'), h('span.t-cap', 'Stopped')));
  if (d != null && d < 1) return h('div.vl.sample', h('div.row', title, h('span.grow'), h('span.t-cap', d <= 0 ? 'Waiting' : 'Speaking… ' + Math.round(d * 100) + '%, about ' + clock(Math.max(1, m.took * (1 - d))) + ' left')), h(Progress, { value: Math.max(0, d), label: name }));
  if (p.failed) return h('div.vl.sample', h('div.row', title, h('span.grow'), h(Badge, { tone: 'bad', icon: 'warn' }, 'Failed')), h('div.row', h('span.grow', p.failed), h(Button, { icon: 'again', 'aria-label': 'Try again, ' + name }, 'Try again')));
  return h('div.vl.sample', h('div.row.top', title, p.best && h(Badge, { tone: 'good', icon: 'check' }, 'Closest voice'), h('span.grow'),
      h('span.t-cap.scores', { title: 'Two recordings of one person score about 0.8, two different people about 0.1.\nThe scores are only a guide: your ears decide.' }, 'Voice match ' + m.match.toFixed(2) + ', ' + near(m.match) + ' · Words ' + m.words + '% right')),
    h('div.row', h('div.grow', h(Clip, { seed: m.seed, seconds: m.seconds, name: name, height: 44, quiet: !p.best })), h(Button, { icon: 'save', 'aria-label': 'Save as… ' + name }, 'Save as…')));
}
/** One text in one voice, with the samples made from it. It keeps the voice it was made with, whichever voice is selected now. */
function SampleCard(p) {
  var r = p.run, v = r.voice, busy = r.at != null, A = useState(false), open = p.open !== false;
  var list = r.models.map(model), made = busy ? [] : list.filter(function (m, i) { return r.stopped == null || i + 1 <= r.stopped; }), n = made.length;
  var best = made.length > 1 && made.slice().sort(function (a, b) { return b.match - a.match; })[0];
  return h('article.vl.panel.lines.samples', { 'aria-label': 'Samples in ' + v.name + ', ' + r.when },
    h('div.runh', A[0] ? h(Confirm, { text: n > 1 ? 'Delete these ' + n + ' samples?' : 'Delete this sample?', onYes: p.onDelete, onNo: function () { A[1](false); } })
      : h('div.row', h('div.grow', h('div.clip', { title: r.text }, r.text), h('div.t-cap', v.name + ' · ' + r.when + (open ? '' : ' · ' + (n ? n + (n > 1 ? ' samples' : ' sample') : 'stopped')))),
        !busy && h(IconButton, { icon: 'trash', label: n > 1 ? 'Delete these samples' : 'Delete this sample', onClick: function () { n ? A[1](true) : p.onDelete(); } }),
        p.onToggle && h(IconButton, { icon: 'down', expanded: open, label: open ? 'Hide these samples' : 'Show these samples', onClick: p.onToggle }))),
    open && list.map(function (m, i) { return h(SampleRow, { key: m.id + busy, n: i + 1, model: m, best: m === best, stopped: !busy && made.indexOf(m) < 0, progress: busy ? Math.max(0, Math.min(1, r.at - i)) : null }); }));
}
function Sidebar(p) {
  var item = function (id, icon, name) { return h('button', { key: id, type: 'button', 'aria-current': p.screen === id ? 'page' : null, onClick: function () { p.go(id); } }, h(Icon, { name: icon }), name); };
  return h('aside.vl.side', h('div', h('div.lights', { 'aria-hidden': true }, h('span'), h('span'), h('span')), h('div.brand', h(Mark, { size: 28 }), 'VoicelyLab')),
    h('nav.nav', { 'aria-label': 'Main' }, item('clone', 'clone', 'Clone'), item('speak', 'speak', 'Read long text'), item('dub', 'dub', 'Dub a video'), item('transcribe', 'transcribe', 'Transcribe')),
    h('div.vlist', h('h3', 'Your voices'), p.voices.map(function (v) {
      return h('button.vrow', { key: v.id, type: 'button', 'aria-pressed': p.screen === 'clone' && v.id === p.voice, onClick: function () { p.pick(v.id); } }, h('span.mini', h(Waveform, { seed: v.seed, bars: 8 })), h('span.clip', v.name));
    }), h('button.vrow', { type: 'button', 'aria-pressed': p.screen === 'new', onClick: function () { p.go('new'); } }, h('span.mini', { style: { display: 'grid', placeItems: 'center' } }, h(Icon, { name: 'plus' })), 'New voice')),
    h('nav.nav', { 'aria-label': 'Library' }, item('voices', 'voices', 'All voices'), item('models', 'models', 'Models'), item('settings', 'settings', 'Settings')));
}

/* ---------- screens ---------- */
function CloneScreen(p) {
  var v = p.voice, L = useState(null), T = useState(TEXT[v.lang]), S = useState('Normal'), C = useState(!!v.noise);
  var K = useState({ omnivoice: 1, 'chatterbox-bn': 1, 'chatterbox-en': 1, 'fish-s2': 1 }), F = useState(true), W = useState(true), D = useState(null), Z = useState(false), O = useState(false), E = useState({});
  var top = useRef(null), lang = L[0] || guess(T[0]), runs = p.runs, busy = runs.length > 0 && runs[0].at != null;
  useEffect(function () { L[1](null); T[1](TEXT[v.lang]); C[1](!!v.noise); }, [v.id]);
  useEffect(function () { if (D[0] == null || Z[0]) return; var t = setTimeout(function () { D[0] >= 1 ? Z[1](true) : D[1](D[0] + .03); }, 90); return function () { clearTimeout(t); }; }, [D[0]]);
  var list = MODELS.map(function (m) { return m.id === 'zonos3' ? Object.assign({}, m, { ready: Z[0] }) : m; });
  var can = list.filter(function (m) { return speaks(m, lang); }), not = list.filter(function (m) { return !speaks(m, lang); });
  var use = can.filter(function (m) { return m.ready && K[0][m.id]; });
  var hint = !T[0].trim() ? 'Type something for the voice to say.' : !use.length ? 'Tick at least one model.' : '';
  var setLang = function (l) { L[1](l); if (l && (T[0] === TEXT.Bangla || T[0] === TEXT.English)) T[1](TEXT[l]); };
  var go = function () { p.generate(v, use.map(function (m) { return m.id; }), T[0].trim()); setTimeout(show, 60); };
  // The page moves no more than the new samples need, each 38px taller once it is there, and never past the text, where Stop is.
  var show = function () {
    var card = top.current && top.current.querySelector('.samples'); if (!card) return;
    var view = top.current.closest('.scroll'), edge = view.getBoundingClientRect(), text = view.querySelector('.comp').getBoundingClientRect();
    var need = card.getBoundingClientRect().bottom + 38 * use.length + 16 - edge.bottom;
    view.scrollBy({ top: Math.min(Math.max(0, need), text.top - 16 - edge.top), behavior: still() ? 'auto' : 'smooth' });
  };
  useEffect(function () {
    var f = function (e) { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && !busy && !hint) { e.preventDefault(); go(); } };
    window.addEventListener('keydown', f); return function () { window.removeEventListener('keydown', f); };
  });
  return h('div.studio',
    h('div.scroll', h('div.stack',
      h(VoiceStage, { key: v.id, voice: v, clean: C[0], onClean: C[1], onWords: function (w) { p.edit(v.id, { words: w }); }, onNew: function () { p.go('new'); } }),
      h(Composer, { text: T[0], onText: T[1], lang: L[0], onLang: setLang, speed: S[0], onSpeed: S[1], samples: use.length, hint: busy ? '' : hint, onGenerate: go, onStop: busy ? p.stop : null }),
      h('section.runs', { ref: top, 'aria-label': 'Generated samples' }, h('h2.t-heading', 'Generated samples'),
        h('p.sr', { 'aria-live': 'polite' }, busy ? 'Speaking sample ' + (Math.floor(runs[0].at) + 1) + ' of ' + runs[0].models.length : ''),
        runs.length ? h(SampleCard, { key: runs[0].id, run: runs[0], onDelete: function () { p.forget(runs[0].id); } })
          : h('div.drop', h('div.t-label', 'Your samples appear here'), h('div.t-cap', 'Every ticked model speaks the same text, so you can compare them.')),
        runs.length > 1 && h('h2.t-heading', { style: { marginTop: 14 } }, 'Earlier'),
        runs.slice(1).map(function (r) { return h(SampleCard, { key: r.id, run: r, open: !!E[0][r.id], onToggle: function () { var o = Object.assign({}, E[0]); o[r.id] = !o[r.id]; E[1](o); }, onDelete: function () { p.forget(r.id); } }); })))),
    h('aside.insp', { 'aria-label': 'Models' },
      h('div.in', h('div.row', h('h2.t-heading.grow', 'Models'), h('span.t-cap', 'for ' + lang)), h('p.t-cap', 'Each ticked model makes one sample.'),
        h('div.lines', can.map(function (m) { return h(ModelRow, { key: m.id, model: m, checked: !!K[0][m.id], progress: m.id === 'zonos3' ? D[0] : null, onDownload: function () { D[1](0); }, onChange: function (on) { var k = Object.assign({}, K[0]); k[m.id] = on; K[1](k); } }); })),
        not.length > 0 && h('div', { style: { borderTop: '1px solid var(--line)', paddingTop: 8 } }, h(Button, { variant: 'link', style: { marginLeft: -8 }, 'aria-expanded': O[0], onClick: function () { O[1](!O[0]); } }, not.length + (O[0] ? ' that do not speak ' : ' more do not speak ') + lang), O[0] && not.map(function (m) { return h('div.t-cap', { key: m.id, style: { padding: '4px 0' } }, m.name + ' · ' + m.langs); }))),
      h('div.foot', h(Check, { checked: F[0], onChange: F[1] }, 'Studio finish'), h(Check, { checked: W[0], onChange: W[1] }, 'Speak unclear parts again'))));
}

/** The largest letters in which all of the text is in sight, with some room left. */
function useFit(text) {
  var box = R.useRef(null);
  R.useLayoutEffect(function () {
    function fit() { var words = box.current.firstChild; [30, 26, 22, 18].some(function (px) { words.style.fontSize = px + 'px'; return words.offsetHeight <= .85 * box.current.clientHeight; }); }
    fit(); var seen = new ResizeObserver(fit); seen.observe(box.current); seen.observe(box.current.firstChild);
    return function () { seen.disconnect(); };
  }, [text]);
  return box;
}
function ScriptBooth(p) {
  var words = SCRIPTS[p.lang].split(' '), on = p.seconds != null, said = on ? Math.floor(p.seconds * words.length / READING) : 0, box = useFit(p.lang), loud = on && bars(9, 400);
  var level = Array.from({ length: 300 }, function (_, i) { var k = on ? Math.floor(p.seconds * 10) - 299 + i : -1; return k < 0 ? .05 : loud[k % 400]; }); // the newest is on the right
  return h('section.vl.booth', h('div.row', h('span.grow.t-label', on ? 'Read at your normal pace' : 'Read this aloud'), !on && h(Segmented, { label: 'Script language', options: ['Bangla', 'English'], value: p.lang, onChange: p.onLang })),
    h('div.words', { ref: box }, h('p.t-script', words.map(function (w, i) { return h('span', { key: i, className: i < said ? 'said' : '' }, w + ' '); }))),
    h(Waveform, { level: level, tone: on ? 'live' : 'source', label: on ? 'Microphone level' : 'Microphone is off' }),
    h('div.row.gap4', h('button.rec', { type: 'button', 'aria-label': on ? 'Stop recording' : 'Record', onClick: p.onRecord }, h(Icon, { name: on ? 'stop' : 'mic', size: 34 })),
      h('div.grow', h('div.t-heading', on ? 'Recording, ' + clock(p.seconds) : 'Record'), h('div.t-cap', !on ? 'Takes about 15 seconds' : p.seconds < 10 ? 'Keep going. ' + BEST + ' is best.' : p.seconds < 20 ? 'Enough for a good clone. Stop when you finish the text.' : 'That is all it needs. It will end with your last whole sentence.'))));
}
function NewVoiceScreen(p) {
  var S = useState(null), L = useState('Bangla'), G = useState(null), N = useState(p.first ? 'My voice' : 'My voice 2'), W = useState(''), OK = useState(false), C = useState(false);
  useEffect(function () { if (S[0] == null) return; if (S[0] >= 30) { stop(); return; } var t = setTimeout(function () { S[1](S[0] + .1); }, 100); return function () { clearTimeout(t); }; }, [S[0]]);
  function stop() { // the clip ends with the last whole sentence that was read
    var all = SCRIPTS[L[0]], upto = Math.min(1, S[0] / READING) * all.length, read = '';
    all.match(/[^।.!?]+[।.!?]\s*/g).forEach(function (one) { if ((read + one).trim().length <= upto + 1) read += one; });
    G[1]({ seconds: Math.max(1, Math.round(read ? read.length / all.length * READING : S[0])), cut: !!read && read.length < all.length });
    W[1](read.trim() || all.slice(0, all.indexOf(' ', upto))); C[1](false); S[1](null);
  }
  function open() { G[1]({ seconds: 13, noise: true }); N[1]('Recording 1227'); W[1](VOICES[0].words); C[1](true); }
  var got = G[0], tips = !got ? [['check', BEST + ' is best'], ['check', 'A quiet room, no fan or music'], ['check', 'One person, speaking normally']]
    : [got.noise ? ['warn', 'Some noise, so cleaning is on'] : ['check', 'Quiet room, no noise behind the voice'], got.seconds < 10 ? ['warn', 'Only ' + got.seconds + ' s. ' + BEST + ' gives a closer voice.'] : ['check', got.seconds + (got.cut ? ' s, up to your last whole sentence' : ' s, a good length')], ['check', 'Loud enough, never distorted']];
  return h(R.Fragment, null, h('header.head', !p.first && h(IconButton, { icon: 'back', label: 'Back to Clone', onClick: function () { p.go('clone'); } }), h('h1.t-title', got ? 'Check your new voice' : p.first ? 'Add your voice' : 'New voice')),
    h('div.new', !got ? h(ScriptBooth, { lang: L[0], onLang: L[1], seconds: S[0], onRecord: function () { S[0] == null ? S[1](0) : stop(); } })
      : h('section.panel', { style: { padding: 24, display: 'grid', gap: 18, alignContent: 'start', overflow: 'auto' } },
        h('label.lab', 'Voice name', h('input.field', { value: N[0], onChange: function (e) { N[1](e.target.value); } })),
        h('div.stage', h(Clip, { seed: 77, seconds: got.seconds, name: 'your recording', size: 'lg', height: 72 })),
        h('label.lab', 'Words spoken in this clip', h('textarea.field.grows', { value: W[0], onChange: function (e) { W[1](e.target.value); } }), h('span.t-cap', 'Correct anything that differs from the clip.')),
        h(Check, { checked: C[0], onChange: C[1] }, 'Clean up background noise'),
        h(Check, { checked: OK[0], onChange: OK[1] }, 'This is my voice, or I have permission to use it'),
        h('div.row', h(Button, { variant: 'primary', size: 'lg', disabled: !OK[0] || !N[0].trim(), onClick: function () { p.add({ id: 'v' + Date.now(), name: N[0].trim(), seed: 77, seconds: got.seconds, lang: guess(W[0]), used: 'Now', noise: C[0], words: W[0], heard: W[0] }); } }, 'Save voice'), h(Button, { size: 'lg', icon: 'again', onClick: function () { G[1](null); } }, 'Record again')),
        !OK[0] && h('span.t-cap', 'Tick the permission line to save.')),
      h('div', { style: { display: 'grid', gap: 16, alignContent: 'start' } },
        !got && h('div.drop', h(Icon, { name: 'file', size: 28 }), h('div.t-label', 'Drop a recording here'), h('div.t-cap', 'WAV, MP3, M4A or a video'), h(Button, { disabled: S[0] != null, onClick: open }, 'Choose audio file…')),
        p.first && !got && h(Button, { variant: 'link', disabled: S[0] != null, onClick: function () { p.add(BUILTIN); } }, 'Or try it with a built-in voice'),
        h('div.panel.tips', h('h2.t-heading', got ? 'This recording' : 'For a close clone'), tips.map(function (t) { return h('div.row', { key: t[1] }, h('span', { className: t[0] === 'warn' ? 't-warn' : 't-good' }, h(Icon, { name: t[0] })), h('span', t[1])); })),
        h('p.t-cap', 'Recordings stay on this computer. Only clone your own voice, or one you have permission to use.'))));
}

var BLOCKS = [
  { t: 'বাংলা ভাষার জন্ম হয়েছে হাজার বছরেরও বেশি আগে। এর সবচেয়ে পুরোনো নিদর্শন চর্যাপদ।', v: 'Class narrator', s: 9, seed: 14 },
  { t: 'মধ্যযুগে মঙ্গলকাব্য আর বৈষ্ণব পদাবলি বাংলাকে সাধারণ মানুষের ভাষা করে তোলে।', v: 'Class narrator', s: 8, seed: 22 },
  { t: 'দাদু বলতেন, ভাষা নদীর মতো। যত দূর যায়, তত নতুন জল মেশে।', v: 'Story voice', s: 7, seed: 36 },
  { t: 'আর ১৯৫২ সালের একুশে ফেব্রুয়ারি এই ভাষার জন্যই মানুষ প্রাণ দিয়েছিল।', v: 'Class narrator', s: null, seed: 41 }
];
function Block(p) {
  var x = p.block, pl = usePlay(x.s || 1), at = p.names.indexOf(x.v);
  return h('div', { className: cx('blk', p.current && 'cur'), onClick: p.onPick, onFocus: p.onPick },
    x.s ? h(PlayButton, { quiet: true, playing: pl[0] != null, onClick: pl[1], name: 'paragraph ' + p.n }) : h('span', { style: { display: 'grid', placeItems: 'center', width: 40, height: 40, color: 'var(--ink-muted)' } }, h(Icon, { name: 'speak' })),
    h('div', h('textarea', { 'aria-label': 'Paragraph ' + p.n, rows: 1, value: x.t, placeholder: 'Type or paste a paragraph', onChange: function (e) { p.onEdit({ t: e.target.value, s: null }); } }),
      h('div.row', x.s ? h('div', { style: { width: 220 } }, h(Waveform, { seed: x.seed, height: 24, progress: pl[0] })) : null, h('span.t-cap', x.s ? clock(pl[0] == null ? x.s : pl[0] * x.s) : 'Not spoken yet'))),
    h('div.row', h(Select, { label: 'Voice for paragraph ' + p.n, value: p.names[Math.max(0, at)], options: p.names, onChange: function (v) { p.onEdit({ v: v, s: null }); } }), h(IconButton, { icon: 'again', label: 'Speak this paragraph again', onClick: function () { p.onEdit({ s: 8, seed: x.seed + 3 }); } })));
}
function SpeakScreen(p) {
  var B = useState(BLOCKS), cur = useState(2), b = B[0], names = voiceNames(p);
  var left = b.filter(function (x) { return x.s == null && x.t.trim(); }).length, total = b.reduce(function (a, x) { return a + (x.s || 0); }, 0), pl = usePlay(total || 1);
  return h(R.Fragment, null, h('header.head', h('h1.t-title.grow', 'Read long text'), h(Button, { icon: 'file' }, 'Open text file…'), h(Button, { variant: 'primary', disabled: !left, onClick: function () { B[1](b.map(function (x) { return x.s || !x.t.trim() ? x : Object.assign({}, x, { s: 8 }); })); } }, left ? 'Speak ' + left + (left > 1 ? ' paragraphs' : ' paragraph') : 'All spoken')),
    h('div.scroll', h('div.panel.lines', b.map(function (x, i) {
      return h(Block, { key: i, n: i + 1, block: x, names: names, current: i === cur[0], onPick: function () { cur[1](i); }, onEdit: function (o) { B[1](b.map(function (y, k) { return k === i ? Object.assign({}, y, o) : y; })); } });
    })), h('div', { style: { paddingTop: 12 } }, h(Button, { variant: 'link', icon: 'plus', style: { marginLeft: -8 }, onClick: function () { B[1](b.concat({ t: '', v: 'Class narrator', s: null, seed: 60 + b.length })); cur[1](b.length); } }, 'Add a paragraph'))),
    h('footer.dock', h(PlayButton, { playing: pl[0] != null, onClick: pl[1], name: 'everything' }), h('div.grow', h(Waveform, { seed: 14, height: 36, progress: pl[0] })), h('span.t-cap', clock(pl[0] == null ? total : pl[0] * total)), h(Button, { icon: 'save' }, 'Save as…')));
}

var SEGS = [
  { a: 0, b: 4.2, w: 1, o: 'Good tea starts with fresh, cold water.', t: 'ভালো চায়ের শুরু হয় টাটকা ঠান্ডা পানি দিয়ে।' },
  { a: 4.6, b: 9.1, w: 1, o: 'Bring it to a boil, then add the leaves.', t: 'পানি ফুটে উঠলে তারপর পাতা দিন।' },
  { a: 9.6, b: 12.8, w: 2, o: 'How long do you leave it?', t: 'কতক্ষণ রাখবেন?', },
  { a: 13.2, b: 18.4, w: 1, o: 'Three minutes. Any longer and it turns bitter.', t: 'তিন মিনিট। এর বেশি রাখলে চা তেতো হয়ে যায়।', long: true },
  { a: 19, b: 23.4, w: 2, o: 'And the milk goes in last?', t: 'আর দুধ কি সবার শেষে?' }
];
function Timeline(p) {
  var end = p.length, pc = function (x) { return x / end * 100 + '%'; };
  var lane = function (key, name, tone, items, icon) {
    return h('div.trk', { key: key }, h('span.row.t-label', h(Icon, { name: icon, size: 16 }), h('span.clip', name)), h('div.lane', items.map(function (s, i) {
      return h('button', { key: i, type: 'button', className: cx('clipb', p.current === s.i && tone !== 'source' && 'cur'), 'aria-label': name + ', ' + clock(s.a) + ' to ' + clock(s.b), style: { left: pc(s.a), width: pc(s.b - s.a) }, onClick: function () { s.i != null && p.onPick && p.onPick(s.i); } }, h(Waveform, { seed: 5 + i * 9 + (tone === 'second' ? 3 : 0), tone: tone }));
    })));
  };
  var by = function (w) { return p.segments.map(function (s, i) { return Object.assign({ i: i }, s); }).filter(function (s) { return s.w === w; }); };
  return h('section.vl.tl', { 'aria-label': 'Timeline' }, h('div.ruler', [0, 1, 2, 3, 4].map(function (i) { return h('span.t-cap', { key: i }, clock(end * i / 4)); })),
    lane('o', 'Original', 'source', [{ a: 0, b: end }], 'dub'), lane(1, p.names[0], '', by(1), 'voices'), lane(2, p.names[1], 'second', by(2), 'voices'),
    h('div.needle', { style: { left: 'calc(172px + (100% - 196px) * ' + p.at / end + ')' } }));
}
function DubScreen(p) {
  var cur = useState(3), snd = useState('Dub'), G = useState(SEGS), pl = usePlay(24), V = useState(['My voice', 'Studio English']), names = voiceNames(p), segs = G[0], s = segs[cur[0]], at = pl[0] != null ? pl[0] * 24 : s.a + 1.4;
  useEffect(function () { if (pl[0] == null) return; var i = segs.findIndex(function (x) { return at >= x.a && at <= x.b; }); if (i >= 0) cur[1](i); }, [pl[0]]);
  var put = function (i, o) { G[1](segs.map(function (x, k) { return k === i ? Object.assign({}, x, o) : x; })); };
  var who = function (i, name) { return h('div.row', { key: i }, h('span', { style: { width: 10, height: 10, borderRadius: 5, background: i ? 'var(--speaker-2)' : 'var(--wave-clone)' } }), h('span.grow.t-label', name), h(Select, { label: 'Voice for ' + name, value: names[Math.max(0, names.indexOf(V[0][i]))], options: names, onChange: function (x) { var n = V[0].slice(); n[i] = x; V[1](n); } })); };
  return h(R.Fragment, null, h('header.head', h('div.grow', h('h1.t-title', 'Dub a video'), h('div.t-cap', 'making-tea.mp4 · 0:24')), h('span.t-label', 'English to'), h(Select, { label: 'Dub into', value: 'Bangla', options: ['Bangla', 'Hindi', 'Arabic'] }), h(Button, { variant: 'primary', icon: 'save' }, 'Export video')),
    h('div.dub', h('div.stack', { style: { alignContent: 'start' } },
        h('div.film', h('svg', { viewBox: '0 0 348 196', width: '100%', height: '100%', 'aria-label': 'Video preview: a steaming cup of tea', role: 'img' }, h('rect', { y: 138, width: 348, height: 58, fill: 'var(--raised)' }), h('path', { d: 'M128 76h84v34a34 34 0 0 1-34 34h-16a34 34 0 0 1-34-34z', fill: 'var(--ink)' }), h('path', { d: 'M212 86h10a13 13 0 0 1 0 26h-11', fill: 'none', stroke: 'var(--ink)', strokeWidth: 7 }), h('ellipse', { cx: 170, cy: 77, rx: 42, ry: 7, fill: 'var(--warning)' }), h('path', { d: 'M156 60c-8-12 8-18 0-32M182 60c-8-12 8-18 0-32', fill: 'none', stroke: 'var(--ink-muted)', strokeWidth: 4, strokeLinecap: 'round' })), h('p', snd[0] === 'Dub' ? s.t : s.o)),
        h('div.row.gap3', h(PlayButton, { playing: pl[0] != null, onClick: pl[1], name: 'video' }), h('span.t-cap.grow', clock(at) + ' / 0:24'), h(Segmented, { label: 'Sound', options: ['Original', 'Dub'], value: snd[0], onChange: snd[1] })),
        h('div', { style: { display: 'grid', gap: 10 } }, h('h2.t-heading', 'Who speaks as whom'), who(0, 'Host'), who(1, 'Guest'))),
      h('div.panel', h('div.lines', segs.map(function (x, i) { var pick = function () { cur[1](i); };
        return h('div', { key: i, className: cx('seg-row', i === cur[0] && 'cur'), onClick: pick, onFocus: pick }, h('button.time', { type: 'button', 'aria-label': 'Go to ' + clock(x.a) }, clock(x.a)),
          h('div', h('div.t-cap', x.w === 1 ? 'Host' : 'Guest'), h('div', x.o)),
          h('div', h(Line, { text: x.t, label: 'Translation at ' + clock(x.a), onText: function (t) { put(i, { t: t, long: false, changed: true }); } }), x.long && h('div.t-cap.t-warn.row', h(Icon, { name: 'warn', size: 16 }), '0.6 s longer than the original'), x.changed && h('div.t-cap', 'Changed, not spoken yet')),
          h(IconButton, { icon: 'again', label: 'Speak this line again', onClick: function () { put(i, { long: false, changed: false }); } }));
      })))),
    h(Timeline, { length: 24, segments: segs, names: ['Host', 'Guest'], at: at, current: cur[0], onPick: cur[1] }));
}

var LINES = [
  [0, 1, 'আজকে আমরা কথা বলব ঢাকার পুরোনো লাইব্রেরিগুলো নিয়ে।'], [6, 2, 'ধন্যবাদ। আমার প্রথম লাইব্রেরি ছিল পাড়ার ছোট্ট একটা ঘর।'],
  [12, 1, ['সেখানে কী ধরনের বই ', 'পড়তেন', '?']], [16, 2, ['বেশিরভাগই ', 'কিশোর ক্লাসিক', '। আর পুরোনো পত্রিকার বাঁধানো সংখ্যা।']],
  [23, 1, 'এখনকার ছেলেমেয়েরা কি আগের মতো লাইব্রেরিতে যায়?'], [29, 2, 'যায়, তবে কারণটা বদলেছে। অনেকে যায় শুধু চুপচাপ বসার জায়গা পেতে।']
];
function TranscribeScreen(p) {
  var cur = useState(3), pl = usePlay(36), F = useState('Text'), Q = useState(''), E = useState({}), at = pl[0] == null ? LINES[cur[0]][0] : pl[0] * 36;
  var said = function (i) { return E[0][i] != null ? E[0][i] : [].concat(LINES[i][2]).join(''); }, q = Q[0].trim().toLowerCase();
  var found = LINES.map(function (_, i) { return i; }).filter(function (i) { return said(i).toLowerCase().indexOf(q) >= 0; });
  return h(R.Fragment, null, h('header.head', h('div.grow', h('h1.t-title', 'Transcribe'), h('div.t-cap', 'interview-library.m4a · 0:36 · Bangla')), h(Button, { icon: 'mic' }, 'Record'), h(Button, { icon: 'file' }, 'Choose audio file…')),
    h('div.studio', { style: { borderTop: '1px solid var(--line)' } }, h('div.scroll', h('div.stack', h('div.stage', h('div.row.gap4', h(PlayButton, { size: 'lg', playing: pl[0] != null, onClick: pl[1], name: 'recording' }), h('div.grow', h(Waveform, { seed: 19, height: 64, tone: 'source', progress: at / 36 })), h('span.t-cap', clock(at)))),
        h('div.panel.lines', !found.length && h('div.t-cap', { style: { padding: 16 } }, 'No line has “' + Q[0].trim() + '”.'), found.map(function (i) {
          var l = LINES[i], w = l[2], pick = function () { cur[1](i); }, own = E[0][i] != null;
          return h('div', { key: i, className: cx('tline', i === cur[0] && 'cur'), onClick: pick, onFocus: pick }, h('button.time', { type: 'button', 'aria-label': 'Go to ' + clock(l[0]) }, clock(l[0])), h('span.t-label', { style: { color: l[1] === 1 ? 'var(--primary-text)' : 'var(--speaker-2)' } }, l[1] === 1 ? 'Speaker 1' : 'Speaker 2'),
            h(Line, { key: own, text: said(i), label: 'Line at ' + clock(l[0]), onText: function (t) { var o = Object.assign({}, E[0]); o[i] = t; E[1](o); } }, !own && Array.isArray(w) ? [w[0], h('u', { key: 'u', title: 'Not sure of this word' }, w[1]), w[2]] : null)); })),
        h('span.t-cap', 'Dotted words are ones the app is not sure about. Listen, then click a line to correct it.'))),
      h('aside.insp', { 'aria-label': 'Transcript tools' }, h('div.in.stack', { style: { alignContent: 'start' } }, h('label.lab', 'Find in the transcript', h('input.field', { value: Q[0], onChange: function (e) { Q[1](e.target.value); } })),
          h('div.stack', { style: { gap: 8 } }, h('h2.t-heading', 'Use the recording'), h(Button, { icon: 'clone', wide: true, onClick: function () { p.go('new'); } }, 'Clone a speaker'), h(Button, { icon: 'speak', wide: true, onClick: function () { p.go('speak'); } }, 'Read it in another voice'))),
        h('div.foot', h(Segmented, { label: 'Export as', options: ['Text', 'Subtitles', 'Word'], value: F[0], onChange: F[1] }), h(Button, { variant: 'primary', size: 'lg', wide: true, icon: 'save' }, 'Export')))));
}
function VoiceCard(p) {
  var v = p.voice, M = useState(null), N = useState(v.name), shut = function () { M[1](null); };
  var save = function () { shut(); N[0].trim() ? p.onRename(N[0].trim()) : N[1](v.name); };
  return h('article.panel.vcard', M[0] === 'name' ? h('input.field', { 'aria-label': 'Voice name', autoFocus: true, value: N[0], onFocus: function (e) { e.target.select(); }, onChange: function (e) { N[1](e.target.value); }, onBlur: save, onKeyDown: function (e) { if (e.key === 'Enter') save(); if (e.key === 'Escape') { N[1](v.name); shut(); } } })
      : h('div.row', h('h2.t-heading.grow.clip', v.name), h(Menu, { label: 'More for ' + v.name, items: [{ name: 'Rename', onPick: function () { M[1]('name'); } }, { name: 'Delete…', danger: true, onPick: function () { M[1]('delete'); } }] })),
    h(Clip, { seed: v.seed, seconds: v.seconds, name: v.name, height: 56, quiet: true }),
    M[0] === 'delete' ? h(Confirm, { text: 'Delete this voice and its recording?', onYes: p.onDelete, onNo: shut })
      : h('div.row', h('span.t-cap.grow', v.lang + ' · used ' + v.used.toLowerCase().replace('dec', 'Dec')), h(Button, { onClick: p.onUse, 'aria-label': 'Use ' + v.name }, 'Use')));
}
function VoicesScreen(p) {
  return h(R.Fragment, null, h('header.head', h('h1.t-title.grow', 'All voices'), h(Button, { variant: 'primary', icon: 'mic', onClick: function () { p.go('new'); } }, 'New voice')),
    h('div.scroll', h('div.grid3', p.voices.map(function (v) {
      return h(VoiceCard, { key: v.id, voice: v, onUse: function () { p.pick(v.id); }, onRename: function (n) { p.edit(v.id, { name: n }); }, onDelete: function () { p.remove(v.id); } });
    }), h('div.drop', h('div.t-label', p.voices.length ? 'Add another voice' : 'Add your first voice'), h('div.t-cap', BEST + ' is best'), h(Button, { icon: 'mic', onClick: function () { p.go('new'); } }, 'Record')))));
}
function ModelsScreen() {
  var S = useState({ zonos3: .42 }), F = useState('All'), A = useState(null), calm = useStill(), asked = useRef(false), s = S[0], now = Object.keys(s).filter(function (k) { return s[k] != null; })[0]; // a number: downloading; null: not here; no entry: downloaded
  var put = function (id, x) { var o = Object.assign({}, s); if (x === undefined) delete o[id]; else o[id] = x; S[1](o); };
  useEffect(function () { if (!now || calm && !asked.current) return; var t = setTimeout(function () { put(now, s[now] >= .99 ? undefined : s[now] + .01); }, 260); return function () { clearTimeout(t); }; }, [s, calm]);
  var list = MODELS.filter(function (m) { return F[0] === 'All' || (F[0] === 'Bangla' ? speaks(m, 'Bangla') : m.free); });
  return h(R.Fragment, null, h('header.head', h('h1.t-title.grow', 'Models'), h(Segmented, { label: 'Show', options: ['All', 'Bangla', 'Commercial use'], value: F[0], onChange: F[1] })),
    h('div.scroll', h('div.panel.lines', list.map(function (m) { var x = s[m.id];
      if (A[0] === m.id) return h('div', { key: m.id, style: { padding: '13px 16px' } }, h(Confirm, { text: 'Delete ' + m.name + '? To use it again you would download ' + m.size + '.', onYes: function () { A[1](null); put(m.id, null); }, onNo: function () { A[1](null); } }));
      return h('div.tbl', { key: m.id }, h('div', h('div.t-label', m.name), h('div.t-cap', m.short)), h('span.t-cap', m.langs), h('div', h('div.t-cap', m.lic), h('div', { className: cx('t-cap', !m.free && 't-warn') }, m.free ? 'Commercial use allowed' : 'Not for commercial use')),
        x === null ? h(Button, { icon: 'save', onClick: function () { asked.current = true; put(m.id, 0); }, 'aria-label': 'Download ' + m.name + ', ' + m.size }, 'Download ' + m.size)
          : x !== undefined ? h('div', { style: { display: 'grid', gap: 6 } }, h(Progress, { value: x, label: 'Downloading ' + m.name }), h('div.row', h('span.t-cap.grow', m.id === now ? Math.round(x * 100) + '% of ' + m.size : 'Waiting'), h(Button, { variant: 'link', style: { margin: '-6px -8px -6px 0' }, onClick: function () { put(m.id, null); } }, 'Cancel')))
          : h('div.row', h('div.grow', h('div.t-cap.t-good', 'Downloaded'), h('div.t-cap', m.size)), h(IconButton, { icon: 'trash', label: 'Delete ' + m.name, onClick: function () { A[1](m.id); } }))); }))));
}
function SettingsScreen(p) {
  var row = function (a, b, c) { return h('div.set', { key: a }, h('div', h('div.t-label', a), h('div.t-cap', b)), c); };
  var A = useState(true), B = useState(true);
  return h(R.Fragment, null, h('header.head', h('h1.t-title', 'Settings')), h('div.scroll', h('div.stack', { style: { maxWidth: 760 } },
    h('div.panel.lines', row('Appearance', 'Automatic follows your computer’s setting', h(Segmented, { label: 'Appearance', options: ['Dark', 'Light', 'Automatic'], value: p.theme, onChange: p.setTheme })), row('Run on', 'The Apple GPU is the fastest choice on this Mac', h(Select, { label: 'Run on', value: 'Apple GPU', options: ['Apple GPU', 'CPU'] }))),
    h('div.panel.lines', row('Studio finish', 'Evens out the loudness and adds a little warmth', h(Check, { checked: A[0], onChange: A[1] }, 'On for new samples')), row('Check the words', 'Speaks a part again when words are unclear', h(Check, { checked: B[0], onChange: B[1] }, 'On for new samples'))),
    h('div.panel.lines', row('Samples folder', 'Where finished samples are kept', h(Button, { 'aria-label': 'Open folder of samples' }, 'Open folder')), row('Models folder', 'Where downloaded models are kept', h(Button, { 'aria-label': 'Open folder of models' }, 'Open folder'))))));
}
function App(p) {
  var empty = p.screen === 'first', S = useState(empty ? 'clone' : p.screen || 'clone'), V = useState(empty ? [] : VOICES), P = useState('v1'), T = useState(document.documentElement.dataset.theme === 'light' ? 'Light' : 'Dark'), N = useState(empty ? [] : RUNS), runs = N[0];
  useEffect(function () { // sample progress; the real app gets it from the worker
    if (!runs.length || runs[0].at == null) return;
    var t = setTimeout(function () { var at = runs[0].at + .04; first({ at: at >= runs[0].models.length ? null : at }); }, 70);
    return function () { clearTimeout(t); };
  }, [runs]);
  var first = function (o) { N[1]([Object.assign({}, runs[0], o)].concat(runs.slice(1))); }, pick = function (id) { P[1](id); S[1]('clone'); };
  var voice = V[0].filter(function (v) { return v.id === P[0]; })[0] || V[0][0];
  var q = { go: S[1], voices: V[0], pick: pick, voice: voice, first: !V[0].length, runs: runs, theme: T[0],
    add: function (v) { V[1]([v].concat(V[0])); pick(v.id); },
    edit: function (id, o) { V[1](V[0].map(function (v) { return v.id === id ? Object.assign({}, v, o) : v; })); },
    remove: function (id) { V[1](V[0].filter(function (v) { return v.id !== id; })); },
    generate: function (v, models, text) { N[1]([{ id: 'r' + Date.now(), text: text, voice: v, models: models, at: 0, when: 'Just now' }].concat(runs)); },
    stop: function () { first({ at: null, stopped: runs[0].at }); },
    forget: function (id) { N[1](runs.filter(function (r) { return r.id !== id; })); },
    setTheme: function (t) { T[1](t); document.documentElement.dataset.theme = t === 'Automatic' ? (window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : t.toLowerCase(); } };
  var C = { clone: voice ? CloneScreen : NewVoiceScreen, 'new': NewVoiceScreen, speak: SpeakScreen, dub: DubScreen, transcribe: TranscribeScreen, voices: VoicesScreen, models: ModelsScreen, settings: SettingsScreen }[S[0]];
  return h('div.vl.app', h(Sidebar, { screen: S[0], go: S[1], voices: V[0], voice: voice && voice.id, pick: pick }), h('main.main', { key: S[0] }, h(C, q)));
}
window.VoicelyLab = { Button: Button, IconButton: IconButton, PlayButton: PlayButton, Waveform: Waveform, Clip: Clip, Select: Select, Check: Check, Segmented: Segmented, Badge: Badge, Progress: Progress, Menu: Menu, Confirm: Confirm, VoiceStage: VoiceStage, Composer: Composer, ModelRow: ModelRow, SampleRow: SampleRow, SampleCard: SampleCard, ScriptBooth: ScriptBooth, Sidebar: Sidebar, Timeline: Timeline, Icon: Icon, App: App, ICONS: ICONS, sample: { models: MODELS, voices: VOICES, runs: RUNS, segments: SEGS, text: TEXT } };
})();
