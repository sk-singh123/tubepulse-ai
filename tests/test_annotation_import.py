from scripts.import_annotations import convert


def test_two_independent_reviews():
    results = [
        {"from_name": "sentiment", "value": {"choices": ["positive"]}},
        {"from_name": "intent_labels", "value": {"choices": ["praise"]}},
        {"from_name": "annotation_status", "value": {"choices": ["human_reviewed"]}},
    ]
    task = {
        "data": {"comment_id": "test"},
        "annotations": [
            {"completed_by": 1, "result": results},
            {"completed_by": 2, "result": results},
        ],
    }
    accepted, pending = convert([task])
    assert len(accepted) == 1 and not pending
    task["annotations"][1]["completed_by"] = 1
    assert not convert([task])[0]
