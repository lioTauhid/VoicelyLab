"""The two networks of OpenVoice V2: one gives speech another voice, the other hides a mark in it.

Both are shortened from their makers' code, for use only (no training), and give the same sound to
the last bit that can be heard. Each layer keeps its original name, which the weight files refer to.

OpenVoice: Copyright 2024 MyShell.ai. WavMark: by Guangyu Chen. Both under the MIT License:

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense,
and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial
portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN
NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

import json
import math

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .. import audio


class _Steered(nn.Module):
    """Convolutions steered by a voice ("WN" in the original)."""

    def __init__(self, width: int, kernel: int, layers: int, voice: int):
        super().__init__()
        self.width = width
        self.cond_layer = nn.Conv1d(voice, 2 * width * layers, 1)
        self.in_layers = nn.ModuleList(nn.Conv1d(width, 2 * width, kernel, padding=kernel // 2) for _ in range(layers))
        self.res_skip_layers = nn.ModuleList(
            nn.Conv1d(width, width if i == layers - 1 else 2 * width, 1) for i in range(layers)
        )

    def forward(self, x, voice):
        total = 0
        steers = self.cond_layer(voice).chunk(len(self.in_layers), dim=1)
        for listen, split, steer in zip(self.in_layers, self.res_skip_layers, steers):
            value, gate = (listen(x) + steer).chunk(2, dim=1)
            out = split(torch.tanh(value) * torch.sigmoid(gate))
            if out.shape[1] > self.width:
                x = x + out[:, : self.width]
                out = out[:, self.width :]
            total = total + out
        return total


class _Encoder(nn.Module):
    """From a spectrogram to the converter's own description of the speech."""

    def __init__(self, bins: int, width: int, inner: int, voice: int):
        super().__init__()
        self.pre = nn.Conv1d(bins, inner, 1)
        self.enc = _Steered(inner, 5, 16, voice)
        self.proj = nn.Conv1d(inner, 2 * width, 1)

    def forward(self, x, voice, tau: float):
        mean, log_spread = self.proj(self.enc(self.pre(x), voice)).chunk(2, dim=1)
        return mean + torch.randn_like(mean) * tau * log_spread.exp()


