import numpy as np

from benchmarks.ml.wdc_density import fade, variants


def test_smooth_fade_is_monotone_and_flat_outside_interval():
    assert fade(2500, 3000, 10000) == 1
    assert fade(6500, 3000, 10000) == 0.5
    assert fade(16000, 3000, 10000) == 0
    values = [fade(n, 3000, 10000) for n in range(4999, 5002)]
    assert values[0] > values[1] > values[2]
    assert values[0] - values[2] < 0.001


def test_density_includes_isolates_and_disables_boost_in_crowded_graph():
    cols = "text.trigrams codes.longest_unshared conflict_count description.available description.jaccard numbers.jaccard words.coverage codes.longest_shared".split()
    d = dict(
        clean=np.full(3, 0.12),
        x=np.tile([0.6, 0, 0, 1, 1, 1, 0.6, 0], (3, 1)),
        ids=np.array([[0, 1], [1, 2], [0, 2]]),
        labels=np.arange(10),
    )
    density, scores = variants(d, cols)
    assert density == 0.3
    np.testing.assert_array_equal(scores["both"], d["clean"])
    d["labels"] = np.arange(5000)
    _, before = variants(d, cols)
    d["labels"] = np.arange(5001)
    _, after = variants(d, cols)
    assert before["step"][0] == 2 * after["step"][0]
    assert abs(before["both"][0] - after["both"][0]) < 0.0001
    d["labels"] = np.arange(10000)
    _, large = variants(d, cols)
    np.testing.assert_array_equal(large["both"], d["clean"])
