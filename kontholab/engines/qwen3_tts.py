"""Qwen3-TTS (Alibaba's Qwen team), in llama.cpp. It goes on speaking where the clip ends, so it needs its words."""

from . import llama


class Engine(llama.Engine):
    folder = "qwen3-tts"
    model, helper = "qwen3-tts-1-7b-Q8_0.gguf", "mmproj-qwen3-tts-1-7b-F16.gguf"
    rate, frames_per_second = 24_000, 12.5
    # Now and then it takes the clip for the whole speech, and is done before it said a word. Without the words
    # it goes by the sound of the voice alone: that is less close, but it always speaks.
    last_try = {"speaker_ref_text": ""}
