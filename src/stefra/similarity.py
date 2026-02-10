"""Ride similarity detection using corridor overlap."""

import logging

import psycopg

from stefra import db

logger = logging.getLogger(__name__)


class UnionFind:
    """Simple union-find for clustering similar rides."""

    def __init__(self) -> None:
        self.parent: dict[int, int] = {}

    def find(self, x: int) -> int:
        if x not in self.parent:
            self.parent[x] = x
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, x: int, y: int) -> None:
        rx, ry = self.find(x), self.find(y)
        if rx != ry:
            self.parent[rx] = ry

    def groups(self) -> dict[int, list[int]]:
        clusters: dict[int, list[int]] = {}
        for x in self.parent:
            root = self.find(x)
            clusters.setdefault(root, []).append(x)
        return clusters


# Approximate degree equivalent of 50m at ~51°N latitude
BUFFER_DEG_50M = 0.0005


def detect_similar_rides(
    conn: psycopg.Connection,
    buffer_m: float = 50,
    threshold: float = 0.8,
    start_radius: float = 200,
    end_radius: float = 200,
) -> list[list[int]]:
    """Detect groups of similar rides using corridor overlap.

    Batch algorithm executed in a single PostGIS query:
    1. Coarse filter: Find pairs with nearby start AND end points (geography)
    2. Fine filter: For each pair, compute fraction of simplified track points
       within a degree-based buffer of the other track (geometry).
       Uses LEAST of both directions for symmetric overlap.
    3. Cluster: Group similar pairs using union-find connected components.

    Returns list of groups (each group is a list of activity IDs), filtered to
    groups with 2+ members.
    """
    buffer_deg = buffer_m / 111000 * 1.15  # rough m->deg with latitude correction

    logger.info(
        "Finding similar rides (start/end within %dm, buffer %.5f°, threshold %.0f%%)...",
        start_radius, buffer_deg, threshold * 100,
    )

    similar_pairs = db.find_similar_pairs(
        conn,
        start_radius=start_radius,
        end_radius=end_radius,
        buffer_deg=buffer_deg,
        threshold=threshold,
    )

    logger.info("Found %d similar pairs", len(similar_pairs))

    # Cluster using union-find
    uf = UnionFind()
    for id_a, id_b, _overlap in similar_pairs:
        uf.union(id_a, id_b)

    # Extract groups with 2+ members
    all_groups = uf.groups()
    return [members for members in all_groups.values() if len(members) >= 2]
