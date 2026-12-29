from types import SimpleNamespace

import numpy as np

from benchmarks.ml.wdc_positive import expanded, extra_edges, positive_weights


def test_teacher_only_changes_weights_for_missed_positives():
    d = dict(labels=np.array([0, 0, 0, 1, 2]), ids=np.array([[0, 1], [0, 2], [0, 3], [0, 4]]))
    np.testing.assert_array_equal(
        positive_weights(d, np.array([0.72, 0.73, 0.75, 0.4])), [2, 1, 2, 1.5]
    )


def test_rare_postings_and_similarity_expansion_are_bounded():
    cards = [dict(description="") for _ in range(12)]
    cards[0]["description"] = cards[2]["description"] = "shared description " * 3
    words = [{"common123", "20250"} for _ in cards]
    words[0].add("abc12")
    words[3].add("abc12")
    top = [{} for _ in cards]
    top[0] = {i: 0.75 if i != 10 else 0.6 for i in range(1, 12)}
    assert extra_edges(cards, SimpleNamespace(words=words, top=top)) == {
        (0, 2),
        (0, 3),
        (0, 6),
        (0, 7),
        (0, 8),
        (0, 9),
    }


def test_extra_candidates_recompute_ambiguity_and_targets(tmp_path):
    d = dict(labels=np.array([1, 1, 2]), ids=np.array([[0, 1]]), x=np.ones((1, 2)))
    np.save(tmp_path / "mixed_demo.npy", np.array([-1, 1, 1]))
    np.savez(tmp_path / "expand_demo.npz", ids=np.array([[1, 2]]), x=np.zeros((1, 2)))
    after = expanded(tmp_path, "demo", d)
    np.testing.assert_array_equal(after["skip"], [False, True])
    np.testing.assert_array_equal(after["y"], [1, 0])
    assert len(d["ids"]) == 1


def test_gate_preserves_all_original_edges_and_removes_weak_additions():
    from benchmarks.ml.wdc_positive import gate

    d = dict(labels=np.arange(4), ids=np.array([[0, 1], [0, 2], [0, 3], [1, 2]]))
    graph, selected = gate(d, np.array([0.01, 0.24, 0.47, 0.48]), 2)
    np.testing.assert_array_equal(graph["ids"], d["ids"][[0, 1, 3]])
    np.testing.assert_array_equal(selected, [0.01, 0.24, 0.48])
