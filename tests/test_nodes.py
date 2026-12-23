"""Offline tests for the image node's models (no ComfyUI, no torch, no network). Run: python -m pytest tests"""

import importlib.util
import os
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture()
def nodes(monkeypatch):
    package = types.ModuleType("flow_pack")
    package.__path__ = [ROOT]
    monkeypatch.setitem(sys.modules, "flow_pack", package)
    spec = importlib.util.spec_from_file_location("flow_pack.nodes", os.path.join(ROOT, "nodes.py"))
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "flow_pack.nodes", module)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "_check_interrupt", lambda: None)
    monkeypatch.setattr(module, "_tensor_to_png", lambda frame: b"png")
    monkeypatch.setattr(module, "_images_to_tensor", lambda blobs: blobs)
    return module


class FakeClient:
    def __init__(self):
        self.bodies = []

    def upload(self, data, mime, email):
        return "ref", email

    def request(self, method, path, body=None, timeout=None):
        self.bodies.append(body)
        return {"media": [{"image": {"generatedImage": {"mediaGenerationId": "m1", "encodedImage": "aGk="}}}]}


class Batch(list):
    @property
    def shape(self):
        return (len(self),)


def run(nodes, monkeypatch, model, references=0):
    client = FakeClient()
    monkeypatch.setattr(nodes, "_client", lambda: client)
    images = Batch(range(references)) if references else None
    nodes.GoogleFlowImage()._generate("a cat", model, "16:9", 1, 0, images, "")
    return client.bodies[0]


def test_retired_model_is_not_offered_but_still_runs(nodes, monkeypatch):
    offered = nodes.GoogleFlowImage.INPUT_TYPES()["required"]["model"][0]
    assert "nano-banana-3" in offered and "nano-banana-pro" not in offered
    assert nodes.GoogleFlowImage.VALIDATE_INPUTS("nano-banana-pro") is True
    assert run(nodes, monkeypatch, "nano-banana-pro")["model"] == "nano-banana-3"


def test_every_offered_model_is_valid_and_sent_as_is(nodes, monkeypatch):
    for model in nodes.IMAGE_MODELS:
        assert nodes.GoogleFlowImage.VALIDATE_INPUTS(model) is True
        assert run(nodes, monkeypatch, model)["model"] == model
    assert "Unknown model" in nodes.GoogleFlowImage.VALIDATE_INPUTS("nope")


@pytest.mark.parametrize("model,most", [("nano-banana-3", 14), ("nano-banana-pro", 14), ("nano-banana-2", 10), ("nano-banana-2-lite", 10)])
def test_reference_limit(nodes, monkeypatch, model, most):
    assert f"reference_{most}" in run(nodes, monkeypatch, model, most)
    with pytest.raises(nodes.UseapiError, match=f"at most {most}"):
        run(nodes, monkeypatch, model, most + 1)
