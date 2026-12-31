"""Runs one voice model in its own process.

    python -m kontholab.worker <model id> <cpu|mps>

The app talks to it with one JSON object per line. Keeping the model out of the app's own
process means a crash cannot take the window down, "Stop" is instant, and closing the
worker gives every byte of memory back.
"""

import contextlib
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

TAKES = 3  # how often a part is spoken at most when its words are checked
SOFTER = {"whisper": 0.6}  # every part is made equally loud, but a whisper that loud would be none


def _claim_stdout():
    """Keep the real stdout for our messages; send everything libraries print to stderr."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return channel


def peak_memory_mb() -> float:
    """The most memory needed so far by this process and any program it started.

    Model files that are read straight from disk count too.
    """
    import psutil

    own = psutil.Process()
    total = _peak(own)
    for helper in own.children(recursive=True):
        with contextlib.suppress(psutil.Error):  # it has ended in the meantime
            total += _peak(helper)
    return total / 1e6


def _peak(process) -> float:
    if sys.platform == "win32":
        return process.memory_info().peak_wset
    resident = process.memory_info().rss
    if process.pid == os.getpid():
        import resource

        most = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        resident = max(resident, most if sys.platform == "darwin" else most * 1024)
    if sys.platform != "darwin":
        return resident
    # On a Mac the resident size leaves out memory on the Apple GPU. The "footprint" that Activity
    # Monitor shows has it, but leaves out model files that are merely mapped. So take the larger.
    import ctypes

    usage = (ctypes.c_uint64 * 64)()  # struct rusage_info_v4: a 16-byte id, then 64-bit counters
    ctypes.CDLL(None).proc_pid_rusage(process.pid, 4, ctypes.byref(usage))
    return max(resident, usage[2 + 28])  # ri_lifetime_max_phys_footprint


def _say(engine, chunks: list[str], language: str, checker, report) -> tuple[list, int, list]:
    """Speak every part. With a checker, listen to each one and speak it again when words are wrong.

    Gives back the parts, how many were spoken in all, and what was heard in each one that was kept.
    """
    spoken, takes, heard = [], 0, []
    for index, chunk in enumerate(chunks):
        tries = []
        while not tries or not (tries[-1][0].right or len(tries) == TAKES):
            planned = takes + len(chunks) - index  # one more for every part that is spoken again
            samples = engine.say(chunk, language, lambda f, t=takes, n=planned: report(min(1.0, (t + f) / n)))
            takes += 1
            if checker is None:
                break
            tries.append((checker.check(samples, engine.rate, chunk), samples))
        if tries:
            found, samples = tries[-1] if tries[-1][0].right else max(tries, key=lambda one: one[0].score)
            heard.append(found)
        spoken.append(samples)
        report(takes / (takes + len(chunks) - index - 1))
    return spoken, takes, heard


def _set_voice(engine, model, wav: str, words: str) -> None:
    """Hand over the voice sample. A model that is also told its words gets nothing else that is said in it,
    and of a voice that was saved with a longer clip only the first whole sentences."""
    from . import audio, listen

    if model.needs_transcript:
        samples, rate = audio.read_audio(wav)
        fitting, words = listen.only_its_words(samples, rate, words, audio.MAX_REFERENCE)
        if fitting is not samples:
            with tempfile.TemporaryDirectory() as own:
                part = str(Path(own) / "voice.wav")
                audio.write_wav(part, fitting, rate)
                engine.set_voice(part, words)
            return
    engine.set_voice(wav, words)


def _act(engine, model, parts: list, request: dict, checker, report) -> tuple[list, int, list]:
    """Speak every part with its feeling, by handing over the clip in which the voice has it.

    What has the same feeling is spoken in one go, because every change of the clip takes a while. A model that
    cannot copy a feeling is not given any, so it speaks every part with the voice as it is."""
    from . import acting

    clips = {"": (request["reference"], request["transcript"]), **request.get("feelings", {})}
    feelings = [part.feeling if part.feeling in clips else "" for part in parts]
    acted = {feeling: clips[feeling][0] for feeling in feelings if feeling}
    acting.make(acted, request["reference"], engine.device, report)
    spoken, takes, heard, done = [None] * len(parts), 0, [], 0
    for feeling in dict.fromkeys(feelings):
        places = [place for place, one in enumerate(feelings) if one == feeling]
        _set_voice(engine, model, *clips[feeling])
        words = [parts[place].words for place in places]
        start, share = done / len(parts), len(places) / len(parts)
        some, more, found = _say(
            engine,
            words,
            request["language"],
            checker,
            lambda fraction, start=start, share=share: report(start + fraction * share),
        )
        for place, samples in zip(places, some):
            spoken[place] = samples
        takes, heard, done = takes + more, heard + found, done + len(places)
    return spoken, takes, heard


def _joined(pieces: list, spoken: list, rate: int, speed: float):
    """The spoken parts at the wanted speed, with their pauses between them. Empty when no part has any sound."""
    import numpy as np

    from . import audio, pace

    parts = [pace.paced(audio.trimmed(part, rate), rate, speed) for part in spoken]
    if not any(map(len, parts)):
        return np.zeros(0, np.float32)
    sounds, following = [], iter(parts)
    for piece in pieces:
        if piece.words:
            sound = next(following)
            sounds.append(sound * SOFTER[piece.feeling] if piece.feeling in SOFTER else sound)
        sounds.append(np.zeros(int(rate * piece.pause), np.float32))
    return np.concatenate(sounds)


def speak(engine, model, request: dict, report) -> dict:
    """Speak request["text"] in the voice of request["reference"] and save it."""
    from . import audio, bangla, finish, listen, text

    language = request["language"]
    pieces = text.script(request["text"], model.chunk_chars, bangla.speakable if language == "bn" else str)
    parts = [piece for piece in pieces if piece.words]
    if not parts:
        raise ValueError("There is no text to speak.")

    started = time.perf_counter()
    if hasattr(engine, "speed"):
        engine.speed = request["speed"]
    checker = None
    if request["check"] and listen.can_check(language):
        checker = listen.Checker(request["reference"], language)
    spoken, takes, heard = _act(engine, model, parts, request, checker, report)
    samples = _joined(pieces, spoken, engine.rate, 1.0 if hasattr(engine, "speed") else request["speed"])
    if len(samples) == 0:
        raise ValueError("The model found nothing to say in this text.")
    if request["finish"]:
        samples = finish.finished(samples, engine.rate)
    elapsed = time.perf_counter() - started
    audio.write_wav(request["output"], samples, engine.rate)
    letters = sum(part.letters for part in heard)
    return {
        "device": engine.device,
        "audio_seconds": len(samples) / engine.rate,
        "work_seconds": elapsed,
        "peak_mb": peak_memory_mb(),
        "again": takes - len(parts),
        "clear": 1 - sum(part.wrong for part in heard) / letters if letters else None,
    }


def main() -> None:
    channel = _claim_stdout()

    def send(event: str, **data):
        channel.write(json.dumps({"event": event, **data}) + "\n")

    model_id, device = sys.argv[1:3]
    # Every file is on disk already: never let a library look online.
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    # Without this, PyTorch keeps every used piece of Apple GPU memory: Chatterbox took 20 GB, not 8.
    os.environ.setdefault("PYTORCH_MPS_LOW_WATERMARK_RATIO", "0.4")
    try:
        from . import catalog, engines

        started = time.perf_counter()
        model = catalog.model(model_id)
        engine = engines.create(model_id, device)
        send("ready", device=engine.device, load_seconds=time.perf_counter() - started)
    except Exception as error:
        send("failed", message=str(error) or type(error).__name__, detail=traceback.format_exc())
        return

    last = 0.0

    def report(fraction: float, learning: str = ""):
        nonlocal last
        now = time.monotonic()
        if now - last > 0.1 or fraction >= 1 or learning:
            last = now
            send("progress", fraction=fraction, learning=learning)

    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            send("done", **speak(engine, model, json.loads(line), report))
        except Exception as error:
            send("failed", message=str(error) or type(error).__name__, detail=traceback.format_exc())


if __name__ == "__main__":
    main()
