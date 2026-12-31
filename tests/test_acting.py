"""The clips in which a voice has a feeling: which one is made from what, and when."""

import numpy as np
import pytest
import soundfile as sf
import torch

from kontholab import acting, audio
from kontholab.feelings import FEELINGS


class Changer:
    """Hums for as long as the clip it is given."""

    sr = 24_000

    def __init__(self, device):
        self.device, self.voice, self.given = device, "", []

    def set_target_voice(self, wav):
        self.voice = wav

    def generate(self, wav):
        self.given.append(wav.rsplit("/", 1)[-1])
        seconds = sf.info(wav).duration
        return torch.from_numpy(0.2 * np.sin(np.arange(int(seconds * self.sr)) * 0.05)).float().unsqueeze(0)


@pytest.fixture
def changers(monkeypatch):
    made = []

    def load(device):
        made.append(Changer(device))
        return made[-1]

    monkeypatch.setattr(acting, "_changer", load)
    return made


def buzz(path, hertz, seconds=3):
    """Something with the tone of a voice, in bursts like words."""
    t = np.arange(int(seconds * audio.RATE)) / audio.RATE
    tone = sum(np.sin(2 * np.pi * hertz * k * t) / k for k in range(1, 1 + 4000 // hertz))
    sf.write(path, 0.1 * tone * np.clip(np.sin(2 * np.pi * 2.3 * t) + 0.35, 0, 1), audio.RATE)
    return str(path)


@pytest.mark.parametrize("hertz, actor", [(110, "low"), (220, "high")])
def test_a_clip_is_made_once_from_the_actor_with_a_similar_voice(tmp_path, changers, hertz, actor):
    voice, sad, angry = buzz(tmp_path / "voice.wav", hertz), tmp_path / "own/sad.wav", tmp_path / "own/angry.wav"
    steps = []
    acting.make({"sad": str(sad)}, voice, "cpu", lambda *step: steps.append(step))
    (changer,) = changers
    assert changer.given == [f"sad-{actor}.flac"] and changer.voice == voice and changer.device == "cpu"
    assert (0.0, "sad") in steps and sf.info(sad).samplerate == audio.RATE and sf.info(sad).duration > 3

    acting.make({"sad": str(sad), "angry": str(angry)}, voice, "cpu", lambda *step: None)
    assert changers[1].given == [f"angry-{actor}.flac"]
    acting.make({"sad": str(sad), "angry": str(angry)}, voice, "cpu", lambda *step: steps.append("late"))
    acting.make({}, voice, "cpu", lambda *step: steps.append("late"))
    assert len(changers) == 2 and "late" not in steps  # nothing is loaded for clips that are there
    assert sorted(file.name for file in sad.parent.iterdir()) == ["angry.wav", "sad.wav"]


def tone(path):
    """How alike the hum of the changer is to itself one wave later: 1 is a clear tone, 0 is noise."""
    samples, rate = audio.read_audio(path)
    middle, wave = samples[rate : 2 * rate], round(2 * np.pi / 0.05 * rate / Changer.sr)
    return float((middle[:-wave] * middle[wave:]).sum() / (middle**2).sum())


def test_only_a_whisper_loses_its_tone(tmp_path, changers):
    voice, sad, whisper = buzz(tmp_path / "voice.wav", 110), tmp_path / "own/sad.wav", tmp_path / "own/whisper.wav"
    acting.make({"sad": str(sad), "whisper": str(whisper)}, voice, "cpu", lambda *step: None)
    assert tone(sad) > 0.9 and abs(tone(whisper)) < 0.3


def test_a_whisper_is_loud_and_quiet_where_the_voice_was(tmp_path):
    samples, rate = audio.read_audio(buzz(tmp_path / "x.wav", 120))
    breath = acting.breath(samples, rate)
    assert len(breath) == len(samples)
    before, after = (audio.frame_levels(sound, rate) for sound in (samples, breath))
    assert np.corrcoef(before, after)[0, 1] > 0.9


def test_a_clip_that_goes_wrong_is_not_kept(tmp_path, changers, monkeypatch):
    voice, sad = buzz(tmp_path / "voice.wav", 110), tmp_path / "own/sad.wav"
    monkeypatch.setattr(Changer, "generate", lambda self, wav: torch.zeros(1, 48_000))
    with pytest.raises(audio.AudioError):
        acting.make({"sad": str(sad)}, voice, "cpu", lambda *step: None)
    assert not sad.exists()


def test_a_deleted_voice_does_not_come_back(tmp_path, changers):
    voice = buzz(tmp_path / "voice.wav", 110)
    with pytest.raises(FileNotFoundError):
        acting.make({"sad": str(tmp_path / "gone/feelings/sad.wav")}, voice, "cpu", lambda *step: None)
    assert not (tmp_path / "gone").exists()


@pytest.mark.parametrize("hertz", [95, 120, 145, 180, 220, 260])
def test_how_high_a_voice_is(tmp_path, hertz):
    assert acting.pitch(*audio.read_audio(buzz(tmp_path / "x.wav", hertz))) == pytest.approx(hertz, rel=0.03)


def test_every_feeling_comes_with_two_actors():
    clips = {file.name for file in acting.ACTED.glob("*.flac")}
    assert clips == {f"{feeling}-{actor}.flac" for feeling in FEELINGS for actor in ("high", "low")}
    for file in acting.ACTED.glob("*.flac"):
        assert 4 < sf.info(file).duration < 13 and sf.info(file).channels == 1
