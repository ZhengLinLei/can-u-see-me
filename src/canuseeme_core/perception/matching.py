"""Face embedding comparison. Pure numpy so it is easy to test."""

import numpy as np


def normalize(vector: np.ndarray) -> np.ndarray:
    return vector / (np.linalg.norm(vector) + 1e-9)


def match_embedding(
    embedding: np.ndarray, known_matrix: np.ndarray, known_person_ids: list[int], threshold: float
) -> tuple[int | None, float]:
    """(person_id, cosine score) of the closest known face; person_id None below threshold.

    All embeddings must be L2-normalized, so the dot product is the cosine similarity.
    """
    if not known_person_ids:
        return None, 0.0
    scores = known_matrix @ embedding
    best = int(np.argmax(scores))
    score = float(scores[best])
    return (known_person_ids[best] if score >= threshold else None), score
