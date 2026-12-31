"""Makes the clips in which a voice has a feeling.

The app brings some clips in which an invented woman and an invented man are happy, sad, angry or whisper. The voice
changer that comes with Chatterbox says one of them in the voice of another clip, and leaves how it is said as it is:
the pace, the melody. Only a whisper gets some of its tone back, which is taken out again. All that takes some seconds,
once for every voice and feeling.
"""

import gc
from pathlib import Path

import numpy as np

from . import audio, catalog, paths

ACTED = Path(__file__).parent / "acted"  # made with VoxCPM2, see README.md
HIGH = 150  # Hz: most women speak higher than this, most men lower


def files() -> list:
    """What must be on this computer: the part of Chatterbox that gives speech another voice."""
    return [file for file in catalog.files_of("chatterbox") if file.path == "s3gen.safetensors"]


def make(feelings: dict[str, str], reference: str, device: str, report) -> None:
    """Make the clips that are not there yet. `feelings` says where each one belongs."""
    missing = {feeling: Path(target) for feeling, target in feelings.items() if not Path(target).is_file()}
    if not missing:
        return
    report(0.0, next(iter(missing)))
    changer = _changer(device)
    changer.set_target_voice(reference)
    actor = "high" if pitch(*audio.read_audio(reference)) > HIGH else "low"
    for feeling, target in missing.items():
        report(0.0, feeling)
        spoken = changer.generate(str(ACTED / f"{feeling}-{actor}.flac")).squeeze(0).numpy()
        if feeling == "whisper":
            spoken = breath(spoken, changer.sr)
        clip = audio.prepare_reference(spoken, changer.sr, finished=True).samples
        target.parent.mkdir(exist_ok=True)
        unfinished = target.with_suffix(".part.wav")
        audio.write_wav(unfinished, clip, audio.RATE)
        unfinished.replace(target)
    del changer  # the model that speaks next needs the memory
    gc.collect()
    if device == "mps":
        import torch

        torch.mps.empty_cache()


def _changer(device: str):
    from chatterbox.vc import ChatterboxVC

    from .engines.chatterbox_en import weights_in_place

    with weights_in_place():
        return ChatterboxVC.from_local(paths.models_dir() / "chatterbox", device)


def breath(samples: np.ndarray, rate: int) -> np.ndarray:
    """The same words without any tone, as in a whisper: noise that has the shape of the mouth at every moment."""
    size, step, width = rate // 40, rate // 200, 2048  # 25 ms of sound, every 5 ms
    window = np.sqrt(np.hanning(size))

    def frequencies(sound: np.ndarray) -> np.ndarray:
        return np.fft.rfft(np.lib.stride_tricks.sliding_window_view(sound, size)[::step] * window, width)

    # The mouth makes wide hills in the strength of the frequencies, the tone makes narrow ones. Only the wide stay.
    strength = np.abs(frequencies(np.pad(samples, size)))
    hills = np.fft.irfft(np.log(strength + 1e-4 * strength.max()))
    narrow = rate // 670
    hills[:, narrow : width - narrow + 1] = 0
    low = (np.fft.rfftfreq(width, 1 / rate) / 400) ** 2  # below 400 Hz a whisper has next to nothing
    mouth = np.exp(np.fft.rfft(hills).real) * low / (1 + low)

    noise = np.random.default_rng(0).standard_normal(len(samples) + 2 * size)
    whole = np.zeros(len(noise))
    for place, part in enumerate(np.fft.irfft(mouth * frequencies(noise))[:, :size] * window):
        whole[place * step : place * step + size] += part
    return (whole[size:-size] / np.sqrt(size)).astype(np.float32)


def pitch(samples: np.ndarray, rate: int) -> float:
    """How high a voice is, in Hz: how soon its sound repeats itself, in the middle of the moments with a clear tone."""
    size, step, lowest, highest = 640, 320, 60, 500
    samples = audio.resample(samples, rate, 16_000)
    frames = np.lib.stride_tricks.sliding_window_view(samples, size)[::step] * np.hanning(size)
    loudness = (frames**2).mean(axis=1)
    frames = frames[loudness > 0.01 * np.percentile(loudness, 95)]
    # The strength of every frequency, not its power as usual: else the ring of the mouth hides the tone.
    strength = np.abs(np.fft.rfft(frames, 2048))
    strength[:, :7] = strength[:, 512:] = 0  # only 50 to 4000 Hz: the rest is little but noise
    alike = np.fft.irfft(strength)
    alike = alike[:, 16_000 // highest : 16_000 // lowest] / alike[:, :1]
    clear = alike.max(axis=1) > np.percentile(alike.max(axis=1), 40)
    return float(np.median(16_000 / (alike[clear].argmax(axis=1) + 16_000 // highest)))
