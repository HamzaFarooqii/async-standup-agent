"""
Stage 5: Semantic Clustering using Gemini embeddings + scikit-learn.
Groups team updates by shared work theme.
"""
import logging
from typing import List, Tuple

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.preprocessing import normalize

from pipeline.gemini_client import generate_with_fallback, embed_with_fallback
from models.schemas import StandupUpdate, ClusterGroup

logger = logging.getLogger(__name__)

THEME_LABELING_PROMPT = """You are a technical lead. Given these standup updates, provide a concise 2-5 word theme label describing what they have in common.

Return ONLY the label. Nothing else. No punctuation at the end.

Updates:
{updates}
"""


def _build_text_for_embedding(update: StandupUpdate) -> str:
    parts = []
    if update.done:
        parts.append(update.done)
    if update.today:
        parts.append(update.today)
    if update.blockers:
        parts.append(update.blockers)
    return " ".join(parts) if parts else (update.transcript or update.member_name)


def generate_embeddings(updates: List[StandupUpdate]) -> List[StandupUpdate]:
    """Generate text embeddings for each update."""
    texts = [_build_text_for_embedding(u) for u in updates]
    logger.info(f"Generating embeddings for {len(texts)} updates...")

    embeddings = embed_with_fallback(texts)

    for update, embedding in zip(updates, embeddings):
        update.embedding = embedding

    logger.info("Embeddings generated.")
    return updates


def cluster_updates(updates: List[StandupUpdate], distance_threshold: float = 0.4) -> List[StandupUpdate]:
    """Cluster updates using agglomerative clustering on cosine similarity."""
    if len(updates) < 2:
        if updates:
            updates[0].cluster_id = 0
        return updates

    embeddings = np.array([u.embedding for u in updates])
    embeddings = normalize(embeddings)

    clustering = AgglomerativeClustering(
        n_clusters=None,
        distance_threshold=distance_threshold,
        metric="cosine",
        linkage="average",
    )
    labels = clustering.fit_predict(embeddings)

    for update, label in zip(updates, labels):
        update.cluster_id = int(label)

    logger.info(f"Formed {len(set(labels))} cluster(s) from {len(updates)} updates.")
    return updates


def label_clusters(updates: List[StandupUpdate]) -> List[ClusterGroup]:
    """Generate human-readable theme labels for each cluster."""
    cluster_map: dict[int, List[StandupUpdate]] = {}
    for u in updates:
        cid = u.cluster_id if u.cluster_id is not None else 0
        cluster_map.setdefault(cid, []).append(u)

    groups = []
    for cluster_id, cluster_updates in sorted(cluster_map.items()):
        texts = []
        for u in cluster_updates:
            parts = []
            if u.done:
                parts.append(u.done)
            if u.today:
                parts.append(u.today)
            texts.append(f"{u.member_name}: " + " | ".join(parts))

        prompt = THEME_LABELING_PROMPT.format(updates="\n".join(texts))
        try:
            theme = generate_with_fallback(prompt).strip()[:50]
        except Exception as e:
            logger.warning(f"Theme labeling failed: {e}")
            theme = f"Theme {cluster_id + 1}"

        group = ClusterGroup(
            cluster_id=cluster_id,
            theme=theme,
            member_names=[u.member_name for u in cluster_updates],
            update_ids=[u.id for u in cluster_updates],
        )
        groups.append(group)
        logger.info(f"Cluster {cluster_id}: '{theme}' — {[u.member_name for u in cluster_updates]}")

    return groups


def run_clustering_pipeline(updates: List[StandupUpdate]) -> Tuple[List[StandupUpdate], List[ClusterGroup]]:
    """Full clustering pipeline: embed → cluster → label."""
    if not updates:
        return updates, []
    updates = generate_embeddings(updates)
    updates = cluster_updates(updates)
    groups = label_clusters(updates)
    return updates, groups
