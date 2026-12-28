import pytest

from kontholab import english


@pytest.mark.parametrize(
    "written, said",
    [
        ("I have 25 apples and 3 oranges.", "I have twenty five apples and three oranges."),
        (
            "1,250 people, 12,00,000 trees",
            "one thousand two hundred fifty people, one million two hundred thousand trees",
        ),
        (
            "In 1971, 1905, 2008 and 2026",
            "In nineteen seventy one, nineteen oh five, two thousand eight and twenty twenty six",
        ),
        ("the 1st, 12th, 20th and 21st", "the first, twelfth, twentieth and twenty first"),
        ("at 10:30, 9:05 and 7:00.", "at ten thirty, nine oh five and seven o'clock."),
        ("It costs $4.50, or ৳550.", "It costs four dollars fifty, or five hundred fifty taka."),
        ("$1.5 million", "one point five million dollars"),
        ("3.5% & 5km", "three point five percent and five kilometers"),
        ("version 2.0.4", "version two point zero point four"),
        ("call 01712", "call zero one seven one two"),
        ('He said "hello" (twice), then: goodbye — and left…', "He said hello, twice, then, goodbye, and left..."),
        ("I don’t like the café.", "I don't like the cafe."),
        ("(Really?)", "Really?"),
        ("", ""),
    ],
)
def test_everything_is_written_out_in_words(written, said):
    assert english.speakable(written) == said


def test_unknown_words_are_said_as_they_are_spelled():
    assert " ".join(english.sounds_of("podcast")) == "P OW1 D K AE2 S T"
    assert " ".join(english.sounds_of("bluetooth")) == "B L UW1 T UW2 TH"
    assert set(english.sounds_of("ñandú")) <= set(english.SOUNDS)  # letters it was never taught
