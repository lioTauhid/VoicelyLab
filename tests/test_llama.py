"""The models that run in llama.cpp, against a stand-in for its server."""

import json
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import numpy as np
import psutil
import pytest

from kontholab import catalog, downloads, paths
from kontholab.engines import fish_s2, llama, qwen3_tts, qwen3_tts_bn, voxcpm2, zonos3

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a script with a #! line")


STAND_IN = Path(__file__).with_name("fake_llama.py")


class Engine(llama.Engine):
    folder, model, helper = "hum", "hum.gguf", "helper.gguf"
    rate, frames_per_second = 48_000, 10


@pytest.fixture
def model(home):
    """A downloaded model with its server, still packed. Gives the list of requests the server got."""
    (home / "models/hum").mkdir(parents=True)
    (home / "models/hum/hum.gguf").touch()
    archive = catalog.files_of(catalog.LLAMA)[0].local(paths.models_dir())
    archive.parent.mkdir()
    converter = home / "converter"
    converter.write_text('#!/bin/sh\n[ "$1$2" = --tensor-typesound=f32 ] && echo "$5 of $(cat "$3")" > "$4"\n')
    with tarfile.open(archive, "w:gz") as files:
        for name, file in (("llama-server", STAND_IN), ("llama-quantize", converter)):
            program = files.gettarinfo(file, f"llama-1/{name}")
            program.mode = 0o755
            files.addfile(program, open(file, "rb"))
    voice = home / "voice.wav"
    voice.write_bytes(b"a voice")

    def requests():
        return [json.loads(line) for line in (home / "models/hum/hum.gguf.requests").read_text().splitlines()]

    requests.voice = voice
    return requests


@pytest.mark.parametrize(
    ("name", "module"),
    [
        ("voxcpm2", voxcpm2),
        ("qwen3-tts", qwen3_tts),
        ("qwen3-tts-bn", qwen3_tts_bn),
        ("fish-s2", fish_s2),
        ("zonos3", zonos3),
    ],
)
def test_looks_for_the_files_that_are_downloaded(name, module):
    engine = module.Engine
    assert catalog.model(name).packages == (catalog.LLAMA, engine.folder)
    assert {engine.model, engine.helper} == {file.path for file in catalog.files_of(engine.folder)}


def gone(pid: int) -> bool:
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
            return True
        time.sleep(0.02)
    return False


def test_speaks_in_the_given_voice(model):
    engine, seen = Engine("cpu"), []
    engine.set_voice(str(model.voice), "words of the clip")
    sound = engine.say("Hello there, how are you?", "en", seen.append)
    assert len(sound) == 48_000 and 0.24 < np.abs(sound).max() <= 0.25
    assert seen == sorted(seen) and 0 < seen[0] < seen[-1] < 1
    (request,) = model()
    assert request["input"] == "Hello there, how are you?" and request["lang"] == "en"
    assert request["speaker_ref_b64"] == "YSB2b2ljZQ==" and request["speaker_ref_text"] == "words of the clip"
    assert "none" in request["options"] and "127.0.0.1" in request["options"]


def test_a_clip_that_went_wrong_is_made_again(model):
    engine = Engine("cpu")
    engine.set_voice(str(model.voice), "")
    assert len(engine.say("a pause", "en", lambda f: None)) == 48_000  # not the one with 2 s of silence
    assert len(model()) == 2
    # Never right: after three takes the shortest is used.
    assert len(engine.say("endless", "en", lambda f: None)) == 4 * 48_000
    assert len(model()) == 5


def test_the_last_try_goes_by_the_sound_of_the_voice_alone(model):
    class Continuing(qwen3_tts.Engine):
        folder, model, helper = "hum", "hum.gguf", "helper.gguf"
        rate = 48_000

    engine = Continuing("cpu")
    engine.set_voice(str(model.voice), "words of the clip")
    engine.say("endless", "en", lambda f: None)
    assert [request["speaker_ref_text"] for request in model()] == ["words of the clip"] * 2 + [""]


def test_the_bangla_version_gets_the_letters_it_has_learned(model):
    class Bangla(qwen3_tts_bn.Engine):
        folder, model, helper = "hum", "hum.gguf", "helper.gguf"
        rate = 48_000

    engine = Bangla("cpu")
    engine.set_voice(str(model.voice), "প\u09dcা হ\u09df")
    engine.say("আষা\u09dd, কোথা\u09df", "bn", lambda f: None)
    (request,) = model()
    assert request["speaker_ref_text"] == "প\u09a1\u09bcা হ\u09af\u09bc"
    assert request["input"] == "আষা\u09a2\u09bc, কোথা\u09af\u09bc" and request["lang"] == "en"


