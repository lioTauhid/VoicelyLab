"""Reading, cleaning, recording and playing audio."""

import math
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

RATE = 24_000  # every model here works at 24 kHz
MAX_REFERENCE = 15.0  # seconds; more slows the models down without improving the match
GOOD_REFERENCE = 5.0


class AudioError(Exception):
    """Carries a message that can be shown to the user as it is."""


def read_audio(path: str | Path, max_seconds: float = math.inf) -> tuple[np.ndarray, int]:
    """Read the start of any common audio (or video) file as mono float32."""
    try:
        with sf.SoundFile(str(path)) as file:
            count = int(min(file.frames, max_seconds * file.samplerate))
            samples = file.read(count, dtype="float32", always_2d=True)
            return samples.mean(axis=1), file.samplerate
    except (sf.LibsndfileError, RuntimeError):
        pass  # m4a, aac, mp4 and similar need FFmpeg, which PyAV brings along
    import av

    try:
        with av.open(str(path)) as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is None:
                raise AudioError("This file has no sound in it.")
            rate = stream.codec_context.sample_rate
            resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
            blocks, count = [], 0
            for frame in container.decode(stream):
                blocks += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
                count += frame.samples
                if count >= max_seconds * rate:
                    break
            blocks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    except (av.FFmpegError, OSError, ValueError) as error:
        raise AudioError("This file could not be read as audio.") from error
    if not blocks:
        raise AudioError("This file has no sound in it.")
    return np.concatenate(blocks).astype(np.float32), rate


def resample(samples: np.ndarray, rate: int, target: int) -> np.ndarray:
    return samples if rate == target else soxr.resample(samples, rate, target).astype(np.float32)


def write_wav(path: str | Path, samples: np.ndarray, rate: int) -> None:
    sf.write(str(path), np.clip(samples, -1.0, 1.0), rate, subtype="PCM_16")


def frame_levels(samples: np.ndarray, rate: int, step: float = 0.02) -> np.ndarray:
    """Loudness of each 20 ms frame in dBFS."""
    size = max(1, int(rate * step))
    count = len(samples) // size
    if count == 0:
        return np.array([-120.0])
    frames = samples[: count * size].reshape(count, size)
    return 20 * np.log10(np.sqrt((frames**2).mean(axis=1)) + 1e-6)


def _evened(samples: np.ndarray, rate: int) -> np.ndarray:
    """The same speech at -20 dBFS, the loudness of every voice and result. Pauses do not count."""
    levels = frame_levels(samples, rate)
    spoken = np.repeat(levels > np.percentile(levels, 95) - 25, max(1, int(rate * 0.02)))[: len(samples)]
    active = samples[: len(spoken)][spoken]
    loudness = np.sqrt((active**2).mean()) if len(active) else 0
    peak = np.abs(samples).max(initial=0)
    if loudness < 1e-5:
        return samples
    return samples * min(0.1 / loudness, 0.95 / peak)


@dataclass
class Reference:
    """A cleaned voice sample and what the user should know about it."""

    samples: np.ndarray
    seconds: float
    warnings: list[str] = field(default_factory=list)
    shortened: bool = False
    clipped: bool = False
    quiet: bool = False


