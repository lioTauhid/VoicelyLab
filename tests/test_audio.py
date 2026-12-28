import av
import numpy as np
import pytest
import sounddevice as sd
import soundfile as sf

from kontholab import audio, results, voices


def test_reference_is_trimmed_levelled_and_24k(speech):
    rate = 48_000
    quiet = np.random.default_rng(0).normal(0, 0.0002, rate * 2).astype(np.float32)
    clip = np.concatenate([quiet, speech(7, rate, level=0.04, noise=0.0002), quiet])
    reference = audio.prepare_reference(clip, rate)
    assert 6.5 < reference.seconds < 7.6
    assert abs(len(reference.samples) / audio.RATE - reference.seconds) < 0.01
    assert np.abs(reference.samples).max() <= 0.96
    assert np.abs(reference.samples).max() > 0.2  # the quiet recording was made louder
    assert not reference.warnings and not reference.shortened


def test_long_reference_is_cut_in_a_pause(speech):
    reference = audio.prepare_reference(speech(40), audio.RATE)
    assert reference.shortened
    assert audio.MAX_REFERENCE - 3 <= reference.seconds <= audio.MAX_REFERENCE
    assert np.abs(reference.samples[-1200:]).max() < 0.1  # it ends quietly, not inside a word


def said(speech, *parts):
    """Speech and, for every second number, silence of so many seconds. A little noise is behind all of it."""
    sounds = [np.zeros(int(part * audio.RATE)) if index % 2 else speech(part) for index, part in enumerate(parts)]
    clip = np.concatenate(sounds)
    return (clip + np.random.default_rng(2).normal(0, 0.0003, len(clip))).astype(np.float32)


@pytest.mark.parametrize(
    "parts, end",
    [
        ((8, 0.6, 8, 0.6, 9, 0.6, 8), 26.2),  # the limit is inside the fourth sentence
        ((8, 0.6, 8, 0.6, 7, 0.3, 4, 0.3, 8), 16.6),  # only commas stand closer to it
        ((8, 0.4, 8, 0.4, 8, 0.4, 8), 24.8),  # somebody who never pauses for long
        ((8, 0.6, 8, 0.6, 9, 3, 8), 26.2),  # nor is one long pause a reason to end sooner
        ((10, 3, 12, 0.5, 9), 25.0),
    ],
)
def test_a_long_recording_ends_with_a_whole_sentence(speech, parts, end):
    reference = audio.prepare_reference(said(speech, *parts), audio.RATE)
    assert reference.shortened and reference.seconds == pytest.approx(end + audio.MARGIN * audio.FRAME, abs=0.3)


def test_a_recording_that_breaks_off_ends_a_sentence_earlier(speech):
    clip = said(speech, 9, 0.6, 9, 0.6, 3.2)
    reference = audio.prepare_reference(clip, audio.RATE)
    assert reference.shortened and reference.seconds == pytest.approx(18.6 + audio.MARGIN * audio.FRAME, abs=0.1)
    for whole in (said(speech, 9, 0.6, 9, 0.6, 3.2, 0.5), said(speech, 9, 0.6, 3.2)):  # it ends; it is short already
        assert not audio.prepare_reference(whole, audio.RATE).shortened
    assert not audio.prepare_reference(clip, audio.RATE, finished=True).shortened


def test_the_click_that_ends_a_recording_is_left_out(speech):
    clip = said(speech, 8, 0.9, 0.03, 0.05)
    clip[-3000:-2200] = 0.2
    reference = audio.prepare_reference(clip, audio.RATE)
    assert 7.7 < reference.seconds < 8.3
    short = said(speech, 1.5, 0.9, 0.5)  # but a short last word stays
    assert audio.prepare_reference(short, audio.RATE).seconds > 2.6


@pytest.mark.parametrize(
    "options, word",
    [({"seconds": 2.5}, "Only"), ({"seconds": 7, "level": 4.0}, "distorted")],
)
def test_reference_warnings(speech, options, word):
    clip = np.clip(speech(**options), -1, 1)
    assert any(word in warning for warning in audio.prepare_reference(clip, audio.RATE).warnings)


def test_silent_or_tiny_recordings_are_refused(speech):
    with pytest.raises(audio.AudioError, match="silent"):
        audio.prepare_reference(np.zeros(48_000, np.float32), 48_000)
    with pytest.raises(audio.AudioError, match="less than one second"):
        audio.prepare_reference(speech(0.4), audio.RATE)


