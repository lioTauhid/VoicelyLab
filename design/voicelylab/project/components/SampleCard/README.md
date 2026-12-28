# SampleCard

One text in one voice, with every sample made from it. The newest card is open under “Generated samples”; the ones before it are folded under “Earlier”.

- It has no button for the original voice. That one plays from the stage above, and a second button for it only makes people wonder which is which.
- The card keeps the name of the voice it was made with, whichever voice is selected now.
- Before the first card, a dashed field says “Your samples appear here”.

You provide: `run` ({text, voice, models, when, at, stopped}), `onDelete`, and `open` with `onToggle` for a card that folds.
