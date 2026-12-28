VoicelyLab is a desktop studio for cloning a voice and putting it to work: speaking text, reading long scripts, dubbing video and transcribing speech. Cloning leads. Every other tool starts from a voice the user already has.

## Principles

- **The voice comes first.** The selected voice sits on the `stage`, the largest and only deep green field on a screen. Text, models and samples follow in the order the user needs them.
- **Samples, not models.** People choose a result, so every result is “Sample 1”, “Sample 2”, “Sample 3”, with its model in brackets: “Sample 1 (OmniVoice)”. The number is its place among the ticked models.
- **Compare by ear.** Every sample has its own play button. The original voice plays from the stage, in that one place only. The scores beside the samples are a guide; the user’s ears decide.
- **Show what works now.** Offer only the models that speak the chosen language. Fold the rest into one line that opens.
- **Bangla and English are equals.** One type family sets both, and line heights are tall enough for Bangla.

## Words

- Speak plainly, as to someone who has never cloned a voice: “Words spoken in this clip”, not “Reference transcript”; “Samples”, not “Inference outputs”.
- Write a result’s name the same way everywhere: while it waits, when it fails, for screen readers and in the suggested file name.
- Sentence case everywhere. Buttons start with a verb: “Record”, “Save as…”, “Generate 3 samples”.
- Give figures with their meaning: “Voice match 0.81, very close”.
- An error says what happened and what to do: “This computer ran out of memory. Close other apps, then try again.”
- Ask for permission before saving a voice: “This is my voice, or I have permission to use it”.
- No emoji, no exclamation marks.

## Color

- `primary` (#00c091) is a fill for the main action, play buttons and ticked boxes. Text on it is `on-primary`, never white. For green words and icons use `primary-text`.
- Three colors carry sound: `wave-source` grey is an original recording, `wave-clone` green is a voice the app holds or made, `speaker-2` blue is a second person.
- `record` red means the microphone. Do not use it to decorate. Failures use `danger`, with words.
- Dark is the first theme. Light uses the same token names, so never write a hex value in a component.
- Backgrounds step up from `canvas` to `surface` to `raised`. `thumb` marks the chosen option in a segmented control. Text tokens list the grounds they are legible on.

## Type

- Set everything in Anek Bangla, which covers Bangla and Latin (Google Fonts, SIL Open Font License). The desktop app carries the font file, so it works offline. On the web, Noto Sans Bengali is the fallback.
- One `title` per screen. `display` is only for the voice name on the stage.
- Use `composer`, `transcript` and `script` for words that are spoken, and the interface styles for everything else.
- Times and figures use tabular numerals.

## Layout

- The window is 1280 × 800, with a 232px sidebar and, on Clone and Transcribe, a 312px side panel. Minimum width is 1120px.
- The main action stands where the user’s own work ends. On Clone that is the text card: Generate is at its lower right, and Stop takes its place while samples are made. On Transcribe it is the foot of the side panel.
- Screen gutters are `space-6`; panels are padded and separated by `space-4`; rows use `space-3`.
- Corners: `radius-lg` for panels and the stage, `radius-md` for controls and rows, `radius-sm` for small marks, `radius-full` for sound: play, record and waveform bars.
- Waveform bars keep their size: one 3px bar every 5px. A wider window shows more bars, not wider ones.
- In a narrow window the scores of every sample move under its name, and Generate goes below the tools of the text card. Its key gives way first.
- Panels have a `line` hairline and no shadow. `shadow-pop` is only for things that float.

## States

- Hover lightens a fill. The selected row is `primary-soft`.
- Keyboard focus is a solid 2px `focus-ring`, 2px outside the control.
- Disabled controls turn `raised` with `ink-muted` text, and a line nearby says why.
- Long work shows a percentage and about how long is left, and can be stopped. Whatever was finished before that is kept.
- One sound plays at a time. Starting another stops the first.
- After Generate the page moves no further than the new samples need. Stop stays in view, and so does the voice above them where there is room.
- A result keeps the voice it was made with, even after another voice is selected.
- Deleting asks once, in the same place, with Keep focused. No separate window.

## Motion

Motion shows sound moving: the waveform fills as it plays and the level follows the microphone. A new sample rises 8px over 0.24 s. With Reduce Motion on, samples appear in place.

## App icon

The app icon draws a voice and its clone as twin waves. Keep that drawing for the icon and the cover. On a screen every sound has its own single wave: a clone speaks other words than the original, so laying one over the other compares nothing.

## Iconography

The icons in `assets/Icons` are a set drawn for this app: 20px, 1.5 stroke, round ends. They sit beside words. An icon alone is only for actions repeated on every row, and always has a tooltip.

## In the PySide6 app

The desktop app is built from this system, in `kontholab/ui`. `theme.py` holds both themes, the type styles and the icons. Its colors carry the token names, with an underscore for every hyphen: `primary-soft` is `primary_soft`. When a token changes here, change it there too.

The font file and its license are in `kontholab/ui/fonts`. On its own, Anek Bangla asks for lines 1.87 times as tall as its letters. `theme.py` loads it with lines of 1.38 times (`LINE`), which keeps interface text within 2px of the type tokens. `script`, `composer` and `transcript` take their line heights from `LINES`. The voice name on the stage gets 72px of room, because Bangla letters such as those in বন্ধু reach far below their line.

| In the app | Components |
| --- | --- |
| `widgets.py` | Badge, Button, Check, Clip, Confirm, IconButton, Menu, PlayButton, Progress, Segmented, Select, Waveform |
| `sidebar.py` | Sidebar |
| `clone_screen.py` | The Clone screen, with its Composer |
| `voice_stage.py` | VoiceStage |
| `samples.py` | SampleCard, SampleRow |
| `models.py` | ModelRow |
| `new_voice.py` | NewVoiceScreen, FirstRunScreen, ScriptBooth |
| `voices_screen.py` | VoicesScreen |
| `models_screen.py` | ModelsScreen |
| `settings_screen.py` | SettingsScreen |

SpeakScreen, DubScreen, TranscribeScreen and Timeline are designs for tools that are not in the app yet; its sidebar shows them as “Soon”. The components in `components/bundle.js` are a React 18 reference for layout and behavior; their names, times and scores are sample data.
