"""Study logic with invented rows; the corpus-based questions are checked in tests/api."""
import random
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.app.services.study import choose, is_question, remember

NOW = datetime(2026, 1, 31, tzinfo=timezone.utc)
ago = lambda **k: NOW - timedelta(**k)
row = lambda i, part=1, kind="figures": SimpleNamespace(id=i, article_number=i, part_number=part, kind=kind)


def test_missed_questions_are_due_at_once_and_known_ones_later():
    m = remember([(1, False, ago(minutes=5)), (2, True, ago(hours=2)), (3, True, ago(days=2)), (4, True, ago(days=9)), (4, True, ago(days=2))])
    assert m[1].due(NOW) and not m[2].due(NOW) and m[3].due(NOW)
    assert m[4].streak == 2 and not m[4].due(NOW)


def test_a_wrong_answer_resets_and_repeating_at_once_does_not_count_twice():
    assert remember([(1, True, ago(days=9)), (1, True, ago(days=5)), (1, False, ago(days=1))])[1].streak == 0
    assert remember([(1, True, ago(minutes=9)), (1, True, ago(minutes=5))])[1].streak == 1


def test_practice_brings_back_missed_questions_and_still_teaches_new_ones():
    rows = [row(i) for i in range(1, 41)]
    m = remember([(i, False, ago(days=1)) for i in range(1, 21)])
    why = [w for _, w in choose(rows, m, 9, NOW, random.Random(1))]
    assert why.count("missed") == 6 and len(why) == 9
    assert len({r.id for r, _ in choose(rows, {}, 10, NOW, random.Random(1))}) == 10


def test_practice_never_returns_more_than_exist():
    assert len(choose([row(1), row(2)], {}, 10, NOW)) == 2


def test_questions_are_told_apart_from_keywords():
    assert is_question("राष्ट्रपतिको पदावधि कति वर्षको हुन्छ") and is_question("who appoints the prime minister")
    assert not is_question("citizenship") and not is_question("right to equality")