def prepare_reference(samples: np.ndarray, rate: int) -> Reference:
    """Trim silence, keep the first usable seconds, even out the level, and check quality."""
    samples = np.nan_to_num(np.asarray(samples, dtype=np.float32))
    if len(samples) == 0 or np.abs(samples).max() < 1e-4:
        raise AudioError(
            "The recording is silent. Check that the right microphone is selected "
            "and that this app is allowed to use it."
        )
    clipped = float((np.abs(samples) >= 0.995).mean()) > 0.001
    samples = resample(samples - samples.mean(), rate, RATE)

    step = int(RATE * 0.02)
    levels = frame_levels(samples, RATE)
    loud = np.percentile(levels, 95)
    speech = np.flatnonzero(levels > loud - 32)
    margin = 8  # frames, 0.16 s
    first = max(0, speech[0] - margin)
    last = min(len(levels), speech[-1] + 1 + margin)
    samples, levels = samples[first * step : last * step], levels[first:last]

    shortened = len(samples) > MAX_REFERENCE * RATE
    if shortened:  # cut in the quietest moment of the last three seconds, not mid-word
        end = int(MAX_REFERENCE / 0.02)
        begin = end - int(3 / 0.02)
        smooth = np.convolve(levels[begin:end], np.ones(7) / 7, mode="same")
        cut = begin + int(smooth.argmin())
        samples, levels = samples[: cut * step], levels[:cut]

    seconds = len(samples) / RATE
    if seconds < 1.0:
        raise AudioError("There is less than one second of speech here. Record 5 to 15 seconds.")

    warnings = []
    if seconds < GOOD_REFERENCE:
        warnings.append(f"Only {seconds:.1f} s of speech. 5 to 15 seconds gives a closer match.")
    if clipped:
        warnings.append("The recording is distorted because it is too loud. Move back from the microphone.")
    quiet = loud < -45
    if quiet:
        warnings.append("The recording is very quiet. Move closer to the microphone.")

    samples = _evened(samples, RATE)
    fade = int(RATE * 0.01)
    samples[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
    samples[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return Reference(samples.astype(np.float32), seconds, warnings, shortened, clipped, bool(quiet))


def trimmed(samples: np.ndarray, rate: int) -> np.ndarray:
    """A generated piece without its silent start and end, as loud as all the others."""
    samples = _evened(samples, rate)
    levels = frame_levels(samples, rate)
    speech = np.flatnonzero(levels > max(-55.0, np.percentile(levels, 95) - 45))
    size = int(rate * 0.02)
    return samples[max(0, speech[0] - 2) * size : (speech[-1] + 4) * size] if len(speech) else samples[:0]


def _devices():
    """The sounddevice module, with an up-to-date device list: by itself it keeps the list from
    when the app started, and would miss headphones or a microphone plugged in later."""
    import sounddevice as sd

    if not Recorder.running:  # refreshing the list closes every stream, also one that is recording
        sd._terminate()
        sd._initialize()
    return sd


class Recorder:
    """Records the default microphone until stop() is called."""

    running = False

    def __init__(self):
        self._stream = None
        self._blocks: list[np.ndarray] = []
        self.rate = 48_000
        self.level = 0.0

    def start(self) -> None:
        sd = _devices()
        self._blocks, self.level = [], 0.0
        try:
            self.rate = int(sd.query_devices(kind="input")["default_samplerate"])
            self._stream = sd.InputStream(samplerate=self.rate, channels=1, dtype="float32", callback=self._on_audio)
            self._stream.start()
        except (sd.PortAudioError, ValueError) as error:
            self._stream = None
            raise AudioError("No microphone could be opened. Connect one, or choose an audio file.") from error
        Recorder.running = True

    def _on_audio(self, data, frames, time, status):
        self._blocks.append(data[:, 0].copy())
        self.level = float(np.abs(data).max())

    @property
    def seconds(self) -> float:
        return sum(map(len, self._blocks)) / self.rate

    def stop(self) -> tuple[np.ndarray, int]:
        Recorder.running = False
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        samples = np.concatenate(self._blocks) if self._blocks else np.zeros(0, np.float32)
        self._blocks = []
        return samples, self.rate


class Player:
    """Plays one clip at a time through the default speaker.

    Drawing the window keeps the sound waiting for a few thousandths of a second, 25 times a second
    while a clip plays. Opened at the clip's own 24 kHz the speaker had only 5 ms in hand, so each
    wait cut a hole in the sound, heard as a buzz under the voice. At the speaker's own rate, and
    with AHEAD seconds handed over early, the waits go unnoticed.
    """

    AHEAD = 0.2

    def __init__(self):
        self._stream = None
        self._samples = np.zeros(0, np.float32)
        self._rate = RATE
        self._position = 0
        self._lock = threading.Lock()

    @property
    def playing(self) -> bool:
        return self._stream is not None and self._stream.active

    @property
    def fraction(self) -> float:
        """How much of the clip has been heard; what was handed over early does not count yet."""
        if self._stream is None or len(self._samples) == 0:
            return 0.0
        heard = self._position - self._stream.latency * self._rate
        return min(1.0, max(0.0, heard / len(self._samples)))

    def play(self, samples: np.ndarray, rate: int, start: float = 0.0) -> None:
        self.stop()
        sd = _devices()
        try:
            speaker = sd.query_devices(kind="output")
            self._rate = int(speaker["default_samplerate"])
            self._samples = resample(np.asarray(samples, np.float32), rate, self._rate)
            self._position = int(np.clip(start, 0, 1) * len(self._samples))
            self._stream = sd.OutputStream(
                samplerate=self._rate,
                channels=min(2, speaker["max_output_channels"]),
                dtype="float32",
                latency=self.AHEAD,
                callback=self._fill,
            )
            self._stream.start()
        except (sd.PortAudioError, ValueError) as error:
            self._stream = None
            raise AudioError("No speaker or headphones could be opened.") from error

    def _fill(self, out, frames, time, status):
        import sounddevice as sd

        with self._lock:
            block = self._samples[self._position : self._position + frames]
            out[: len(block)] = block[:, None]
            out[len(block) :] = 0
            self._position += frames
            # Stopping throws away what has not been heard yet, so let that be silence.
            finished = self._position > len(self._samples) + 2 * self.AHEAD * self._rate
        if finished:
            raise sd.CallbackStop

    def seek(self, fraction: float) -> None:
        with self._lock:
            self._position = int(np.clip(fraction, 0, 1) * len(self._samples))

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.abort()
            self._stream.close()
            self._stream = None


def waveform_bars(samples: np.ndarray, bars: int) -> np.ndarray:
    """How loud each of `bars` equal slices is, as a share of the loudest one, for drawing."""
    if len(samples) == 0 or bars <= 0:
        return np.zeros(max(bars, 0))
    edges = np.linspace(0, len(samples), bars + 1).astype(int)
    heights = np.array([np.sqrt((samples[a:b] ** 2).mean()) if b > a else 0.0 for a, b in zip(edges[:-1], edges[1:])])
    top = heights.max()
    return heights / top if top > 0 and math.isfinite(top) else heights
