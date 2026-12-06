# Human development challenges

These are practical issues we expect a student team to face. They are guidance, not claims that every incident happened in this build.

## 1. Creating and securing a YouTube API key

**Difficulty:** We need to handle creating and securing a youtube api key without hiding mistakes.

**Why it happens:** Keys can leak through source code or logs.

**How it appears:** Requests fail or an exposed key consumes quota.

**How to solve it:** Enable the API, restrict the key and place it in .env.

**How to prevent it next time:** Keep .env ignored and rotate exposed credentials.

## 2. Understanding quota usage

**Difficulty:** We need to handle understanding quota usage without hiding mistakes.

**Why it happens:** Each official endpoint consumes quota, including retries.

**How it appears:** Collection stops with a quota message.

**How to solve it:** Reduce collection scope and check Google Cloud usage.

**How to prevent it next time:** Budget calls and cache pages.

## 3. Comments being disabled

**Difficulty:** We need to handle comments being disabled without hiding mistakes.

**Why it happens:** Creators control whether comments are enabled.

**How it appears:** A video returns no accessible thread list.

**How to solve it:** Skip it and explain why.

**How to prevent it next time:** Treat disabled comments as a normal outcome.

## 4. API pagination

**Difficulty:** We need to handle api pagination without hiding mistakes.

**Why it happens:** The API returns a page at a time.

**How it appears:** Only the first hundred comments appear.

**How to solve it:** Follow nextPageToken and fetch replies separately.

**How to prevent it next time:** Test more than one page with mocked responses.

## 5. Interrupted collection

**Difficulty:** We need to handle interrupted collection without hiding mistakes.

**Why it happens:** Networks and laptops can stop mid-run.

**How it appears:** A job ends before all pages arrive.

**How to solve it:** Resubmit to resume persisted pages.

**How to prevent it next time:** Write each page before advancing its checkpoint.

## 6. Duplicate comments

**Difficulty:** We need to handle duplicate comments without hiding mistakes.

**Why it happens:** Replies, retries and copied text overlap.

**How it appears:** Counts are inflated.

**How to solve it:** Upsert by ID and compare normalized text.

**How to prevent it next time:** Check deduplication before every experiment.

## 7. Deleted videos

**Difficulty:** We need to handle deleted videos without hiding mistakes.

**Why it happens:** Videos can become private or disappear.

**How it appears:** A saved URL cannot be retrieved.

**How to solve it:** Mark it unavailable and remove stale data.

**How to prevent it next time:** Run regular retention and availability reviews.

## 8. Choosing representative channels

**Difficulty:** We need to handle choosing representative channels carefully.

**Why it happens:** Popular channels dominate easy samples.

**How it appears:** The dataset describes only highly engaged fans.

**How to solve it:** Sample recent and older videos from both typical and popular uploads.

**How to prevent it next time:** Record channel, age and popularity strata before collecting.

## 9. Finding enough next-video requests

**Difficulty:** We need to handle finding enough next-video requests carefully.

**Why it happens:** Praise often outnumbers actionable requests.

**How it appears:** The request class has too few reviewed examples.

**How to solve it:** Oversample likely requests for training while keeping evaluation representative.

**How to prevent it next time:** Track class counts during annotation.

## 10. Class imbalance

**Difficulty:** We need to handle class imbalance carefully.

**Why it happens:** Common labels dominate the loss.

**How it appears:** Accuracy looks high while requests are missed.

**How to solve it:** Use class weights and inspect per-label recall and macro F1.

**How to prevent it next time:** Set minority-class acceptance checks before experiments.

## 11. Defining sentiment labels

**Difficulty:** We need to handle defining sentiment labels carefully.

**Why it happens:** A request is not automatically dissatisfaction.

**How it appears:** Reviewers mark praise plus a request as mixed.

**How to solve it:** Require both positive and negative evidence for mixed.

**How to prevent it next time:** Keep contrasting examples in the guide.

## 12. Defining overlapping intent labels

**Difficulty:** We need to handle defining overlapping intent labels carefully.

**Why it happens:** A viewer can praise, ask and request at once.

**How it appears:** Single-label intent drops useful meaning.

**How to solve it:** Select every supported intent independently.

**How to prevent it next time:** Review common label combinations together.

## 13. Annotator disagreement

**Difficulty:** We need to handle annotator disagreement carefully.

**Why it happens:** People interpret tone differently.

