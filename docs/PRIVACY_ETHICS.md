# Privacy and ethics

Public visibility does not remove privacy responsibilities. We analyse groups of comments for content planning, not individual profiles. Author identifiers are salted SHA-256 hashes. Names, profile URLs and image URLs are removed before storage; the salt stays in backend environment configuration. Hashes are pseudonyms, not a guarantee of anonymity. Comment text can contain names, contact details or sensitive disclosures: redact these before sharing exports or training corpora.

Use the official API and follow its current terms, developer policies and data-retention requirements. Consult https://developers.google.com/youtube/terms/developer-policies before a real deployment. This project does not grant permission to retain data indefinitely. Run the 30-day purge and delete corresponding exports/model inputs as needed. Re-check deleted/private content and removal requests; automatic remote deletion synchronization is not implemented.

The application reads public data only. Retention, click-through rate and subscriber conversion require creator authorization and are absent. Avoid inferring private characteristics, targeting individual commenters or treating spam predictions as accusations. Demand scores are planning signals, not promises of views.

Bind the backend to loopback. Before hosting remotely, add authentication, authorization, HTTPS, abuse controls and secret management. Never share .env, database files, real raw comments or locally trained model artifacts by accident.
