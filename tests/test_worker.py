import json
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from kontholab import catalog, finish, listen, paths, worker
from kontholab.listen import Heard


@pytest.fixture
def ask(tmp_path):
    reference = tmp_path / "ref.wav"
    sf.write(reference, [0.0] * 2400, 24_000)

    def run(*texts, language="en", finished=False, speed=1.0):
        same = {"language": language, "reference": str(reference), "transcript": "x"}
        same |= {"check": True, "finish": finished, "speed": speed}
        requests = [{"text": t, "output": str(tmp_path / f"{i}.wav"), **same} for i, t in enumerate(texts)]
        done = subprocess.run(
            [sys.executable, "-m", "tests.fake_worker", "pocket", "cpu"],
            input="".join(json.dumps(r) + "\n" for r in requests),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=paths.PROJECT_ROOT,
            timeout=30,
        )
        return done.returncode, [json.loads(line) for line in done.stdout.splitlines()], done.stderr

    return run


def test_speaks_reports_and_saves(ask, tmp_path):
    code, events, stderr = ask("Hello there. " * 40, "আবার ৫")
    assert code == 0
    assert [e["event"] for e in events if e["event"] != "progress"] == ["ready", "done", "done"]
    fractions = [e["fraction"] for e in events if e["event"] == "progress"]
    assert max(fractions) == 1.0
    long, short = (e for e in events if e["event"] == "done")
    assert long["audio_seconds"] > 1.5 > short["audio_seconds"] > 0.9
    assert long["peak_mb"] > 20 and long["device"] == "cpu"
    assert long["clear"] is None and long["again"] == 0  # the listening models are not there, so nothing is checked
    assert sf.info(tmp_path / "0.wav").samplerate == 24_000
    assert "a library that prints" in stderr  # kept away from the messages


def test_one_failure_does_not_stop_the_next(ask):
    _, events, _ = ask("error", "fine")
    kinds = [e["event"] for e in events if e["event"] != "progress"]
    assert kinds == ["ready", "failed", "done"]
    assert events[1]["message"] == "this text cannot be spoken" and "Traceback" in events[1]["detail"]


def test_empty_text_is_refused(ask):
    _, events, _ = ask("   ")
    assert events[-1]["event"] == "failed" and "no text" in events[-1]["message"]


def test_text_that_gives_no_sound_is_reported(ask, tmp_path):
    _, events, _ = ask("nothing")
    assert events[-1]["event"] == "failed" and "nothing to say" in events[-1]["message"]
    assert not (tmp_path / "0.wav").exists()


def test_pauses_and_speed(ask, tmp_path):
    """The stand-in hums for one second, whatever it has to say."""
    lengths = [e["audio_seconds"] for e in ask("One", "One [pause 2s] two", "[pause 1s] one\n\ntwo")[1] if e["event"] == "done"]
    assert lengths == pytest.approx([1.0, 4.0, 3.7], abs=0.1)
    slow = [e["audio_seconds"] for e in ask("One", "One [pause 2s] two", speed=0.8)[1] if e["event"] == "done"]
    assert slow == pytest.approx([1.25, 4.5], abs=0.1)  # the pause is as long as it says


def test_a_model_with_its_own_speed_uses_that(tmp_path):
    class Reader:
        rate, device, speed = 24_000, "cpu", 1.0

        def set_voice(self, wav, transcript):
            pass

        def say(self, text, language, tick):
            return (0.3 * np.sin(np.arange(int(24_000 / self.speed)) * 0.05)).astype(np.float32)

    request = {"text": "One", "language": "en", "reference": "", "transcript": "", "check": False, "finish": False}
    request |= {"output": str(tmp_path / "x.wav"), "speed": 0.8}
    done = worker.speak(Reader(), catalog.model("openvoice"), request, lambda fraction: None)
    assert done["audio_seconds"] == pytest.approx(1.25, abs=0.05)  # and is not slowed down once more


@pytest.mark.parametrize("model, seconds", [("omnivoice", 1.0), ("zonos3", 3.0)])
def test_only_a_model_that_is_told_the_words_gets_a_shorter_clip(tmp_path, monkeypatch, model, seconds):
    class Engine:
        def set_voice(self, wav, transcript):
            assert transcript == "its words"
            self.seconds = sf.info(wav).duration

    recording = tmp_path / "voice.wav"
    sf.write(recording, np.zeros(3 * 24_000), 24_000)
    asked = []

    def only_its_words(samples, rate, words, most):
        asked.append(most)
        return samples[:rate], words

    monkeypatch.setattr(listen, "only_its_words", only_its_words)
    engine = Engine()
    worker._set_voice(engine, catalog.model(model), str(recording), "its words")
    assert engine.seconds == seconds and sf.info(recording).duration == 3
    assert asked == ([catalog.model(model).clip_seconds] if catalog.model(model).needs_transcript else [])


def test_a_finished_result_is_as_loud_as_promised(ask, tmp_path):
    ask("Hello there.", finished=True)
    samples, rate = sf.read(tmp_path / "0.wav")
    assert finish.loudness(samples, rate) == pytest.approx(finish.LOUDNESS, abs=0.5)


class Speaker:
    """Every take is a different number, so it is clear which one was kept."""

    rate = 24_000

    def __init__(self):
        self.said = []

    def say(self, text, language, tick):
        self.said.append(text)
        tick(0.5)
        tick(1.0)
        return np.full(4, len(self.said), np.float32)


class Listener:
    """Gives a prepared answer for each take: how many of 100 letters are wrong, and the voice match."""

    def __init__(self, *answers):
        self._answers = iter(answers)

    def check(self, samples, rate, words):
        wrong, match = next(self._answers)
        return Heard(wrong, 100, wrong < 3, match)


@pytest.mark.parametrize(
    "answers, said, kept, wrong",
    [
        ([(0, 0.7), (2, 0.6)], ["one", "two"], [1, 2], [0, 2]),  # right at once
        ([(9, 0.9), (1, 0.4), (0, 0.7)], ["one", "one", "two"], [2, 3], [1, 0]),  # right the second time
        ([(30, 0.7), (4, 0.6), (6, 0.8), (0, 0.7)], ["one"] * 3 + ["two"], [3, 4], [6, 0]),  # never quite right
    ],
)
def test_unclear_parts_are_spoken_again_and_the_best_is_kept(answers, said, kept, wrong):
    engine, progress = Speaker(), []
    spoken, takes, heard = worker._say(engine, ["one", "two"], "en", Listener(*answers), progress.append)
    assert engine.said == said and takes == len(said)
    assert [int(samples[0]) for samples in spoken] == kept and [part.wrong for part in heard] == wrong
    assert all(0 < fraction <= 1 for fraction in progress) and progress[-1] == 1


def test_without_a_listener_every_part_is_spoken_once():
    spoken, takes, heard = worker._say(Speaker(), ["one", "two"], "en", None, lambda fraction: None)
    assert (len(spoken), takes, heard) == (2, 2, [])
