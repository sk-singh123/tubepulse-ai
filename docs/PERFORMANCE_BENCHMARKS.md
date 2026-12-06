# Historical local performance

The original 29 September run measured 24 synthetic comments through deduplication, unvalidated rules, lexical grouping and ranking. Ten warmed runs had a median of approximately 0.003147 seconds and maximum of 0.003601 seconds. These values are recovered from the earlier execution output, not remeasured during recovery.

Hardware: Windows 11, Python 3.12.14, Intel processor, RTX 4060 Laptop GPU with 8188 MiB VRAM, torch 2.7.1+cu126. Rules run on CPU; GPU presence does not imply this benchmark used it. Analysis batch size: 64. Precision: not applicable to the rule model.

Recreate the full report with `python scripts/benchmark_inference.py`. Real API latency, full pretrained-transformer throughput and 50,000-comment responsiveness were not verified.