@pytest.mark.parametrize(
    ("seconds", "gap", "expected", "odd"),
    [(4, 0, 4, False), (4, 0.8, 5, False), (4, 1.5, 5, True), (9.5, 0, 4, True), (1.8, 0, 4, True), (0, 0, 1, True)],
)
def test_what_counts_as_a_clip_that_went_wrong(seconds, gap, expected, odd):
    tone = np.sin(np.arange(int(seconds * 24_000)) / 9) * 0.2
    half = len(tone) // 2
    clip = np.concatenate([tone[:half], np.zeros(int(gap * 24_000)), tone[half:], np.zeros(48_000)])
    assert (llama._oddness(clip, 24_000, expected) >= 1) == odd
    assert llama._oddness(clip / 100, 24_000, expected) >= 1  # a faint noise is never right


def test_nothing_in_brackets_is_left_out(model):
    class Skipping(Engine):
        skips_brackets = True

    engine = Skipping("cpu")
    engine.set_voice(str(model.voice), "")
    texts = {
        "(A remark.) And more (here).": "A remark. And more, here.",
        "On Monday (it rained), we left [early]": "On Monday, it rained, we left, early",
        "দোকানটা (মোড়েরটা) আজ বন্ধ।": "দোকানটা, মোড়েরটা, আজ বন্ধ।",
        "Nothing to change, right?": "Nothing to change, right?",
    }
    for text in texts:
        engine.say(text, "en", lambda f: None)
    assert list(dict.fromkeys(request["input"] for request in model())) == list(texts.values())


def test_unpacks_the_server_once(model, home):
    program = llama.program("llama-server")
    assert Path(program).read_bytes() == STAND_IN.read_bytes()
    catalog.files_of(catalog.LLAMA)[0].local(paths.models_dir()).write_bytes(b"no longer needed")
    assert llama.program("llama-server") == program and not list(home.rglob("*.part"))


def test_slow_numbers_are_converted_once_for_the_cpu(model, home):
    class Slow(Engine):
        helper, not_bf16 = "helper-BF16.gguf", ("sound=f32",)

    folder = home / "models/hum"
    (folder / Slow.helper).write_text("numbers")
    for device, used in (("mps", "helper-BF16.gguf"), ("cpu", "helper-Q8_0.gguf"), ("cpu", "helper-Q8_0.gguf")):
        engine = Slow(device)
        engine.set_voice(str(model.voice), "")
        engine.say("hello", "en", lambda f: None)
        assert str(folder / used) in model()[-1]["options"]
        (folder / Slow.helper).write_text("changed")  # the second time it is not made again
    assert (folder / "helper-Q8_0.gguf").read_text() == "Q8_0 of changed\n"
    assert not list(folder.glob("*.part"))


def test_a_refused_text_does_not_end_the_server(model):
    engine = Engine("cpu")
    engine.set_voice(str(model.voice), "")
    with pytest.raises(RuntimeError, match="cannot be spoken"):
        engine.say("error", "en", lambda f: None)
    assert len(engine.say("fine", "en", lambda f: None)) == 48_000


def test_ends_when_the_server_does(model, home):
    """The app then says so and starts a fresh process next time."""
    engine = Engine("cpu")
    engine.set_voice(str(model.voice), "")
    with pytest.raises(SystemExit, match="stopped"):
        engine.say("crash", "en", lambda f: None)
    (home / "models/hum/hum.gguf").unlink()
    with pytest.raises(SystemExit, match="could not start"):
        Engine("cpu")


def test_the_server_never_outlives_a_killed_process(model):
    script = (
        "from tests.test_llama import Engine; import sys, time; e = Engine('cpu')\n"
        f"e.set_voice({str(model.voice)!r}, ''); e.say('hello', 'en', lambda f: None)\n"
        "print('ready', flush=True); time.sleep(60)"
    )
    with subprocess.Popen([sys.executable, "-c", script], cwd=paths.PROJECT_ROOT, stdout=subprocess.PIPE) as worker:
        assert worker.stdout.readline() == b"ready\n"
        server = model()[0]["pid"]
        assert psutil.pid_exists(server)
        worker.send_signal(signal.SIGKILL)  # what "Stop" does
        assert gone(server)


def test_the_guard_ends_quietly_with_its_program():
    """It used to crash, which left a crash report on the Mac each time."""
    command = [sys.executable, "-m", "kontholab.guard", sys.executable, "-c", "raise SystemExit(7)"]
    with subprocess.Popen(command, cwd=paths.PROJECT_ROOT, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as guard:
        assert guard.wait(20) == 7 and guard.stderr.read() == b""


def test_address_of_a_github_release():
    file = downloads.RemoteFile("https://github.com/a/b", "v1", "c.zip", 1, "", "")
    assert file.url == "https://github.com/a/b/releases/download/v1/c.zip"
