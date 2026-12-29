"""The list of models."""

import pytest

from kontholab import catalog


@pytest.mark.parametrize(
    "ids, names",
    [
        (["omnivoice"], "OmniVoice"),
        (["omnivoice", "fish-s2"], "OmniVoice and Fish Audio S2 Pro"),
        (["omnivoice", "qwen3-tts", "fish-s2"], "OmniVoice, Qwen3-TTS and Fish Audio S2 Pro"),
    ],
)
def test_names_in_a_sentence(ids, names):
    assert catalog.names(catalog.model(name) for name in ids) == names


def test_a_model_that_cannot_be_downloaded_is_offered_only_where_it_is(monkeypatch, home):
    monkeypatch.setitem(catalog._PINS["pocket-tts"], "repo", "")
    pocket = catalog.model("pocket")
    assert not pocket.downloadable and pocket not in catalog.offered()
    monkeypatch.setattr(catalog.downloads, "missing", lambda files, folder: [])
    assert pocket in catalog.offered()


def test_every_model_says_what_it_is():
    """The texts the user chooses by. They stand in one line of the window each."""
    for model in catalog.MODELS:
        assert 10 < len(model.short) <= 42, model.id
        assert model.summary.endswith("."), model.id
        assert model.languages is None or set(model.languages) <= set(catalog.LANGUAGES), model.id
