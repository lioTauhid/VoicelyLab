"""Makes speech slower or faster without changing its pitch.

The sound is taken apart into pieces of 30 ms that overlap by half, and put together again closer to each
other or further apart. Each piece may move by up to 12.5 ms, to where it continues the one before it best
(WSOLA, Verhelst and Hermans 1993), so that the waves of a vowel stay whole.
"""

import numpy as np

PIECE = 0.03  # seconds
REACH = 0.0125


def paced(samples: np.ndarray, rate: int, speed: float) -> np.ndarray:
    if speed == 1 or len(samples) == 0:
        return samples  # untouched
    size, reach = int(rate * PIECE) // 2 * 2, int(rate * REACH)
    hop = size // 2
    window = np.hanning(size + 1)[:-1]  # two of these, half a piece apart, add up to one
    # The first piece starts half before the clip. With this much silence around it no piece leaves the array.
    sound = np.pad(np.asarray(samples, np.float64), (size + reach, 2 * size + reach))
    start = here = hop + reach
    pieces = int(np.ceil(len(samples) / speed / hop)) + 2
    result = np.zeros((pieces + 1) * hop)
    result[:size] = window * sound[here : here + size]
    width = 1 << int(np.ceil(np.log2(2 * (reach + size))))
    for number in range(1, pieces):
        middle = min(start + round(number * hop * speed), len(sound) - size - reach)
        wanted = sound[here + hop : here + hop + size]  # how the last piece would go on
        around = sound[middle - reach : middle + reach + size]
        alike = np.fft.irfft(np.fft.rfft(around, width) * np.fft.rfft(wanted, width).conj(), width)[: 2 * reach + 1]
        power = np.concatenate([[0.0], np.cumsum(around**2)])
        alike /= np.sqrt(power[size:] - power[:-size] + 1e-9)
        here = middle - reach + int(alike.argmax())
        result[number * hop : number * hop + size] += window * sound[here : here + size]
    return result[hop : hop + round(len(samples) / speed)].astype(np.float32)
