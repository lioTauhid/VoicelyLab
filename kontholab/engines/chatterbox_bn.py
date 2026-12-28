"""Chatterbox Bangla: the official Chatterbox model with BanglaBox's Bangla adapter merged in.

BanglaBox (arXiv 2610.09211) publishes a LoRA adapter, a larger text vocabulary and the
settings used in its paper. Everything else is the unmodified Resemble AI package.
"""

import json

import torch
from chatterbox.models.tokenizers import EnTokenizer
from chatterbox.tts import ChatterboxTTS
from safetensors.torch import load_file

from .. import paths
from .chatterbox_en import Engine as EnglishEngine
from .chatterbox_en import weights_in_place

_PREFIX = "base_model.model."


def merge_adapter(t3: torch.nn.Module, adapter: dict[str, torch.Tensor], scale: float) -> int:
    """Add the LoRA update to each layer and swap in the larger text layers. Returns layers changed."""
    changed = 0
    for key, down in adapter.items():
        if not key.endswith(".lora_A.weight"):
            continue
        layer = t3.get_submodule(key.removeprefix(_PREFIX).removesuffix(".lora_A.weight"))
        up = adapter[key.replace(".lora_A.", ".lora_B.")]
        # A new tensor: the old one is the model file itself, which must stay as it is.
        layer.weight.data = layer.weight.data + (up.float() @ down.float()).to(layer.weight) * scale
        changed += 1

    for name in ("text_emb", "text_head"):
        weight = adapter[f"{_PREFIX}{name}.weight"].float().clone()
        old = getattr(t3, name)
        old.weight = torch.nn.Parameter(weight, requires_grad=False)
        if isinstance(old, torch.nn.Embedding):
            old.num_embeddings = weight.shape[0]
        else:
            old.out_features = weight.shape[0]
        changed += 1
    t3.hp.text_tokens_dict_size = t3.text_emb.weight.shape[0]
    return changed


class Engine(EnglishEngine):
    settings = dict(temperature=0.5, repetition_penalty=1.5, min_p=0.05, cfg_weight=0.5, exaggeration=0.5)
    letters_per_second = 13

    def _load(self, device: str) -> ChatterboxTTS:
        extra = paths.models_dir() / "chatterbox-bangla"
        with weights_in_place():
            tts = ChatterboxTTS.from_local(paths.models_dir() / "chatterbox", "cpu")
        config = json.loads((extra / "checkpoint/adapter/adapter_config.json").read_text(encoding="utf-8"))
        adapter = load_file(extra / "checkpoint/adapter/adapter_model.safetensors")
        merge_adapter(tts.t3, adapter, config["lora_alpha"] / config["r"])
        # Nearly every weight is new now. Copy the few others as well, so the 2 GB file can leave memory.
        for weight in (*tts.t3.parameters(), *tts.t3.buffers()):
            weight.data = weight.data.clone()
        tts.tokenizer = EnTokenizer(str(extra / "pretrained_models/tokenizer.json"))
        for part in (tts.t3, tts.s3gen, tts.ve):
            part.to(device).eval()
        tts.device = device
        return tts

    def _text(self, text: str) -> str:
        return "[bn]" + text
