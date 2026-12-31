"""The feelings a voice can speak with, and how they are written into a text.

A model copies more than the sound of its clip: from a sad clip it speaks sadly. So what is marked [sad] is spoken
from a sad clip of the same voice, which acting.py makes. A text without any mark has nothing to do with this.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Feeling:
    id: str  # its mark in a text: [sad]
    name: str
    marks: tuple[str, ...]  # other ways to write the mark
    words: str  # what is said in the clips that show it


FEELINGS = {
    feeling.id: feeling
    for feeling in (
        Feeling(
            "happy",
            "Happy",
            ("excited", "খুশি"),
            "What wonderful news, we won! I jumped up with joy! Come on, let us celebrate with everybody!",
        ),
        Feeling(
            "sad",
            "Sad",
            ("crying", "দুঃখ"),
            "My heart feels so heavy today. Since my friend left, the house is completely empty. "
            "Nothing makes me smile any more.",
        ),
        Feeling(
            "angry",
            "Angry",
            ("রাগ",),
            "How many times have I told you not to do this! Do you never listen to me? Get out of here right now!",
        ),
        Feeling(
            "whisper",
            "Whisper",
            ("whispers", "whispering", "ফিসফিস"),
            "Quiet, nobody must hear us. They are sleeping in the next room. Come with me, slowly.",
        ),
    )
}
NORMAL = ("normal", "স্বাভাবিক")  # the marks that go back to the voice as it is
