from devfactory.modules.proof.diversity import DiversityResult, jaccard, pair_ok, select_distinct


def test_jaccard():
    assert jaccard(set(), set()) == 0.0
    assert jaccard({"a", "b"}, {"b", "c"}) == 1 / 3


def _d(cross, sym):
    return DiversityResult([f"t{i}" for i in range(len(cross))], cross, sym)


def test_pair_rejected_when_one_solution_passes_other_tests():
    d = _d([[1, 1.0], [0, 1]], [[1, 0], [0, 1]])
    assert not pair_ok(d, 0, 1)


def test_pair_rejected_on_symbol_overlap():
    d = _d([[1, 0], [0, 1]], [[1, 0.5], [0.5, 1]])
    assert not pair_ok(d, 0, 1)


def test_select_distinct_skips_duplicate():
    # t0 and t1 are duplicates (t0's patch passes all of t1's tests); t2 distinct from both
    cross = [[1, 1.0, 0], [0.2, 1, 0], [0, 0, 1]]
    sym = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    sel = select_distinct(_d(cross, sym), 2, {"t0": 0.9, "t1": 0.8, "t2": 0.7})
    assert sel in (["t0", "t2"], ["t1", "t2"])
    assert select_distinct(_d(cross, sym), 3, {}) is None
