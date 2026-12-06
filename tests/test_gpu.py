import pytest


def test_cpu_fallback(monkeypatch):
    torch = pytest.importorskip("torch")
    from src.gpu import gpu_info

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert gpu_info()["device"] == "CPU"


def test_cuda_tensor():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("CUDA is unavailable")
    x = torch.randn(32, 32, device="cuda")
    assert torch.isfinite(x @ x).all()


def test_transformer_forward():
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    from src.transformer import MultiTaskModel

    encoder = transformers.BertModel(
        transformers.BertConfig(
            vocab_size=50,
            hidden_size=32,
            num_hidden_layers=1,
            num_attention_heads=2,
            intermediate_size=64,
        )
    )
    model = MultiTaskModel(encoder).eval()
    with torch.no_grad():
        s, i = model(
            input_ids=torch.ones((2, 8), dtype=torch.long),
            attention_mask=torch.ones((2, 8), dtype=torch.long),
        )
    assert s.shape == (2, 4) and i.shape == (2, 8)
