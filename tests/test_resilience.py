import json
import threading
import httpx
import pytest
from src.collection import YouTubeCollector, CollectionError
from src.database import Store
from src.jobs import JobManager


def test_resume_saved_page(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "resume.db"))
    fail = True

    def handler(request):
        nonlocal fail
        if request.url.params.get("pageToken") == "page2" and fail:
            raise httpx.ConnectError("synthetic interruption")
        number = "2" if request.url.params.get("pageToken") else "1"
        data = {
            "items": [
                {
                    "snippet": {
                        "topLevelComment": {
                            "id": number,
                            "snippet": {"textOriginal": "Question " + number},
                        },
                        "totalReplyCount": 0,
                    }
                }
            ]
        }
        if number == "1":
            data["nextPageToken"] = "page2"
        return httpx.Response(200, json=data)

    c = YouTubeCollector(
        "test",
        "long-enough-test-salt",
        store,
        httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _: None,
    )
    with pytest.raises(CollectionError):
        c.comments("abcdefghijk", "channel", 10, lambda _: None)
    assert len(store.comments("abcdefghijk")) == 1
    fail = False
    assert len(c.comments("abcdefghijk", "channel", 10, lambda _: None)) == 2
    c.close()
    store.engine.dispose()


def test_duplicate_active_and_partial(tmp_path, monkeypatch):
    manager = JobManager(Store("sqlite:///" + str(tmp_path / "jobs.db")))
    entered, release = threading.Event(), threading.Event()
    original = manager.publish

    def pause(job, rows, metadata, progress):
        original(job, rows, metadata, progress)
        entered.set()
        release.wait(5)

    monkeypatch.setattr(manager, "publish", pause)
    first = manager.submit("video", "demo-video", True, 500, 10)
    assert entered.wait(5)
    second = manager.submit("video", "demo-video", True, 500, 10)
    assert second["id"] == first["id"]
    assert second["result"]["partial"]
    release.set()
    manager.close()
    assert manager.store.get("job:" + first["id"])["status"] == "complete"
    manager.store.engine.dispose()


@pytest.mark.parametrize("cpu", [True, False])
def test_saved_transformer_predictor(tmp_path, monkeypatch, cpu):
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    from src.transformer import MultiTaskModel, TransformerPredictor

    if not cpu and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    folder = tmp_path / "encoder"
    folder.mkdir()
    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "great", "please", "video", "rag"]
    (folder / "vocab.txt").write_text("\n".join(vocab))
    tokenizer = transformers.BertTokenizerFast(vocab_file=str(folder / "vocab.txt"))
    tokenizer.save_pretrained(folder)
    encoder = transformers.BertModel(
        transformers.BertConfig(
            vocab_size=len(vocab),
            hidden_size=32,
            num_hidden_layers=1,
            num_attention_heads=2,
            intermediate_size=64,
        )
    )
    model = MultiTaskModel(encoder)
    encoder.save_pretrained(folder)
    torch.save(model.state_dict(), tmp_path / "heads.pt")
    (tmp_path / "thresholds.json").write_text(json.dumps([0.5] * 8))
    if cpu:
        monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    predictor = TransformerPredictor(str(tmp_path))
    output = predictor.predict(["great", "please video rag"])
    assert len(output) == 2 and 0 <= output[0]["confidence"] <= 1
    assert predictor.device == ("cpu" if cpu else "cuda")
