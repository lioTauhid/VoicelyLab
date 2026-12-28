"""VoxCPM2 (OpenBMB), in llama.cpp. It needs only the sound of the voice, not the words of the clip."""

from . import llama


class Engine(llama.Engine):
    folder = "voxcpm2"
    model, helper = "VoxCPM2-Q8_0.gguf", "mmproj-VoxCPM2-BF16.gguf"
    not_bf16 = ("vae=f32",)
    rate, frames_per_second = 48_000, 6.25
    skips_brackets = True
