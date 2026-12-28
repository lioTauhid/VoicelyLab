# Button

Starts an action. The quiet fill is the default.

- **primary**: the one thing the screen is for. At most one is visible at a time.
- **link**: small helpers inside a panel, such as “Add a pause”.
- **record**: only when pressing it opens the microphone.
- **danger**: the delete button inside Confirm, and nowhere else.
- `size="lg"` is 44px tall, for the main action at the foot of a panel.

Start with a verb and use sentence case. Say what the user will get: “Generate 3 samples”, not “Submit”. An ellipsis means a system window opens next. When the button is disabled, say why beside it: “Tick at least one model.”

You provide: `children`, `onClick`, and optionally `icon` and `shortcut`.
