"""Citation checks with a scripted entailment function. The passages are invented fixtures."""
from backend.app.rag.verify import Evidence, check

EV = [Evidence(1, {16}, "Article 16. Every person has the right to live with dignity. No law shall provide for death.", ""),
      Evidence(2, {63}, "Article 63. The term of office is five years.", "")]


def says(table, contradiction=()):
    def f(sentence, passages):
        return [((0.95 if any(k in sentence and n == i for k, n in table.items()) else 0.05), 0.9 if any(c in sentence for c in contradiction) else 0.0)
                for i in range(1, len(passages) + 1)]
    return f


def test_supported_sentence_with_right_citation_is_kept():
    v = check("Everyone may live with dignity [1].", EV, says({"dignity": 1}))
    assert v.text == "Everyone may live with dignity. [1]" and v.cited == [1] and v.draft_citations_right == 1


def test_wrong_citation_is_corrected_to_the_passage_that_supports_it():
    v = check("The term is five years [1].", EV, says({"term": 2}))
    assert v.text.endswith("[2]") and v.draft_citations_right == 0


def test_article_number_used_as_a_citation_is_understood():
    v = check("Everyone may live with dignity [16].", EV, says({"dignity": 1}))
    assert v.cited == [1] and v.draft_citations_right == 1


def test_unsupported_sentence_is_removed():
    v = check("The President appoints mayors [1]. Everyone may live with dignity [1].", EV, says({"dignity": 1}))
    assert v.kept == 1 and "not supported" in v.removed[0]["reason"]


def test_invented_article_is_removed_even_if_the_model_calls_it_supported():
    v = check("Article 99 protects dignity [1].", EV, says({"dignity": 1}))
    assert v.kept == 0 and "names an article" in v.removed[0]["reason"]


def test_changed_figures_are_removed():
    assert check("The term is ten years [2].", EV, says({"term": 2})).kept == 0
    assert check("The term is 7 years [2].", EV, says({"term": 2})).kept == 0


def test_a_contradiction_discards_the_whole_draft():
    v = check("Everyone may live with dignity [1]. Death is allowed [1].", EV, says({"dignity": 1}, ["allowed"]))
    assert v.contradicted and v.kept == 0 and v.text == ""


def test_nepali_sentences_and_digits():
    ev = [Evidence(1, {63}, "धारा ६३ पदावधि पाँच वर्षको हुनेछ", "")]
    assert check("पदावधि ५ वर्षको हुन्छ [१]।", ev, says({"पदावधि": 1})).kept == 1
    assert check("पदावधि दश वर्षको हुन्छ [१]।", ev, says({"पदावधि": 1})).kept == 0


def test_a_changed_count_is_removed_even_when_the_entailment_model_accepts_it():
    """Seen in use: "elected once" was accepted where the passage said nothing of the kind, or said twice."""
    ev = [Evidence(1, {1}, "दुई पटक निर्वाचित भइसकेको व्यक्ति उम्मेदवार हुन सक्ने छैन । A person elected twice shall not be a candidate.", "")]
    for wrong in ("एक पटक निर्वाचित भएको व्यक्ति उम्मेदवार हुन सक्ने छैन [1]।", "A person elected once may not be a candidate [1].",
                  "A person elected for one term may not be a candidate [1]."):
        assert check(wrong, ev, says({"व्यक्ति": 1, "person": 1})).kept == 0, wrong
    for right in ("दुई पटक निर्वाचित व्यक्ति उम्मेदवार हुन सक्दैन [1]।", "A person elected 2 times may not be a candidate [1]."):
        assert check(right, ev, says({"व्यक्ति": 1, "person": 1})).kept == 1, right


def test_fractions_ages_and_the_nepali_six():
    ev = [Evidence(1, {1}, "दुई तिहाइ बहुमत । a majority of two-thirds; forty-five years; पाँच वर्ष हुनेछ", "")]
    entails = says({"a": 1, "वर्ष": 1})
    assert check("It needs a one-third majority [1].", ev, entails).kept == 0
    assert check("It needs a two thirds majority [1].", ev, entails).kept == 1
    assert check("The age is a minimum of 45 years [1].", ev, entails).kept == 1
    assert check("अवधि छ वर्ष हो [1]।", ev, entails).kept == 0
    assert check("अवधि पाँच वर्ष छ [1]।", ev, entails).kept == 1
