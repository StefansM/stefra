"""Tests for similarity detection module."""

from stefra.similarity import UnionFind


def test_union_find_basic():
    uf = UnionFind()
    uf.union(1, 2)
    uf.union(2, 3)
    assert uf.find(1) == uf.find(3)


def test_union_find_separate_groups():
    uf = UnionFind()
    uf.union(1, 2)
    uf.union(3, 4)
    assert uf.find(1) != uf.find(3)


def test_union_find_groups():
    uf = UnionFind()
    uf.union(1, 2)
    uf.union(2, 3)
    uf.union(4, 5)
    groups = uf.groups()
    assert len(groups) == 2
    group_sizes = sorted(len(g) for g in groups.values())
    assert group_sizes == [2, 3]


def test_union_find_single_element():
    uf = UnionFind()
    uf.find(42)
    groups = uf.groups()
    assert len(groups) == 1
    assert 42 in groups[42]
