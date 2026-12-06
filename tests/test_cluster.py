"""Tests for butter.cluster — normalized token-overlap union-find clustering."""
from butter.cluster import assign_cluster, cluster


def _flatten(result):
    return {i: label for label, idxs in result.items() for i in idxs}


def test_cluster_groups_paraphrases_and_separates_topics():
    prompts = [
        "best CRM for startups",
        "best CRM for a small startup",
        "best project management tool",
    ]
    by_index = _flatten(cluster(prompts))
    assert by_index[0] == by_index[1]
    assert by_index[0] != by_index[2]


def test_cluster_labels_are_significant_terms():
    result = cluster(["best CRM for startups", "best CRM for a small startup"])
    assert result
    labels = list(result)
    assert all(isinstance(k, str) and k for k in labels)
    # the merged cluster holds both prompts
    assert any(len(idxs) == 2 for idxs in result.values())


def test_assign_cluster_places_similar_prompt():
    cluster(["best CRM for startups", "best project management tool"])
    cid = assign_cluster("best CRM for a small business")
    assert cid == assign_cluster("top CRM")


def test_empty_input():
    assert cluster([]) == {}


def test_cluster_is_deterministic():
    prompts = ["best CRM for startups", "best project management tool", "CRM pricing"]
    assert cluster(prompts) == cluster(prompts)
