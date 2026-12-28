# SampleCard

One text in one voice, with every sample made from it. The newest card is open under “Samples”; the ones before it are folded under “Earlier”.

- “Play original” plays the voice these samples were cloned from, so the user can go back and forth by ear.
- The card keeps the name of the voice it was made with, whichever voice is selected now.
- Before the first card, a dashed field says “Your samples appear here”.

You provide: `run` ({text, voice, models, when, at, stopped}), `onDelete`, and `open` with `onToggle` for a card that folds.
