"""Measure the reply rules on a blind set. The set was written by an agent that did not see the rules."""
import collections, json, pathlib, sys
from cme.sales.replies import classify
f = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "tests/evaluation/heldout/replies_v1.json"); rows = json.loads(f.read_text())
group = lambda c: "suppressed" if c in ("opt_out", "negative", "complaint") else "person" if c == "ambiguous" else "auto_reply" if c in ("auto_reply", "bounce") else "answer_draft"
out = collections.defaultdict(collections.Counter)
for r in rows: r["class"] = classify(r["text"]); out[r["label"], r["lang"]][group(r["class"])] += 1; out[r["label"], "all"][group(r["class"])] += 1
for k in sorted(out): print(*k, dict(out[k]))
if "-v" in sys.argv:
    for r in rows:
        g = group(r["class"])
        if (r["label"] == "stop" and g != "suppressed") or (r["label"] != "stop" and g == "suppressed"): print(r["id"], r["label"], r["class"], repr(r["text"][:150]))
