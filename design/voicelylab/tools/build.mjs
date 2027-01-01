// Writes the previews, guidelines and icon files. Run after changing the component list below.
import fs from 'fs';
const P=new URL('../project/',import.meta.url),w=(f,t)=>{const u=new URL(f,P);fs.mkdirSync(new URL('.',u),{recursive:true});fs.writeFileSync(u,t)};
globalThis.window={React:{},matchMedia:()=>({matches:false})};(0,eval)(fs.readFileSync(new URL('components/bundle.js',P),'utf8'));
const font='<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anek+Bangla:wght@400;500;600&display=swap">';
const page=(mark,cls,js)=>`<!-- @dsCard ${mark} -->\n<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><title>Preview</title>${font}</head>\n<body>\n<div id="root" class="vl ${cls}"></div>\n<script>\nvar V = window.VoicelyLab, S = V.sample, e = React.createElement, noop = function () {};\n${js}\n</script>\n</body>\n</html>\n`;
const many=(...a)=>`ReactDOM.createRoot(document.getElementById('root')).render(e(React.Fragment, null,\n  ${a.join(',\n  ')}));`;
const live=(init,el)=>`function Demo() { var s = React.useState(${init}); return ${el}; }\nReactDOM.createRoot(document.getElementById('root')).render(e(Demo));`;
const C={
Button:['Actions',120,'vl-pad',many(`e(V.Button, { variant: 'primary', shortcut: '⌘ Return' }, 'Generate 3 samples')`,`e(V.Button, { icon: 'save' }, 'Save as…')`,`e(V.Button, { variant: 'link' }, 'Add a pause')`,`e(V.Button, { variant: 'record', icon: 'mic' }, 'Record')`,`e(V.Button, { variant: 'danger' }, 'Delete')`,`e(V.Button, { variant: 'primary', disabled: true }, 'Generate')`),
`Starts an action. The quiet fill is the default.

- **primary**: the one thing the screen is for. At most one is visible at a time.
- **link**: small helpers inside a panel, such as “Add a pause”.
- **record**: only when pressing it opens the microphone.
- **danger**: the delete button inside Confirm, and nowhere else.
- \`size="lg"\` is 44px tall, for the main action at the foot of a panel.

Start with a verb and use sentence case. Say what the user will get: “Generate 3 samples”, not “Submit”. An ellipsis means a system window opens next. When the button is disabled, say why beside it: “Tick at least one model.”

You provide: \`children\`, \`onClick\`, and optionally \`icon\` and \`shortcut\`.`],
IconButton:['Actions',68,'vl-pad',many(`e(V.IconButton, { icon: 'trash', label: 'Delete this voice' })`,`e(V.IconButton, { icon: 'again', label: 'Speak this line again' })`,`e(V.IconButton, { icon: 'more', label: 'More' })`,`e(V.IconButton, { icon: 'back', label: 'Back' })`),
`A 36px button with only an icon, for actions repeated on every row. \`label\` is required: it is the tooltip and the name a screen reader says. If the action appears once on a screen, use Button with words.`],
PlayButton:['Sound',96,'vl-pad',live('0',`e(React.Fragment, null, e(V.PlayButton, { size: 'lg', name: 'My voice', playing: s[0] === 1, onClick: function () { s[1](s[0] === 1 ? 0 : 1); } }), e(V.PlayButton, { name: 'Sample 1 (OmniVoice)', playing: s[0] === 2, onClick: function () { s[1](s[0] === 2 ? 0 : 2); } }), e(V.PlayButton, { quiet: true, name: 'Sample 2 (Chatterbox Bangla)', playing: s[0] === 3, onClick: function () { s[1](s[0] === 3 ? 0 : 3); } }))`),
`Plays or stops one sound. It is the only round button apart from Record, so sound is always easy to find. Only one sound plays at a time.

- **lg** (64px): the selected voice on the stage.
- default (40px): a clip, or the closest sample.
- **quiet**: every other clip in a list.`],
Waveform:['Sound',250,'vl-col',many(`e(V.Waveform, { seed: 12, height: 64, label: 'A saved voice' })`,`e(V.Waveform, { seed: 19, height: 56, tone: 'source', progress: .4, label: 'An original recording, 40% played' })`,`e(V.Waveform, { seed: 36, height: 56, tone: 'second', label: 'A second speaker' })`),
`The shape of a sound, and the signature of VoicelyLab.

- Green (\`wave-clone\`) is a voice the app made or holds. Grey (\`tone="source"\`) is an original recording. Blue (\`tone="second"\`) is a second speaker. Red (\`tone="live"\`) is the open microphone.
- Bars are 3px wide, one every 5px, and fill the width they are given. Set \`bars\` only for the small shape beside a voice name in the sidebar.
- Draw one sound at a time. A clone speaks other words than the original, so never lay one wave over another to compare them.
- \`progress\` from 0 to 1 dims what has not played yet.

You provide: in this kit \`seed\` draws a stand-in shape. In the app, replace it with the loudness of each slice of the real audio, 0 to 1, one value per bar.`],
Clip:['Sound',84,'vl-col',many(`e(V.Clip, { seed: 25, seconds: 11, name: 'Class narrator' })`),
`A play button, a waveform and the time. Use it for every sound that can be played. At rest the time is the length; while playing it counts up from 0:00. Press the button again to stop.`],
Select:['Controls',68,'vl-pad',live(`'Bangla'`,`e(React.Fragment, null, e(V.Select, { label: 'Language', value: s[0], options: ['Bangla', 'English', 'Hindi'], onChange: s[1] }), e(V.Select, { label: 'Speed', prefix: 'Speed', value: 'Normal', options: ['Slow', 'Normal', 'Fast'] }))`),
`One choice from a list of three or more. For two or three short choices that should stay visible, use Segmented. \`label\` is required even when it is not shown. When the value alone does not say what it is about, show it with \`prefix\`: “Speed Normal”.`],
Check:['Controls',60,'vl-pad',live('[true,false]',`e(React.Fragment, null, e(V.Check, { checked: s[0][0], onChange: function (x) { s[1]([x, s[0][1]]); } }, 'Studio finish'), e(V.Check, { checked: s[0][1], onChange: function (x) { s[1]([s[0][0], x]); } }, 'Clean up background noise'))`),
`Turns one thing on or off. Name what happens when it is ticked: “Clean up background noise”. The whole label is clickable.`],
Segmented:['Controls',70,'vl-pad',live(`'Bangla'`,`e(V.Segmented, { label: 'Script language', options: ['Bangla', 'English'], value: s[0], onChange: s[1] })`),
`Two or three short choices, all visible. It changes the view or a setting at once; it never starts work. The chosen option sits on \`thumb\`, lighter than its track in both themes.`],
Badge:['Status',56,'vl-pad',many(`e(V.Badge, { tone: 'good', icon: 'check' }, 'Closest voice')`,`e(V.Badge, null, 'Not spoken yet')`,`e(V.Badge, { tone: 'warn', icon: 'warn' }, 'Background noise')`,`e(V.Badge, { tone: 'bad', icon: 'warn' }, 'Failed')`),
`One to three words of status beside a name. Color never stands alone: good, warn and bad also carry an icon and a word. Not for counts or decoration.`],
Progress:['Status',64,'vl-col',many(`e(V.Progress, { value: .42, label: 'Downloading ZONOS3 Mini' })`),
`How far a download or a sample has come. Put the figure in words beside it: “42% of 2.0 GB”, “Speaking… 60%, about 0:15 left”.`],
Menu:['Actions',170,'vl-pad',many(`e('div', { className: 'panel row', style: { width: 320, padding: '10px 10px 10px 18px' } }, e('span', { className: 'grow t-heading' }, 'Class narrator'), e(V.Menu, { open: true, label: 'More for Class narrator', items: [{ name: 'Rename' }, { name: 'Delete…', danger: true }] }))`),
`The … button at the corner of a card, for what is done rarely: rename, delete. Never the only way to something the user needs often.

- One or two words per item, the harmful one last and in \`danger\`. An ellipsis means it asks first.
- Up and Down move, Return chooses, Escape closes and goes back to the button.
- With \`text\` it is a link that opens the same list, for one choice out of a few: “Add a feeling”.

You provide: \`label\` and \`items\` ({name, danger, onPick}), and \`text\` for a link.`],
Confirm:['Actions',102,'vl-col',many(`e('div', { className: 'panel', style: { padding: 16 } }, e(V.Confirm, { focus: false, text: 'Delete OmniVoice? To use it again you would download 3.3 GB.' }))`),
`Asks once before something is lost: a voice, samples or a downloaded model. It takes the place of the row it is about, so nothing opens over the window.

- Name the thing and what losing it means. The buttons are the verb and “Keep”, never “Yes” and “No”.
- Keep has the focus, so Return never deletes by accident. Escape keeps too.`],
VoiceStage:['Cloning',250,'vl-col',live('S.voices[0]',`e(V.VoiceStage, { voice: s[0], clean: s[0].noise, onClean: function (on) { s[1](Object.assign({}, s[0], { noise: on })); }, onWords: function (t) { s[1](Object.assign({}, s[0], { words: t })); }, onNew: noop })`),
`The selected voice, on the deep green \`stage\`. It leads the Clone screen, because everything below it is spoken in this voice.

- There is one stage per screen. The recording booth and the transcript player use the same field.
- The name is set in \`display\`; the original recording is one press away.
- “Show words” opens the words spoken in the clip, to correct or to fill in again. If they are missing, the line under the wave says so, because some models need them.
- Cleaning up noise is offered here because it changes every sample.

You provide: \`voice\` ({name, seed, seconds, lang, words}), \`clean\`, \`onClean\`, \`onWords\`, \`onNew\`.`],
Composer:['Cloning',240,'vl-col',live('S.text.Bangla',`e(V.Composer, { text: s[0], onText: s[1], lang: null, speed: 'Normal', onLang: noop, onSpeed: noop, samples: 3, hint: s[0].trim() ? '' : 'Type something for the voice to say.', onGenerate: noop })`),
`Where the user types what the voice should say, with language, speed, pauses and feelings beneath and the button that makes the samples at the lower right. Text is set in \`composer\` (20/34) so Bangla conjuncts and vowel signs never touch the next line. The empty field says “Type or paste what the voice should say”.

- **Generate** stands in this card because the text is what the user has just finished. It says how many samples will come: “Generate 3 samples”. While they are made, “Stop” takes its place.
- The line above it counts the characters. When something is missing it says that instead: “Tick at least one model.”
- In a narrow card the button goes below the tools, with that line beside it. The button’s key is left out where there is no room for it.
- The language is detected from the text and shown as “Detected: Bangla”, so most people never open that list. \`lang\` is \`null\` until the user picks one.
- **Add a feeling** puts a mark like \`[sad]\` where the cursor is, for all that follows up to the next mark. With words selected only those get it. In the app the marks are green, as they are not spoken. There is nothing else to set: the user goes on to Generate.

You provide: \`text\`, \`lang\` and \`speed\` with their \`onText\`, \`onLang\` and \`onSpeed\`, \`samples\` (how many), \`hint\` (what is missing), \`onGenerate\`, and \`onStop\` only while samples are made.`],
ModelRow:['Cloning',430,'vl-col',live('true',`e(React.Fragment, null, e(V.ModelRow, { model: S.models[0], checked: s[0], onChange: s[1] }), e(V.ModelRow, { model: S.models[1], checked: true, onChange: noop }), e(V.ModelRow, { model: S.models[3], onDownload: noop }), e(V.ModelRow, { model: S.models[3], progress: .42 }))`),
`One model in the Clone screen’s side panel: tick it, or download it first.

- Above the list, say what ticking does: “Each ticked model makes one sample.”
- Show only models that speak the chosen language. Fold the rest into one line: “5 more do not speak Bangla”.
- One short fact says what the model is best at. “Not for commercial use” appears only where it is true.
- Languages, licence and size live on the Models screen.`],
SampleRow:['Cloning',372,'vl-col',many(`e('div', { className: 'panel lines samples' }, e(V.SampleRow, { n: 1, model: S.models[0], best: true }), e(V.SampleRow, { n: 2, model: S.models[1], progress: .6 }), e(V.SampleRow, { n: 3, model: S.models[2], failed: 'This computer ran out of memory. Close other apps, then try again.' }), e(V.SampleRow, { n: 4, model: S.models[3], stopped: true }))`),
`What one model made of the text: waiting, speaking, finished, failed or stopped.

- It is called “Sample 1 (OmniVoice)” in every state. The number comes first and is set in ink; the model follows in brackets, muted. Many people do not know what a model is, but everyone can say “I like sample 2”.
- A finished sample shows its own wave, the voice match in a number and words (“0.81, very close”) and the share of words heard correctly. Pointing at the scores explains them.
- With two or more samples, the highest voice match gets “Closest voice” and the filled play button. Never hide or reorder the others.
- A failure says what happened and what to do next.

You provide: \`n\`, its place in the card from 1, \`model\`, and one of \`progress\`, \`failed\` or \`stopped\` until it is finished.`],
SampleCard:['Cloning',510,'vl-col',live('false',`e(React.Fragment, null, e(V.SampleCard, { run: S.runs[0], onDelete: noop }), e(V.SampleCard, { run: S.runs[1], open: s[0], onToggle: function () { s[1](!s[0]); }, onDelete: noop }))`),
`One text in one voice, with every sample made from it. The newest card is open under “Generated samples”; the ones before it are folded under “Earlier”.

- It has no button for the original voice. That one plays from the stage above, and a second button for it only makes people wonder which is which.
- The card keeps the name of the voice it was made with, whichever voice is selected now.
- Before the first card, a dashed field says “Your samples appear here”.

You provide: \`run\` ({text, voice, models, when, at, stopped}), \`onDelete\`, and \`open\` with \`onToggle\` for a card that folds.`],
ScriptBooth:['Cloning',560,'vl-col',`function Demo() { var s = React.useState(null), l = React.useState('Bangla');
  React.useEffect(function () { if (s[0] == null) return; if (s[0] >= 30) { s[1](null); return; } var t = setTimeout(function () { s[1](s[0] + .1); }, 100); return function () { clearTimeout(t); }; }, [s[0]]);
  return e('div', { style: { display: 'grid', height: 520 } }, e(V.ScriptBooth, { lang: l[0], onLang: l[1], seconds: s[0], onRecord: function () { s[1](s[0] == null ? 0 : null); } })); }
ReactDOM.createRoot(document.getElementById('root')).render(e(Demo));`,
`Recording a voice. The words to read take about 15 seconds. They turn green as they are read, while the microphone level draws beneath.

- All of the text is in sight. It is set in \`script\`, and in 26, 22 or 18px where the room is small, always with lines 1.6 times as tall.
- The green follows the reader: it stands still in a pause, and every pause puts it right at the nearest comma or full stop.
- Red appears only here and on Record: red means the microphone.
- 15 to 20 seconds is best. Before 10, say to keep going. After 10, say it is enough and let the reader finish. After 20, say that no more is needed.
- A recording always ends with a whole sentence. The next screen says so when a part was left out: “19 s, up to your last whole sentence”.
- Press Record in this preview to see it run. The level is simulated.`],
Sidebar:['Navigation',640,'',live(`['clone','v1']`,`e('div', { style: { width: 232, height: 640, display: 'grid' } }, e(V.Sidebar, { screen: s[0][0], voice: s[0][1], voices: S.voices, go: function (x) { s[1]([x, s[0][1]]); }, pick: function (x) { s[1](['clone', x]); } }))`),
`Moves between the tools and between voices. The tools come first, with Clone on top; saved voices sit in the middle, so switching voice is always one click; the library and settings stay at the foot. Picking a voice from any screen opens it in Clone.`],
Timeline:['Dubbing',190,'',live('3',`e(V.Timeline, { length: 24, segments: S.segments, names: ['Host', 'Guest'], at: S.segments[s[0]].a + 1, current: s[0], onPick: s[1] })`),
`The original sound above one lane per speaker. Clicking a clip selects its line in the transcript, and the other way round. Lanes carry the speaker’s name; color only supports it.`],
};
const screens={Prototype:['clone','The whole app, clickable'],FirstRunScreen:['first','The first start, before there is a voice'],NewVoiceScreen:['new','Record or drop a voice, check it, save it'],SpeakScreen:['speak','Long text, a voice for each paragraph'],DubScreen:['dub','A video in another language, in cloned voices'],TranscribeScreen:['transcribe','Speech to text'],VoicesScreen:['voices','Every saved voice'],ModelsScreen:['models','What each model is, and its download'],SettingsScreen:['settings','Settings']};
for(const n in screens){const[s,t]=screens[n];w(`components/${n}/preview.html`,page(`group="Screens" height=800 width=1280 page subtitle="${t}"`,'',`ReactDOM.createRoot(document.getElementById('root')).render(e(V.App, { screen: '${s}' }));`))}
for(const n in C){const[g,ht,cls,js,md]=C[n];w(`components/${n}/preview.html`,page(`group="${g}" height=${ht}`,cls,js));w(`components/${n}/README.md`,`# ${n}\n\n${md}\n`)}
const names=Object.keys(window.VoicelyLab.ICONS);
for(const n of names)w(`assets/Icons/${n}.svg`,`<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="#008561" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${window.VoicelyLab.ICONS[n].replaceAll('currentColor','#008561')}</svg>\n`);
w('assets/Logos/voicelylab-icon.svg',fs.readFileSync(new URL('../../../kontholab/ui/icon.svg',import.meta.url),'utf8'));
console.log(names.length,'icons',Object.keys(C).length,'components',Object.keys(screens).length,'screens');
