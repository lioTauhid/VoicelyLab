"""OpenVoice V2: the text as its reader gets it, and its weight file."""

import torch

from kontholab import english
from kontholab.engines.openvoice import _entry, _name, readable
from kontholab.engines.openvoice_net import _joined

KNOWN = set("i have twenty five apples and don't you tube chat".split())


def test_known_words_stay_and_others_become_sounds():
    assert readable("I have 25 apples, and don't…", KNOWN) == "I have twenty five apples, and don't..."
    assert readable("YouTube and ChatGPT", KNOWN) == "You Tube and Chat GPT"
    podcast = "qzp qzowb qzd qzk qzaec qzs qzt"
    assert readable("a Podcast's apples", KNOWN | {"a"}) == f"a {podcast} qzz apples"


def test_every_sound_has_a_name_and_a_line_in_the_word_list():
    assert len({_name(sound) for sound in english.SOUNDS}) == len(english.SOUNDS)
    assert [_entry(sound) for sound in ("AO1", "UH0", "UW", "NG")] == [
        "qzaob ao 9\n",
        "qzuha uh 8\n",
        "qzuw uw 7\n",
        "qzng ng 7\n",
    ]


def test_weights_kept_in_two_parts_are_joined():
    direction, size, bias = torch.randn(5, 3, 7), torch.rand(5, 1, 1), torch.randn(5)
    joined = _joined({"up.weight_g": size, "up.weight_v": direction, "up.bias": bias})
    assert set(joined) == {"up.weight", "up.bias"}
    assert torch.allclose(joined["up.weight"], torch._weight_norm(direction, size))
