# VoiceStage

The selected voice, on the deep green `stage`. It leads the Clone screen, because everything below it is spoken in this voice.

- There is one stage per screen. The recording booth and the transcript player use the same field.
- The name is set in `display`; the original recording is one press away.
- “Show words” opens the words spoken in the clip, to correct or to fill in again. If they are missing, the line under the wave says so, because some models need them.
- Cleaning up noise is offered here because it changes every sample.

You provide: `voice` ({name, seed, seconds, lang, words}), `clean`, `onClean`, `onWords`, `onNew`.