**How it appears:** Kappa and span agreement fall.

**How to solve it:** Adjudicate disagreements and retain unclear examples outside training.

**How to prevent it next time:** Run a shared pilot before a large batch.

## 14. Sarcasm and humour

**Difficulty:** We need to handle sarcasm and humour carefully.

**Why it happens:** Literal words may reverse the intended meaning.

**How it appears:** An ironic compliment becomes praise.

**How to solve it:** Review context where legitimately available and mark uncertainty.

**How to prevent it next time:** Keep a sarcasm error slice instead of guessing fixes.

## 15. English, Hindi and Hinglish mixing

**Difficulty:** We need to handle english, hindi and hinglish mixing carefully.

**Why it happens:** Sentences switch scripts and vocabulary.

**How it appears:** English-only models miss Hindi clauses.

**How to solve it:** Use multilingual annotation and evaluate each language slice.

**How to prevent it next time:** Recruit reviewers comfortable with both scripts and Hinglish.

## 16. Hinglish spelling variation

**Difficulty:** We need to handle hinglish spelling variation carefully.

**Why it happens:** Romanization has no single spelling standard.

**How it appears:** Samajh, samjh and similar forms are treated differently.

**How to solve it:** Keep original text and use subword or character features.

**How to prevent it next time:** Add spelling variation to regression fixtures.

## 17. Emoji interpretation

**Difficulty:** We need to handle emoji interpretation carefully.

**Why it happens:** The same symbol depends on surrounding words.

**How it appears:** A laughing emoji is misread as approval.

**How to solve it:** Read emoji with the sentence; mark ambiguous standalone symbols.

**How to prevent it next time:** Maintain examples of context-dependent emoji.

## 18. Spam and promotional comments

**Difficulty:** We need to handle spam and promotional comments carefully.

**Why it happens:** Promotions imitate normal conversation.

**How it appears:** Repeated offers dominate topic ranks.

**How to solve it:** Review suspicious patterns and exclude likely spam with an uncertainty note.

**How to prevent it next time:** Audit false positives; do not accuse individual users of being bots.

## 19. Preventing train-test leakage

**Difficulty:** We need to handle preventing train-test leakage carefully.

**Why it happens:** Related comments from one video share vocabulary.

**How it appears:** Random comment splitting produces inflated scores.

**How to solve it:** Split whole videos and remove duplicate text first.

**How to prevent it next time:** Persist split IDs and prohibit test-based tuning.

## 20. Selecting a multilingual transformer

**Difficulty:** We need to handle selecting a multilingual transformer carefully.

**Why it happens:** Language coverage is not task accuracy.

**How it appears:** A larger model costs more without helping requests.

**How to solve it:** Compare multilingual candidates on fixed validation and heldout channels.

**How to prevent it next time:** Record licences, parameter counts and memory before training.

## 21. Long model downloads

**Difficulty:** We need to handle long model downloads carefully.

**Why it happens:** Weights are large and network access varies.

**How it appears:** Startup hangs or download fails midway.

**How to solve it:** Download once to a trusted cache and resume where supported.

**How to prevent it next time:** Separate model preparation from request-time inference.

## 22. CUDA and PyTorch version mismatch

**Difficulty:** We need to handle cuda and pytorch version mismatch carefully.

**Why it happens:** Driver, Python and torch wheel must be compatible.

**How it appears:** Torch imports but cannot use the GPU.

**How to solve it:** Install a compatible CUDA wheel in a clean environment.

**How to prevent it next time:** Save the tested driver/runtime report and package lock.

## 23. GPU not being detected

**Difficulty:** We need to handle gpu not being detected carefully.

**Why it happens:** A CPU-only wheel can coexist with an NVIDIA driver.

**How it appears:** nvidia-smi works but torch CUDA is false.

**How to solve it:** Check torch version and is_available, then reinstall the correct wheel.

**How to prevent it next time:** Run check_environment before every training environment change.

## 24. GPU out-of-memory errors

**Difficulty:** We need to handle gpu out-of-memory errors carefully.

**Why it happens:** Parameters, optimizer states and activations consume VRAM.

**How it appears:** A batch fails with an out-of-memory error.

**How to solve it:** Reduce batch size and sequence length; accumulate gradients.

**How to prevent it next time:** Measure free memory and start with the low_vram profile.

## 25. Slow data loading

**Difficulty:** We need to handle slow data loading carefully.

