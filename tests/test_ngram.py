from abt.ngram import find_overlaps, words


def test_words_normalise_case_and_punctuation():
    assert words("Ensure MFA, now!") == ["ensure", "mfa", "now"]


def test_overlap_detected_at_threshold():
    ref = ["one two three four five six seven eight nine ten eleven twelve thirteen"]
    hit = {"a.md": "x one two three four five six seven eight nine ten eleven twelve y"}
    miss = {"b.md": "one two three four five six seven eight nine ten eleven"}
    assert len(find_overlaps(ref, hit, n=12)) == 1
    assert find_overlaps(ref, miss, n=12) == []
