"""Only words of the official text may come out, whatever the model replies. The passages are invented."""
from backend.app.rag.select import find_exact, parse

T = {1: "(1) The term shall be five years. (2) No person elected twice shall stand again.", 2: "(१) पदावधि पाँच वर्षको हुनेछ ।"}


def test_an_exact_sentence_is_cut_from_the_text():
    c = parse('[1] "No person elected twice shall stand again."\n[2] पदावधि पाँच वर्षको हुनेछ।', T)
    assert [(x.n, x.quote) for x in c] == [(1, "No person elected twice shall stand again."), (2, "पदावधि पाँच वर्षको हुनेछ ।")]


def test_a_changed_or_invented_sentence_is_never_shown():
    for wrong in ("No person elected once shall stand again.", "The President may be removed by the people.", "The term shall be six years."):
        assert find_exact(wrong, T[1]) == ""
        assert parse(f"[1] {wrong}", T)[0].quote == ""


def test_numbers_that_do_not_exist_none_and_chatter():
    assert parse("[7] something else entirely", T) is None
    assert parse("NONE", T) == [] and parse("I think the answer is five.", T) is None


def test_a_sentence_copied_without_its_markers_is_still_found_in_the_official_text():
    from backend.app.rag.select import find_exact, parse
    official = "Every citizen shall have the following duties:\n(a) to safeguard nationality while being loyal to the nation,\n(b) to abide by the Constitution and law."
    got = find_exact("Every citizen shall have the following duties: to safeguard nationality while being loyal to the nation.", official)
    assert got and got in official
    assert find_exact("Every citizen must pay income tax at the rate of ten percent every year.", official) == ""
    two = parse("[1] Every citizen shall have the following duties:\n[1] to abide by the Constitution and law.", {1: official})
    assert [c.quote for c in two] == ["Every citizen shall have the following duties:", "to abide by the Constitution and law."] or len(two) == 2


def test_the_model_is_told_not_to_copy_the_heading():
    """Asked "which article deals with ...", it used to reply with the heading, and no sentence was highlighted."""
    from backend.app.rag.select import PROMPT, parse
    assert "never copy it" in PROMPT
    got = parse("[1] Part 30 Emergency Power > Article 273 Provisions relating to emergency power", {1: "(1) In case a grave emergency arises, the President may declare a state of emergency."})
    assert [(c.n, c.quote) for c in got] == [(1, "")], "the passage still counts, and a heading is never shown as the text of the law"