**Why it happens:** Tokenization and disk work may starve the GPU.

**How it appears:** GPU utilization is low between batches.

**How to solve it:** Profile the loader, use dynamic padding and tune workers.

**How to prevent it next time:** Benchmark pinned memory and persistent workers before enabling them.

## 26. Slow inference

**Difficulty:** We need to handle slow inference carefully.

**Why it happens:** Per-comment calls and model reloads add overhead.

**How it appears:** Progress stalls even on a fast GPU.

**How to solve it:** Keep one loaded model and infer in length-aware batches.

**How to prevent it next time:** Benchmark warm and cold latency separately.

## 27. BERTopic producing unclear topics

**Difficulty:** We need to handle bertopic producing unclear topics carefully.

**Why it happens:** Embeddings and vocabulary may not match the domain.

**How it appears:** Cluster names are generic or unrelated.

**How to solve it:** Inspect representative comments and revise topic names.

**How to prevent it next time:** Maintain a reviewed topic-quality sample.

## 28. Too many small topic clusters

**Difficulty:** We need to handle too many small topic clusters carefully.

**Why it happens:** Clustering density settings can be too strict.

**How it appears:** Many one-comment topics appear.

**How to solve it:** Tune minimum cluster size on reviewed examples and retain noise separately.

**How to prevent it next time:** Avoid forcing unrelated outliers into one topic.

## 29. Naming clusters meaningfully

**Difficulty:** We need to handle naming clusters meaningfully carefully.

**Why it happens:** Frequent words do not always describe intent.

**How it appears:** A topic is named please video.

**How to solve it:** Use requested spans and allow a human rename.

**How to prevent it next time:** Check that names match supporting examples.

## 30. Designing a fair demand score

**Difficulty:** We need to handle designing a fair demand score carefully.

**Why it happens:** Likes, volume and recency have different scales.

**How it appears:** One viral comment dominates the list.

**How to solve it:** Normalize components and cap per-comment engagement.

**How to prevent it next time:** Publish weights and compare rankings under alternative weights.

## 31. Avoiding overconfident recommendations

**Difficulty:** We need to handle avoiding overconfident recommendations carefully.

**Why it happens:** A neat ranked list can look like certainty.

**How it appears:** Users read a score as guaranteed views.

**How to solve it:** Show support counts, sample limitations and uncalibrated confidence.

**How to prevent it next time:** Review interface wording alongside model outputs.

## 32. Setting up FastAPI background workers

**Difficulty:** We need to handle setting up fastapi background workers carefully.

**Why it happens:** Requests and long jobs have different lifecycles.

**How it appears:** The browser waits or jobs vanish on restart.

**How to solve it:** Return IDs quickly, persist state and mark interrupted jobs.

**How to prevent it next time:** Test restarts and duplicate submissions.

## 33. Redis not running

**Difficulty:** We need to handle redis not running carefully.

**Why it happens:** An external broker adds a service dependency.

**How it appears:** Production workers cannot pick up jobs.

**How to solve it:** Add broker health checks and a supervised Redis service when implementing production mode.

**How to prevent it next time:** Keep local in-process mode explicit; do not claim Redis is implemented here.

## 34. Database locking in SQLite

**Difficulty:** We need to handle database locking in sqlite carefully.

**Why it happens:** Concurrent writers compete for one local database.

**How it appears:** Writes time out under several workers.

**How to solve it:** Use WAL, bounded concurrency and short transactions.

**How to prevent it next time:** Move to a tested PostgreSQL/queue design before scaling.

## 35. CORS errors

**Difficulty:** We need to handle cors errors carefully.

**Why it happens:** Browser origins differ by scheme, host and port.

**How it appears:** A request works in a terminal but is blocked in a browser.

**How to solve it:** Allow only the intended frontend origins and test preflight.

**How to prevent it next time:** Document localhost versus 127.0.0.1 consistently.

## 36. Chrome Manifest V3 restrictions

**Difficulty:** We need to handle chrome manifest v3 restrictions carefully.

**Why it happens:** Popup and worker lifetimes are short.

**How it appears:** Closing the popup stops progress polling.

**How to solve it:** Store backend jobs independently and retrieve state on reopen.

**How to prevent it next time:** Test navigation, reopening and offline states in installed Chrome.

## 37. Chrome extension content-security-policy errors

**Difficulty:** We need to handle chrome extension content-security-policy errors carefully.