class _Shift(nn.Module):
    """One step of taking a voice out of the description, or of putting one in."""

    def __init__(self, width: int, inner: int, voice: int):
        super().__init__()
        self.pre = nn.Conv1d(width // 2, inner, 1)
        self.enc = _Steered(inner, 5, 4, voice)
        self.post = nn.Conv1d(inner, width // 2, 1)

    def forward(self, half, voice):
        return self.post(self.enc(self.pre(half), voice))


class _Swap(nn.Module):
    def __init__(self, width: int, inner: int, voice: int, steps: int = 4):
        super().__init__()
        # Every second place is empty: the original has a layer without weights there.
        self.flows = nn.ModuleList(
            _Shift(width, inner, voice) if i % 2 == 0 else nn.Identity() for i in range(2 * steps)
        )

    def forward(self, x, old, new):
        for step in self.flows[::2]:
            a, b = x.chunk(2, dim=1)
            x = torch.cat([a, b + step(a, old)], 1).flip(1)
        for step in reversed(self.flows[::2]):
            a, b = x.flip(1).chunk(2, dim=1)
            x = torch.cat([a, b - step(a, new)], 1)
        return x


class _Block(nn.Module):
    def __init__(self, width: int, kernel: int, dilations: list[int]):
        super().__init__()
        self.convs1 = nn.ModuleList(
            nn.Conv1d(width, width, kernel, dilation=d, padding=d * (kernel - 1) // 2) for d in dilations
        )
        self.convs2 = nn.ModuleList(nn.Conv1d(width, width, kernel, padding=kernel // 2) for _ in dilations)

    def forward(self, x):
        for wide, narrow in zip(self.convs1, self.convs2):
            x = x + narrow(F.leaky_relu(wide(F.leaky_relu(x, 0.1)), 0.1))
        return x


class _Decoder(nn.Module):
    """From the description back to sound (HiFi-GAN)."""

    def __init__(self, shape: dict, voice: int):
        super().__init__()
        width = shape["upsample_initial_channel"]
        kernels = shape["resblock_kernel_sizes"]
        self.conv_pre = nn.Conv1d(shape["inter_channels"], width, 7, padding=3)
        self.cond = nn.Conv1d(voice, width, 1)
        self.ups, self.resblocks = nn.ModuleList(), nn.ModuleList()
        for rate, kernel in zip(shape["upsample_rates"], shape["upsample_kernel_sizes"]):
            self.ups.append(nn.ConvTranspose1d(width, width // 2, kernel, rate, padding=(kernel - rate) // 2))
            width //= 2
            self.resblocks.extend(_Block(width, k, d) for k, d in zip(kernels, shape["resblock_dilation_sizes"]))
        self.conv_post = nn.Conv1d(width, 1, 7, padding=3, bias=False)
        self.kinds = len(kernels)

    def forward(self, x, voice):
        x = self.conv_pre(x) + self.cond(voice)
        for i, up in enumerate(self.ups):
            x = up(F.leaky_relu(x, 0.1))
            x = sum(block(x) for block in self.resblocks[i * self.kinds : (i + 1) * self.kinds]) / self.kinds
        return torch.tanh(self.conv_post(F.leaky_relu(x)))


class _Listener(nn.Module):
    """From a spectrogram to a voice."""

    def __init__(self, bins: int, voice: int):
        super().__init__()
        widths = [1, 32, 32, 64, 64, 128, 128]
        self.layernorm = nn.LayerNorm(bins)
        self.convs = nn.ModuleList(nn.Conv2d(a, b, 3, 2, 1) for a, b in zip(widths[:-1], widths[1:]))
        self.gru = nn.GRU(widths[-1] * math.ceil(bins / 64), 128, batch_first=True)
        self.proj = nn.Linear(128, voice)

    def forward(self, x):
        x = self.layernorm(x.transpose(1, 2))[:, None]
        for conv in self.convs:
            x = F.relu(conv(x))
        _, last = self.gru(x.transpose(1, 2).flatten(2))
        return self.proj(last[0])[..., None]


class Converter(nn.Module):
    """Gives speech in any language the sound of another voice."""

    def __init__(self, folder):
        super().__init__()
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        shape, self.sound = config["model"], config["data"]
        self.rate, voice = self.sound["sampling_rate"], shape["gin_channels"]
        bins, width, inner = self.sound["filter_length"] // 2 + 1, shape["inter_channels"], shape["hidden_channels"]
        self.ref_enc = _Listener(bins, voice)
        self.enc_q = _Encoder(bins, width, inner, voice)
        self.flow = _Swap(width, inner, voice)
        self.dec = _Decoder(shape, voice)
        weights = torch.load(folder / "checkpoint.pth", map_location="cpu", weights_only=True)["model"]
        self.load_state_dict(_joined(weights))
        self.eval()

    def _spectrogram(self, samples: np.ndarray) -> torch.Tensor:
        size, step = self.sound["filter_length"], self.sound["hop_length"]
        x = torch.from_numpy(np.ascontiguousarray(samples, np.float32))[None]
        x = F.pad(x, [(size - step) // 2] * 2, mode="reflect")
        window = torch.hann_window(self.sound["win_length"])
        x = torch.stft(x, size, step, self.sound["win_length"], window, center=False, return_complex=True)
        return (x.abs() ** 2 + 1e-6).sqrt()

    @torch.inference_mode()
    def voice_of(self, samples: np.ndarray, rate: int) -> torch.Tensor:
        return self.ref_enc(self._spectrogram(audio.resample(samples, rate, self.rate)))

    @torch.inference_mode()
    def convert(self, samples: np.ndarray, rate: int, old: torch.Tensor, new: torch.Tensor, tau: float = 0.3):
        nobody = torch.zeros_like(old)
        x = self.enc_q(self._spectrogram(audio.resample(samples, rate, self.rate)), nobody, tau)
        return self.dec(self.flow(x, old, new), nobody)[0, 0].numpy()


def _joined(weights: dict[str, torch.Tensor]) -> dict[str, torch.Tensor]:
    """The file keeps most weights as a direction and a size apart; the layers here take them as one."""
    joined = {}
    for name, value in weights.items():
        if name.endswith(".weight_v"):
            size = weights[name[:-1] + "g"]
            joined[name.removesuffix("_v")] = value * size / value.flatten(1).norm(dim=1).view_as(size)
        elif not name.endswith(".weight_g"):
            joined[name] = value
    return joined


class Marker(nn.Module):
    """WavMark: hides a short text in one second of sound, too faint to hear.

    MyShell puts one into everything OpenVoice makes, so that it can be told from a real recording.
    """

    LENGTH = 16_000  # samples that carry four letters
    TEXT = "@MyShell"  # as in MyShell's own example

    def __init__(self, file):
        super().__init__()
        self.hinet = nn.ModuleDict({"inv_blocks": nn.ModuleList(_Hide() for _ in range(8))})
        self.watermark_fc = nn.Linear(32, self.LENGTH)
        weights = torch.load(file, map_location="cpu", weights_only=True)
        self.load_state_dict({name: w for name, w in weights.items() if "fc_back" not in name})  # only reading needs it
        self.eval()

    def _bins(self, x):
        x = torch.stft(x, 1000, 400, window=torch.hann_window(1000), return_complex=True)
        return torch.view_as_real(x).permute(0, 3, 2, 1)

    def _sound(self, x):
        x = torch.view_as_complex(x.permute(0, 3, 2, 1).contiguous())
        return torch.istft(x, 1000, 400, window=torch.hann_window(1000))

    @torch.inference_mode()
    def mark(self, samples: np.ndarray) -> np.ndarray:
        samples = samples.copy()
        bits = torch.tensor([[float(b) for b in f"{ord(letter):08b}"] for letter in self.TEXT]).reshape(-1, 32)
        for i, part in enumerate(bits):  # every other second, as the original does
            place = slice(2 * i * self.LENGTH, (2 * i + 1) * self.LENGTH)
            if len(samples[place]) == self.LENGTH:
                sound = self._bins(torch.from_numpy(samples[place])[None])
                secret = self._bins(self.watermark_fc(part[None]))
                for block in self.hinet["inv_blocks"]:
                    sound, secret = block(sound, secret)
                samples[place] = self._sound(sound)[0].numpy()
        return samples


class _Hide(nn.Module):
    """One reversible step of mixing the text into the sound."""

    def __init__(self):
        super().__init__()
        self.r, self.y, self.f = _Dense(), _Dense(), _Dense()

    def _size(self, x):
        return torch.exp(4 * (torch.sigmoid(self.r(x)) - 0.5))

    def forward(self, sound, secret):
        sound = sound + self.f(secret)
        return sound, self._size(sound) * secret + self.y(sound)


class _Dense(nn.Module):
    def __init__(self):
        super().__init__()
        for i in range(1, 6):
            setattr(self, f"conv{i}", nn.Conv2d(2 + 32 * (i - 1), 32 if i < 5 else 2, 3, padding=1))

    def forward(self, x):
        for i in range(1, 5):
            x = torch.cat([x, F.leaky_relu(getattr(self, f"conv{i}")(x))], 1)
        return self.conv5(x)
