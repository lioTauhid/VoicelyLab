"""Fish Audio S2 Pro, in llama.cpp. A remark in square brackets, like [laughing], is acted out."""

from . import llama


class Engine(llama.Engine):
    folder = "fish-s2-pro"
    model, helper = "s2-pro-Q8_0.gguf", "mmproj-s2-pro-BF16.gguf"
    not_bf16 = ("a.codec=f32", "conv=f32", "a.blk=f16")  # any change in what hears the voice shows
    rate, frames_per_second = 44_100, 44_100 / 2048
