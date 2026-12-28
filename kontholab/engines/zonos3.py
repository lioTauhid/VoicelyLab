"""ZONOS3 Mini (Zyphra), in llama.cpp. It needs only the sound of the voice, not the words of the clip."""

from . import llama


class Engine(llama.Engine):
    folder = "zonos3-mini"
    model, helper = "ZONOS3-Mini-Q8_0.gguf", "mmproj-ZONOS3-Mini-F32.gguf"
    rate, frames_per_second = 44_100, 15
    skips_brackets = True
