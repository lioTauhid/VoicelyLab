"""The last step for every result: from raw model output to the sound of a finished recording.

VoiceStudio (voicestudio.sh) runs the same OmniVoice model as this app, and then gives each result
its "Broadcast" finish. This follows that finish, in our own code: rumble goes, warmth and clarity
come up a little, quiet and loud words are brought closer together, and the whole gets as loud as a
finished recording, without a peak that could crackle.

It is gentler than theirs. With a compressor and as much evening out as they use, the voice was less
like the original (a voice match of 0.80 where the raw speech had 0.84). This way it stays the same.
"""

import numpy as np

LOUDNESS = -16.0  # dBFS of the speech in a finished result
CEILING = -1.0  # dBFS; no sample is louder than this
HOP = 0.01  # seconds between two measurements of the loudness
SOFT = 80  # milliseconds in which the limiter goes down before a peak and comes up again after it


def finished(samples: np.ndarray, rate: int) -> np.ndarray:
    samples = np.asarray(samples, dtype=np.float64)
    if len(samples) < rate // 10 or np.abs(samples).max() < 1e-4:
        return samples.astype(np.float32)
    samples = _toned(samples, rate)
    samples = _steadied(samples, rate)
    # Limiting a peak takes a little loudness away again, so come closer in two rounds.
    for _ in range(2):
        samples = _limited(samples * _gain(LOUDNESS - loudness(samples, rate)), rate)
    return samples.astype(np.float32)


def loudness(samples: np.ndarray, rate: int) -> float:
    """How loud the speech is in dBFS. Pauses do not count."""
    power = _power(samples, rate, 0.05)
    spoken = _spoken(power)
    return float(_db(power[spoken].mean()))


def _gain(db):
    return 10 ** (np.asarray(db) / 20)


def _db(power):
    return 10 * np.log10(np.maximum(power, 1e-12))


def _power(samples: np.ndarray, rate: int, window: float) -> np.ndarray:
    """The mean power around every 10 ms of the clip, over `window` seconds."""
    hop, reach = int(rate * HOP), int(rate * window / 2)
    total = np.concatenate([[0.0], np.cumsum(samples**2)])
    middle = np.arange(0, len(samples), hop) + hop // 2
    first, last = np.maximum(0, middle - reach), np.minimum(len(samples), middle + reach)
    return (total[last] - total[first]) / np.maximum(1, last - first)


def _spoken(power: np.ndarray) -> np.ndarray:
    """Which measurements are speech: those less than 25 dB below the average of the louder ones."""
    level = _db(power)
    louder = level > level.max() - 40
    return level > _db(power[louder].mean()) - 25


def _toned(samples: np.ndarray, rate: int) -> np.ndarray:
    """No rumble below 80 Hz, 1.5 dB more below 250 Hz and 2 dB more above 4 kHz."""
    padded = len(samples) + rate // 5  # so that the end does not run into the beginning
    pitch = np.fft.rfftfreq(padded, 1 / rate)
    squared = pitch**2
    rumble = squared / np.sqrt((squared + 60**2) * (squared + 80**2))
    shelves = 1.5 / (1 + squared / 250**2) + 2.0 * squared / (squared + 4000**2)
    return np.fft.irfft(np.fft.rfft(samples, padded) * rumble * _gain(shelves), padded)[: len(samples)]


def _steadied(samples: np.ndarray, rate: int) -> np.ndarray:
    """Quiet words come up and loud ones down, by 40% of the difference and never more than 4 dB."""
    spoken = _spoken(_power(samples, rate, 0.05))
    power = _power(samples, rate, 0.4)
    around = _power_share(spoken)  # a window half in a pause is not half as loud
    level = _db(power / np.maximum(around, 0.1))
    change = np.clip(0.4 * (_db(power[spoken].mean()) - level), -4, 4)
    # A pause keeps the setting of the word before it, so that its noise does not swell up.
    marks = np.flatnonzero(spoken)
    change = change[marks[np.maximum(0, np.searchsorted(marks, np.arange(len(spoken)), "right") - 1)]]
    return samples * _gain(_along(_smoothed(change, 20), len(samples), int(rate * HOP)))


def _power_share(spoken: np.ndarray) -> np.ndarray:
    """The part of each 0.4 s window that is speech."""
    reach = int(0.2 / HOP)
    total = np.concatenate([[0], np.cumsum(spoken)])
    middle = np.arange(len(spoken))
    first, last = np.maximum(0, middle - reach), np.minimum(len(spoken), middle + reach + 1)
    return (total[last] - total[first]) / (last - first)


def _limited(samples: np.ndarray, rate: int) -> np.ndarray:
    """Turn the sound down around the few peaks above the ceiling, too slowly to be heard at work."""
    size = rate // 1000  # one millisecond
    peaks = np.pad(np.abs(samples), (0, -len(samples) % size)).reshape(-1, size).max(axis=1)
    # Each peak is held a little longer than the gain is smoothed, so the gain is low enough at the peak.
    reach = SOFT + 2
    held = np.lib.stride_tricks.sliding_window_view(np.pad(peaks, reach), 2 * reach + 1).max(axis=1)
    gain = np.minimum(1.0, _gain(CEILING) / np.maximum(held, 1e-9))
    return samples * _along(_smoothed(gain, SOFT), len(samples), size)


def _smoothed(values: np.ndarray, reach: int) -> np.ndarray:
    """A moving average with soft edges over `reach` values on both sides."""
    weights = np.hanning(2 * reach + 3)[1:-1]
    return np.convolve(np.pad(values, reach, mode="edge"), weights / weights.sum(), mode="valid")


def _along(values: np.ndarray, count: int, step: int) -> np.ndarray:
    """One value for every sample, from one value every `step` samples."""
    return np.interp(np.arange(count), np.arange(len(values)) * step + step // 2, values)