**Why it happens:** Remote executable scripts are disallowed.

**How it appears:** A remote script silently fails.

**How to solve it:** Bundle scripts locally and use textContent for comments.

**How to prevent it next time:** Keep a restrictive manifest and avoid inline handlers.

## 38. YouTube single-page navigation

**Difficulty:** We need to handle youtube single-page navigation carefully.

**Why it happens:** The page can change videos without a full reload.

**How it appears:** The popup analyses the previous video.

**How to solve it:** Re-read the active tab URL while the popup is open.

**How to prevent it next time:** Test watch-to-Shorts and video-to-video transitions.

## 39. Backend deployment

**Difficulty:** We need to handle backend deployment carefully.

**Why it happens:** Local defaults are not a public-service architecture.

**How it appears:** Several server workers duplicate collection.

**How to solve it:** Use a shared queue, authentication and TLS before remote exposure.

**How to prevent it next time:** Document the single-process local boundary.

## 40. Environment-variable configuration

**Difficulty:** We need to handle environment-variable configuration carefully.

**Why it happens:** Different terminals and services read different settings.

**How it appears:** A key exists but the backend reports it missing.

**How to solve it:** Load the project .env and restart the backend.

**How to prevent it next time:** Provide .env.example and never print secret values.

## 41. Windows-versus-WSL path issues

**Difficulty:** We need to handle windows-versus-wsl path issues carefully.

**Why it happens:** Drive letters and venv binaries are platform-specific.

**How it appears:** Imports or executable paths fail after switching systems.

**How to solve it:** Create a separate Linux environment and use project-relative data paths.

**How to prevent it next time:** Document both shell command sets.

## 42. Package dependency conflicts

**Difficulty:** We need to handle package dependency conflicts carefully.

**Why it happens:** Transitive packages change independently.

**How it appears:** Tests warn or fail after an installation.

**How to solve it:** Pin compatible versions and run pip check.

**How to prevent it next time:** Save a tested lock and recreate clean environments.

## 43. Reproducing model results

**Difficulty:** We need to handle reproducing model results carefully.

**Why it happens:** Seeds alone do not capture data or package changes.

**How it appears:** Repeated runs disagree unexpectedly.

**How to solve it:** Save data hashes, split IDs, versions and configurations.

**How to prevent it next time:** Compare identical snapshots and record unavoidable nondeterminism.

## 44. Model drift

**Difficulty:** We need to handle model drift carefully.

**Why it happens:** Topics, slang and viewer interests change.

**How it appears:** Old labels no longer fit current comments.

**How to solve it:** Review time-based performance and recent low-confidence samples.

**How to prevent it next time:** Schedule human audits before retraining or replacing models.

## 45. Protecting user privacy

**Difficulty:** We need to handle protecting user privacy carefully.

**Why it happens:** Public comment text can still expose personal details.

**How it appears:** Exports contain names or contact information.

**How to solve it:** Strip author metadata and review text before sharing.

**How to prevent it next time:** Minimize retention and keep removal procedures.

## 46. Creating understandable documentation

**Difficulty:** We need to handle creating understandable documentation carefully.

**Why it happens:** Authors know shortcuts that beginners do not.

**How it appears:** A student cannot reproduce setup from a clean machine.

**How to solve it:** Write exact commands and distinguish demo from live data.

**How to prevent it next time:** Have someone follow the README without oral help.

## 47. Making error messages helpful

**Difficulty:** We need to handle making error messages helpful carefully.

**Why it happens:** Raw exceptions expose jargon or secrets.

**How it appears:** A user sees a status code or key-bearing URL.

**How to solve it:** Map expected errors to a cause and next action.

**How to prevent it next time:** Test error messages and redact logs.

## 48. Balancing accuracy against real-time speed

**Difficulty:** We need to handle balancing accuracy against real-time speed carefully.

**Why it happens:** Better models may consume more time and power.

**How it appears:** The interface feels slow despite higher offline F1.

**How to solve it:** Measure latency and minority-class quality together.

**How to prevent it next time:** Choose the simplest model meeting measured requirements.

## What we learned

A working dashboard is only the beginning. We still need good labels, honest comparisons and repeatable measurements. During this build, package access, missing Python on PATH and a theme mismatch needed concrete fixes. The GPU worked after installing the CUDA wheel, but that does not prove any trained model is good. Our next research step is collecting a small, reviewed corpus and learning from its errors before scaling up.
