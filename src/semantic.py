from functools import lru_cache


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


def cluster(texts: list[str]):
    from bertopic import BERTopic
    from umap import UMAP
    from hdbscan import HDBSCAN

    embeddings = encoder().encode(
        texts, batch_size=16, show_progress_bar=False, normalize_embeddings=True
    )
    model = BERTopic(
        embedding_model=encoder(),
        umap_model=UMAP(
            n_neighbors=min(15, len(texts) - 1), n_components=2, init="random", random_state=42
        ),
        hdbscan_model=HDBSCAN(min_cluster_size=2),
        calculate_probabilities=False,
    )
    labels, _ = model.fit_transform(texts, embeddings)
    return labels
