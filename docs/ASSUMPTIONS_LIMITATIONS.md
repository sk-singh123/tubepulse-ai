# Assumptions and limitations

These are working conditions, not proven facts. Validate them for your own dataset.

## Assumptions

1. Public comments reflect the opinions of at least part of the active audience. We describe analysed commenters, not silent viewers.
2. Public comments are enabled and accessible through the YouTube API. A valid API key and accessible public comments are prerequisites.
3. Selected videos contain enough comments for meaningful analysis. Small samples are labelled cautiously; no strong conclusion follows from a few comments.
4. Comments contain useful opinions, questions, complaints, suggestions or requests. Some comments are noise and must be excluded.
5. Selected technology and educational channels represent the intended initial domain. The first research dataset should stay within this domain.
6. Manual annotators follow the same labelling instructions. Review disagreements before training.
7. English, Hindi and Hinglish can be identified with reasonable accuracy. This must be measured on reviewed multilingual examples; the default rules are not validated.
8. Historical requests provide useful signals for future-content planning. Requests are planning evidence and may become outdated.
9. Likes and replies provide an imperfect indication of importance. We cap their influence and never equate engagement with quality.
10. Public API information is accurate when collected. Record collection times and refresh or remove stale records.
11. Models trained on selected channels can generalize to reasonably similar channels. Use an unseen-channel holdout to test this assumption.
12. CUDA-compatible hardware is available for accelerated training, while CPU execution remains possible. Verify CUDA at runtime and retain CPU execution.

## Limitations

1. Commenters do not represent every viewer.
2. Strong positive and negative opinions may be overrepresented.
3. Deleted, private, unavailable and disabled comments cannot be analysed.
4. API quotas and network failures restrict collection.
5. Sarcasm, humour and indirect meaning can be misclassified.
6. Hindi and Hinglish spelling is inconsistent.
7. One comment may contain several sentiments and intentions.
8. Human annotators may disagree or make mistakes.
9. Praise and general discussion may greatly outnumber requests.
10. Topic-clustering algorithms may merge different topics or separate similar ones.
11. Recommendations cannot guarantee video success.
12. Video success also depends on title, thumbnail, timing, quality, competition and YouTube’s recommendation system.
13. Likes and replies can be manipulated by bots or coordinated activity.
14. Technology-channel models may not generalize to gaming, politics, music, cooking, healthcare or entertainment.
15. Audience interests and language change over time.
16. Transformer training requires more memory, energy and time than traditional ML.
17. Deep learning may provide only a small improvement over a simpler model.
18. Transformer predictions are not completely explainable.
19. Public comments still create privacy and ethical responsibilities.
20. Private metrics such as retention, click-through rate and subscriber conversion are unavailable without creator authorization.
21. The Chrome extension depends on the backend, internet connection, API quota and deployed models.
22. Preliminary partial results can change after full analysis.
23. Very small comment samples should not produce strong recommendations.
24. Topic names generated automatically may require human correction.
25. Spam detection will not identify every bot or coordinated campaign.
26. Model confidence does not prove that a prediction is correct.
27. Cached results may briefly differ from the latest comments.
28. “Real-time” analysis is limited by YouTube API response speed and data availability.
