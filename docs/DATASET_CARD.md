# Dataset card

Bundled data are invented synthetic fixtures: 24 interface examples and 288 baseline-training examples. They contain English, Hindi and Hinglish, and include emoji, requests, confusion, criticism and spam. They are not a representative sample and their labels are authored fixtures, not independent human research annotations.

The live source is YouTube Data API v3. No real comments or keys were supplied for this build. Planned initial domain: educational technology channels, including CampusX, Krish Naik, CodeWithHarry and freeCodeCamp. Channel handles should be verified before collection. Target 150–200 videos, roughly 50,000 comments and 5,000 reviewed labels; none of these targets is claimed achieved.

Dataset versions are identified by SHA-256 in baseline reports. Store immutable input snapshots and split JSON manifests outside Git. Train/validation/test split is by video; recent videos and an optional entire channel are separate tests. Near-text deduplication is implemented, but semantic duplicate audits remain required. Temporal ordering uses comment timestamps as a proxy in the training script; replace with video publication dates for a formal video-temporal experiment.

Store only necessary fields, salted author IDs and anonymized examples. Comment text can itself contain personal data. Delete exports when no longer needed, honor removal requests, and refresh API-derived records according to applicable YouTube policies.