@pytest.mark.parametrize("suffix, codec", [("wav", None), ("flac", None), ("mp3", None), ("m4a", "aac"), ("mp4", "aac")])
def test_reads_common_files(tmp_path, speech, suffix, codec):
    path, clip = tmp_path / f"গলা.{suffix}", speech(3, 44_100)
    if codec is None:
        sf.write(path, np.stack([clip, clip], axis=1), 44_100)
    else:
        with av.open(str(path), "w") as container:
            stream = container.add_stream(codec, rate=44_100, layout="mono")
            frame = av.AudioFrame.from_ndarray(clip[None], format="fltp", layout="mono")
            frame.sample_rate = 44_100
            for packet in [*stream.encode(frame), *stream.encode(None)]:
                container.mux(packet)
    samples, rate = audio.read_audio(path)
    assert samples.ndim == 1 and samples.dtype == np.float32
    assert abs(len(samples) / rate - 3) < 0.15
    assert abs(np.sqrt((samples**2).mean()) - np.sqrt((clip**2).mean())) < 0.02
    short, _ = audio.read_audio(path, max_seconds=1)
    assert abs(len(short) / rate - 1) < 0.1


def test_unreadable_file(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("not audio")
    with pytest.raises(audio.AudioError):
        audio.read_audio(path)


def test_every_piece_is_equally_loud(speech):
    """ZONOS3 speaks one sentence softly and shouts the next."""
    rate = 24_000
    pieces = [audio.trimmed(speech(3, rate, level, noise=0), rate) for level in (0.01, 0.6)]
    soft, shouted = (np.sqrt((piece**2).mean()) for piece in pieces)
    assert soft == pytest.approx(shouted, rel=0.2) and np.abs(pieces).max() <= 0.95


def test_silence_around_a_piece_goes():
    rate = 24_000
    tone = 0.3 * np.sin(np.arange(rate) * 0.05).astype(np.float32)
    padded = np.concatenate([np.zeros(rate // 2, np.float32), tone, np.zeros(rate, np.float32)])
    assert 1.0 < len(audio.trimmed(padded, rate)) / rate < 1.2
    assert len(audio.trimmed(np.zeros(rate, np.float32), rate)) == len(audio.trimmed(tone[:0], rate)) == 0


def test_voices_are_saved_renamed_and_deleted(speech):
    reference = audio.prepare_reference(speech(6), audio.RATE)
    first = voices.create(voices.free_name("আমার  কণ্ঠ"), "আজ  সকালে", reference)
    second = voices.create(voices.free_name("আমার কণ্ঠ"), "", reference)
    assert [v.name for v in voices.load_all()] == ["আমার কণ্ঠ", "আমার কণ্ঠ 2"]
    first.transcript = " নতুন কথা "
    voices.save(first)
    assert voices.load_all()[0].transcript == "নতুন কথা"
    (second.folder / "voice.json").write_text("broken")
    assert [v.id for v in voices.load_all()] == [first.id]
    voices.delete(first)
    assert voices.load_all() == []


def test_the_clip_of_a_new_voice_can_end_earlier(speech):
    voice = voices.draft("Me", "", audio.prepare_reference(speech(8), audio.RATE))
    before, rate = audio.read_audio(voice.original)
    voices.shorten(voice, 5.5)
    after, _ = audio.read_audio(voice.original)
    assert voice.seconds == 5.5 == len(after) / rate and abs(after[-1]) < 1e-3
    assert np.allclose(after[rate : 5 * rate], before[rate : 5 * rate], atol=1e-4)
    assert [file.name for file in voice.folder.glob("*.wav")] == ["reference.wav"]


def test_a_voice_can_use_its_cleaned_clip(speech):
    voice = voices.create("Me", "words", audio.prepare_reference(speech(6), audio.RATE))
    assert voice.wav == voice.original
    voice.clean = True
    assert voice.wav == voice.original  # as long as there is no cleaned one
    voice.cleaned.write_bytes(voice.original.read_bytes())
    voices.save(voice)
    (again,) = voices.load_all()
    assert again.wav == again.cleaned != again.original
    info = again.folder / "voice.json"  # as an earlier version of the app wrote it
    info.write_text(info.read_text(encoding="utf-8").replace('"clean": true', '"other": 1'), encoding="utf-8")
    assert voices.load_all()[0].wav == again.original


def test_results_survive_a_restart():
    run = results.new_run("একটা কথা", "আমার কণ্ঠ")
    run.results.append(results.Result("pocket", "cpu", 2.0, 1.0, 500.0, 0.8))
    run.save()
    results.new_run("nothing finished", "x")
    assert results.load_recent() == [run]
    run.delete()
    assert results.load_recent() == []


class FakeSpeaker:
    """Asks for sound the way a real speaker does, and keeps it instead of playing it."""

    opened: "FakeSpeaker"

    def __init__(self, samplerate, channels, dtype, latency, callback):
        self.samplerate, self.channels, self.latency, self._callback = samplerate, channels, latency, callback
        self.active, self.heard = False, np.zeros((0, channels), np.float32)
        FakeSpeaker.opened = self

    def start(self):
        self.active = True

    def abort(self):
        self.active = False

    close = abort

    def ask(self, frames):
        block = np.full((frames, self.channels), np.nan, np.float32)
        try:
            self._callback(block, frames, None, None)
        except sd.CallbackStop:
            self.active = False
        self.heard = np.concatenate([self.heard, block])
        return block


@pytest.fixture
def speaker(monkeypatch):
    monkeypatch.setattr(sd, "OutputStream", FakeSpeaker)
    monkeypatch.setattr(sd, "query_devices", lambda kind: {"default_samplerate": 48_000.0, "max_output_channels": 2})
    monkeypatch.setattr(audio, "_devices", lambda: sd)
    return FakeSpeaker


def test_a_clip_is_played_whole_and_without_holes(speaker, speech):
    clip = speech(1.5)
    player = audio.Player()
    player.play(clip, audio.RATE)
    stream = speaker.opened
    # Each redraw of the window delays the sound. With only 5 ms in hand, as when the stream was
    # opened at the clip's own rate, every one of them cut a hole that was heard as a buzz.
    assert stream.samplerate == 48_000 and stream.latency >= 0.1

    progress = []
    while player.playing:
        stream.ask(4096)
        progress.append(player.fraction)
    wanted = audio.resample(clip, audio.RATE, 48_000)
    assert np.array_equal(stream.heard[: len(wanted), 0], wanted)
    assert np.array_equal(stream.heard[:, 0], stream.heard[:, 1])
    after = stream.heard[len(wanted) :]
    assert not after.any() and len(after) > stream.latency * 48_000  # so the last word is not cut off
    assert progress == sorted(progress) and progress[0] < 0.05 and progress[-1] == 1.0


def test_jumping_inside_a_clip(speaker, speech):
    clip = speech(2, 48_000)
    player = audio.Player()
    player.play(clip, 48_000, start=0.5)
    assert np.array_equal(speaker.opened.ask(1000)[:, 0], clip[48_000:49_000])
    player.seek(0.25)
    assert np.array_equal(speaker.opened.ask(1000)[:, 0], clip[24_000:25_000])
    player.stop()
    assert not player.playing and player.fraction == 0.0


def test_a_missing_speaker_is_explained(speaker, speech, monkeypatch):
    def broken(kind):
        raise sd.PortAudioError("no device")

    monkeypatch.setattr(sd, "query_devices", broken)
    player = audio.Player()
    with pytest.raises(audio.AudioError, match="No speaker"):
        player.play(speech(1), audio.RATE)
    assert not player.playing and player.fraction == 0.0


def test_playing_a_clip_leaves_a_running_recording_alone(monkeypatch):
    class Microphone:
        def __init__(self, **options):
            pass

        start = stop = close = lambda self: None

    refreshed = []
    monkeypatch.setattr(sd, "_terminate", lambda: refreshed.append(True))  # closes every open stream
    monkeypatch.setattr(sd, "_initialize", lambda: None)
    monkeypatch.setattr(sd, "InputStream", Microphone)
    monkeypatch.setattr(sd, "OutputStream", FakeSpeaker)
    monkeypatch.setattr(sd, "query_devices", lambda kind: {"default_samplerate": 48_000.0, "max_output_channels": 2})
    recorder, player = audio.Recorder(), audio.Player()
    recorder.start()
    assert len(refreshed) == 1
    player.play(np.zeros(480, np.float32), 48_000)
    assert player.playing and len(refreshed) == 1
    recorder.stop()
    player.play(np.zeros(480, np.float32), 48_000)
    assert len(refreshed) == 2  # headphones plugged in since then are found again


def test_the_drawn_waveform_follows_the_loudness():
    clip = np.concatenate([np.full(100, 0.5), np.full(100, -0.25), np.zeros(100)])
    clip[150] = 1.0  # one click does not make a quiet part look loud
    bars = audio.waveform_bars(clip, 3)
    assert bars[0] == 1 and 0.4 < bars[1] < 0.6 and bars[2] == 0
    assert len(audio.waveform_bars(np.zeros(0), 5)) == 5
