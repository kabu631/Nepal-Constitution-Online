"""Measure the live site's answers on the question set: are the right provisions chosen, and are all quotes official text?

    PYTHONPATH=. python scripts/measure_answers.py      (the API must be running)
"""
import collections
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from backend.app.evaluation.dataset import load_questions
from backend.app.rag.answer import _flat
from backend.app.services.corpus import get_corpus

sys.stdout.reconfigure(encoding="utf-8")
Q = load_questions()
# the published text as a reader sees it, clause numbers included
flat = {g: "".join("\n".join("\n".join(_flat(e, g)) for e in get_corpus().entries.values() if e.parent is None).split()) for g in ("ne", "en")}

PACE, start = 5.0, time.time()


def ask(i):
    # the reader limit is per address; this test stands in for many readers of the local site
    time.sleep(max(0, start + i * PACE - time.time()))  # the free plan allows about 15 requests a minute
    t = time.time()
    for attempt in range(4):  # a server restart in the middle must not throw away the whole run
        try:
            r = httpx.post("http://127.0.0.1:8765/api/v1/chat", json={"question": Q[i].query}, headers={"X-Forwarded-For": f"10.9.{i // 10}.1"}, timeout=90)
            r.raise_for_status()
            break
        except httpx.HTTPError as e:
            print(f"{Q[i].id}: {type(e).__name__}, trying again", flush=True)
            time.sleep(10 * (attempt + 1))
    else:
        raise SystemExit("The API does not answer. Is it running?")
    return r.json(), time.time() - t


with ThreadPoolExecutor(3) as pool:
    got = list(pool.map(ask, range(len(Q))))
m, rows, bad = collections.defaultdict(list), [], []
for q, (d, s) in zip(Q, got):
    cited = list(dict.fromkeys(c["provision_id"].split(".")[0] for c in d["citations"]))
    want = set(q.roots)
    hit = None
    if want:
        hit = bool(want & set(cited))
        m["shows an expected provision"].append(hit)
        m["expected provision comes first"].append(bool(cited) and cited[0] in want)
        if cited:
            m["share of shown provisions that are expected"].append(len(want & set(cited)) / len(cited))
        if exact := [e for e in q.expected if "." in e]:  # the question is answered in one sub-article, not just somewhere in the article
            near = lambda e: ".".join(e.split(".")[:2])
            ok = any(c["provision_id"] == near(e) or c["provision_id"].startswith(near(e) + ".") for c in d["citations"] for e in exact)
            m["shows the exact sub-article"].append(ok)
            if not ok:
                print("sub-article:", q.id, q.query, exact, [c["provision_id"] for c in d["citations"]], sep=" | ")
        m["quotes the sentence"].append(bool(d.get("quotes")))
    else:
        m["unanswerable: no answer claimed"].append(d["confidence"] == "insufficient_evidence")
    for x in d.get("quotes", []):
        q1 = "".join(x["text"].split())
        m["quotes that are official text"].append(q1 in flat["ne"] or q1 in flat["en"])
    m["seconds"].append(s)
    if hit is False or (not want and d["confidence"] != "insufficient_evidence"):
        bad.append((q.id, q.query, sorted(want), cited, d["confidence"], d.get("note")))
    m["selector was available"].append(d.get("note") != "selection_unavailable")
    rows.append({"id": q.id, "cited": cited, "quotes": d.get("quotes"), "note": d.get("note"), "confidence": d["confidence"]})
for k, v in m.items():
    print(f"{k}: {sorted(v)[len(v) // 2]:.1f} (median)" if k == "seconds" else f"{k}: {sum(v) / len(v):.3f} of {len(v)}")
print("notes", collections.Counter(r["note"] for r in rows))
for b in bad:
    print(*b, sep=" | ")
json.dump(rows, open(sys.argv[1] if len(sys.argv) > 1 else "data/evaluation/results/live_answers.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
