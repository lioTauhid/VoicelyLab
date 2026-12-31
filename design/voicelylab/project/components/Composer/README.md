# Composer

Where the user types what the voice should say, with language, speed, pauses and feelings beneath and the button that makes the samples at the lower right. Text is set in `composer` (20/34) so Bangla conjuncts and vowel signs never touch the next line. The empty field says “Type or paste what the voice should say”.

- **Generate** stands in this card because the text is what the user has just finished. It says how many samples will come: “Generate 3 samples”. While they are made, “Stop” takes its place.
- The line above it counts the characters. When something is missing it says that instead: “Tick at least one model.”
- In a narrow card the button goes below the tools, with that line beside it. The button’s key is left out where there is no room for it.
- The language is detected from the text and shown as “Detected: Bangla”, so most people never open that list. `lang` is `null` until the user picks one.
- **Add a feeling** puts a mark like `[sad]` where the cursor is, for all that follows up to the next mark. With words selected only those get it. In the app the marks are green, as they are not spoken. There is nothing else to set: the user goes on to Generate.

You provide: `text`, `lang` and `speed` with their `onText`, `onLang` and `onSpeed`, `samples` (how many), `hint` (what is missing), `onGenerate`, and `onStop` only while samples are made.
