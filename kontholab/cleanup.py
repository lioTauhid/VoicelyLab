"""Cleans a voice sample: turns the noise behind the voice down, and shortens long pauses.

A model copies what it hears, so noise behind the voice comes back in every result. Noise hides the
pauses too: OmniVoice leaves silent ones out, but takes a noisy one for slow speech. A recording of
12 seconds, almost 4 of them noisy pauses, made it drag a sentence of 6 seconds out to 10.

The noise goes down by 15 dB, not away. On two real recordings the clones became clearer that way and
stayed as much like the voice; with 25 dB they lost some of it. A recording without noise gains nothing.
"""

import os
from pathlib import Path

import numpy as np

from . import audio, catalog, paths

LESS_NOISE = 15.0  # dB
NOISY = 35.0  # dB between the loud and the quiet moments; with more than this the noise is hardly heard
SPEECH = 30.0  # dB; whatever is this much quieter than the loud moments is a pause
LONGEST_PAUSE = 0.3  # seconds
EDGE = 0.1  # seconds kept before the first and after the last word
CLICK = 0.16  # seconds; a sound this short with a long pause on both sides is no word
HOP = 0.01  # seconds between two measurements of the loudness


def is_noisy(samples: np.ndarray, rate: int) -> bool:
    levels = audio.frame_levels(samples, rate)
    return bool(np.percentile(levels, 95) - np.percentile(levels, 5) < NOISY)


def cleaned(samples: np.ndarray, rate: int) -> np.ndarray:
    return shortened(quieted(samples, rate), rate)


def quieted(samples: np.ndarray, rate: int) -> np.ndarray:
    """The same recording with less noise, by DPDFNet (Ceva, Apache 2.0)."""
    import sherpa_onnx

    model = catalog.files_of(catalog.CLEANER)[0].local(paths.models_dir())
    network = sherpa_onnx.OfflineSpeechDenoiserDpdfNetModelConfig(str(model), attenuation_limit_db=LESS_NOISE)
    threads = min(4, os.cpu_count() or 2)
    settings = sherpa_onnx.OfflineSpeechDenoiserModelConfig(dpdfnet=network, num_threads=threads)
    denoiser = sherpa_onnx.OfflineSpeechDenoiser(sherpa_onnx.OfflineSpeechDenoiserConfig(model=settings))
    # The network's answer comes a little late, so it gets some silence to finish in.
    padded = np.concatenate([samples, np.zeros(rate // 5, np.float32)])
    answer = denoiser.run(audio.resample(padded, rate, denoiser.sample_rate), denoiser.sample_rate)
    return audio.resample(np.asarray(answer.samples, np.float32), answer.sample_rate, rate)


def shortened(samples: np.ndarray, rate: int) -> np.ndarray:
    """The same speech without its empty start and end, lone clicks, and more of a pause than LONGEST_PAUSE."""
    step = int(rate * HOP)
    count = len(samples) // step
    power = (samples[: count * step].reshape(count, step) ** 2).mean(axis=1)
    level = 10 * np.log10(np.convolve(power, np.ones(3) / 3, mode="same") + 1e-12)
    heard = np.concatenate([[False], level > np.percentile(level, 95) - SPEECH, [False]])
    stretches: list[list[int]] = []  # of speech, each with short pauses inside
    for first, last in np.flatnonzero(np.diff(heard.astype(int))).reshape(-1, 2):
        if stretches and first - stretches[-1][1] <= LONGEST_PAUSE / HOP:
            stretches[-1][1] = last
        else:
            stretches.append([first, last])
    stretches = [part for part in stretches if part[1] - part[0] > CLICK / HOP]
    if not stretches:
        return samples

    half, edge, fade = round(LONGEST_PAUSE / 2 / HOP), round(EDGE / HOP), np.linspace(0, 1, step, dtype=np.float32)
    pieces = []
    for first, last in stretches:
        before = edge if first == stretches[0][0] else half
        after = edge if last == stretches[-1][1] else half
        piece = samples[max(0, first - before) * step : min(count, last + after) * step].copy()
        piece[:step] *= fade
        piece[-step:] *= fade[::-1]
        pieces.append(piece)
    return np.concatenate(pieces)


def clean(source: str, target: str) -> float:
    """Clean one file into another, and tell how many seconds are left."""
    samples, rate = audio.read_audio(source)
    samples = cleaned(samples, rate)
    unfinished = Path(target).with_suffix(".part.wav")
    audio.write_wav(unfinished, samples, rate)
    unfinished.replace(target)
    return len(samples) / rate
