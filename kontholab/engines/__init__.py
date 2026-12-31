"""One module per model. Each defines Engine(device) with:

rate                      output sample rate
set_voice(wav, transcript)  prepare the reference clip
say(text, language, tick) -> np.ndarray   speak one chunk; tick(fraction) reports progress
speed                     only if the model itself can speak slower or faster: how fast, 1.0 is normal
"""

import importlib

_MODULES = {
    "omnivoice": "omnivoice",
    "chatterbox-bn": "chatterbox_bn",
    "chatterbox-en": "chatterbox_en",
    "pocket": "pocket",
    "zonos3": "zonos3",
    "voxcpm2": "voxcpm2",
    "fish-s2": "fish_s2",
    "qwen3-tts": "qwen3_tts",
    "qwen3-tts-bn": "qwen3_tts_bn",
    "openvoice": "openvoice",
}


def module(model_id: str):
    return importlib.import_module(f".{_MODULES[model_id]}", __name__)


def create(model_id: str, device: str):
    return module(model_id).Engine(device)
