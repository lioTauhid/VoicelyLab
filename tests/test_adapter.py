"""Our additions to Chatterbox: the Bangla adapter, lighter loading, and a watch on when it stops."""

from types import SimpleNamespace

import torch
from safetensors.torch import load_file, save_file
from torch import nn

from kontholab.engines.chatterbox_bn import merge_adapter
from kontholab.engines.chatterbox_en import Engine, weights_in_place


class TinyT3(nn.Module):
    def __init__(self):
        super().__init__()
        self.hp = SimpleNamespace(text_tokens_dict_size=10)
        self.text_emb = nn.Embedding(10, 8)
        self.text_head = nn.Linear(8, 10, bias=False)
        layer = nn.Module()
        layer.self_attn = nn.Module()
        layer.self_attn.q_proj = nn.Linear(8, 8, bias=False)
        self.tfmr = nn.Module()
        self.tfmr.layers = nn.ModuleList([layer])


def tiny_adapter(down, up):
    name = "base_model.model.tfmr.layers.0.self_attn.q_proj"
    return {
        f"{name}.lora_A.weight": down,
        f"{name}.lora_B.weight": up,
        "base_model.model.text_emb.weight": torch.randn(25, 8),
        "base_model.model.text_head.weight": torch.randn(25, 8),
    }


def test_merge_equals_adapter_beside_the_model():
    torch.manual_seed(0)
    t3 = TinyT3()
    layer = t3.tfmr.layers[0].self_attn.q_proj
    before = layer.weight.clone()
    down, up = torch.randn(3, 8), torch.randn(8, 3)
    assert merge_adapter(t3, tiny_adapter(down, up), scale=2.0) == 3

    x = torch.randn(4, 8)
    beside = x @ before.T + 2.0 * (x @ down.T @ up.T)
    assert torch.allclose(layer(x), beside, atol=1e-5)
    assert t3.hp.text_tokens_dict_size == 25
    assert t3.text_emb(torch.tensor([24])).shape == (1, 8)  # the added letters can be looked up
    assert t3.text_head(x).shape == (4, 25)


def test_weights_are_not_copied_and_the_model_file_never_changes(tmp_path):
    file = tmp_path / "t3.safetensors"
    save_file(TinyT3().state_dict(), file)
    content = file.read_bytes()
    t3, stored = TinyT3(), load_file(file)
    with weights_in_place():
        t3.load_state_dict(stored)
    layer = t3.tfmr.layers[0].self_attn.q_proj
    assert layer.weight.data_ptr() == stored["tfmr.layers.0.self_attn.q_proj.weight"].data_ptr()

    merge_adapter(t3, tiny_adapter(torch.randn(3, 8), torch.randn(8, 3)), scale=2.0)
    assert not torch.equal(layer.weight, stored["tfmr.layers.0.self_attn.q_proj.weight"])
    assert file.read_bytes() == content


def test_speech_can_neither_stop_at_once_nor_go_on_forever():
    class Fake(Engine):
        def _load(self, device):
            t3 = nn.Module()
            t3.hp = SimpleNamespace(stop_speech_token=3)
            t3.tfmr, t3.speech_head = nn.Identity(), nn.Linear(4, 5, bias=False)
            return SimpleNamespace(t3=t3, sr=24_000)

    engine = Fake("cpu")
    engine._expected = 100.0
    t3, best = engine._tts.t3, []
    for stops_by_itself in (True, False):
        with torch.no_grad():
            t3.speech_head.weight.zero_()
            t3.speech_head.weight[3 if stops_by_itself else 1] = 1.0
        engine._tokens = 0
        for count in range(1, 1000):
            if t3.speech_head(t3.tfmr(torch.ones(1, 4))).argmax() == 3:
                best.append(count)
                break
    assert best == [40, 301]
