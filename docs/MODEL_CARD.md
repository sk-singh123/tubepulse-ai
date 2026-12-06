# Model card and experiment status

Default deployment: unvalidated regex rules for sentiment and multilabel intent, heuristic language identification, extractive requested topics and lexical clustering. Confidence is absent rather than invented. Known weaknesses include negation, sarcasm, indirect requests, Hindi coverage, romanized spelling and context. Do not use for high-stakes individual decisions.

Baseline candidates: TF-IDF + logistic regression, linear SVM, multinomial naive Bayes. Selection is on validation macro F1 averaged across tasks. Synthetic smoke-test scores validate execution only.

Transformer candidates:

| Model | Licence | Approximate scale | Role |
|---|---|---|---|
| distilbert/distilbert-base-multilingual-cased | Apache-2.0 | 134M parameters; six encoder layers | Smaller deployment candidate |
| google-bert/bert-base-multilingual-cased | Apache-2.0 | 179M parameters; twelve encoder layers | Larger comparison candidate |

Both cover Hindi and other languages; Hinglish quality must be measured rather than inferred from language coverage. Actual memory includes activations, optimizer states, tokens and batch size. No measured full-model latency or training VRAM comparison is available yet.

The shared encoder uses attention-mask mean pooling, dropout, a four-class sentiment head and eight independent intent logits. Training uses class-aware losses, validation-tuned intent thresholds and early stopping. Single-task comparison trains sentiment only. Confidence is uncalibrated softmax and must be labelled accordingly. Temperature scaling, calibration curves, error slice reports, model drift detection and a final deployment-selection experiment remain outstanding.

The tiny random BERT unit test checks shapes and execution; it does not establish pretrained-model quality. Real fine-tuning requires reviewed labels. Never claim deep learning is better until unseen-channel and temporal results justify its additional cost.

Official references:
- https://huggingface.co/distilbert/distilbert-base-multilingual-cased
- https://huggingface.co/google-bert/bert-base-multilingual-cased
- https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
- https://docs.pytorch.org/get-started/previous-versions/
