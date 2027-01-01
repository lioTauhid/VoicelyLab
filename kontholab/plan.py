"""What the user may do: Free or Pro.

Free has OmniVoice without any limit, and keeps one voice of the user's own. Pro has every model and keeps as many
voices as anyone likes. Without an account the app works as on Free.

An account is Pro while any of PRO_PACKAGES is among its packages on toolxbd.com. The account service says so at every
start, and it is kept nowhere. What a plan does not open stays on the computer, locked: nothing is deleted because of
it.
"""

from dataclasses import dataclass

PRO_PACKAGES = (
    "6b375711c4f491fb114a78c2",  # Voicely Lab
    "69fcd6b12ff70aa2070b10c5",  # AI Combo Pack
)
UPGRADE = "https://www.toolxbd.com/dashboard"  # where an account gets Pro


@dataclass(frozen=True)
class Plan:
    name: str  # empty without an account
    models: tuple[str, ...] | None = None  # the ids of those it opens; None: all of them
    voices: int | None = None  # how many of the user's own it keeps; None: any number

    def opens(self, model_id: str) -> bool:
        return self.models is None or model_id in self.models


PRO = Plan("Pro")
FREE = Plan("Free", models=("omnivoice",), voices=1)
GUEST = Plan("", FREE.models, FREE.voices)

ABOUT_PRO = "Free has OmniVoice without any limit, and one voice of your own."
ABOUT_PRO += " Pro has every voice model, and as many voices as you like."


def plan_of(answer: object) -> Plan:
    """The plan in the packages of an account: a list, or one under "packages" or "data". Each of them is its id, or
    something with one. Whatever cannot be read is Free."""
    if isinstance(answer, dict):
        answer = next((answer[name] for name in ("packages", "data") if isinstance(answer.get(name), list)), None)
    for package in answer if isinstance(answer, list) else []:
        ids = (package.get("id"), package.get("_id")) if isinstance(package, dict) else (package,)
        if any(pro in ids for pro in PRO_PACKAGES):
            return PRO
    return FREE


# ----- why something is not open: a title, and what there is instead -----


def about_model(name: str) -> tuple[str, str]:
    return f"{name} needs Pro", "Free has OmniVoice, without any limit. Pro has every voice model."


def about_new_voice() -> tuple[str, str]:
    return (
        "More voices need Pro",
        "Free keeps one voice of your own. To record another, delete the one you have. Pro keeps as many as you like.",
    )


def about_voice(name: str, open_one: str) -> tuple[str, str]:
    return (
        f"{name} needs Pro",
        f"Free opens the first voice you added, which is {open_one}. The others stay here, and Pro opens all of them.",
    )
