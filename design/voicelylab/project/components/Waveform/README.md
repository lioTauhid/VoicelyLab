# Waveform

The shape of a sound, and the signature of VoicelyLab.

- Green (`wave-clone`) is a voice the app made or holds. Grey (`tone="source"`) is an original recording. Blue (`tone="second"`) is a second speaker. Red (`tone="live"`) is the open microphone.
- Bars are 3px wide, one every 5px, and fill the width they are given. Set `bars` only for the small shape beside a voice name in the sidebar.
- Draw one sound at a time. A clone speaks other words than the original, so never lay one wave over another to compare them.
- `progress` from 0 to 1 dims what has not played yet.

You provide: in this kit `seed` draws a stand-in shape. In the app, replace it with the loudness of each slice of the real audio, 0 to 1, one value per bar.
