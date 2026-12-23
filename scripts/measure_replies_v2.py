"""Measure the reply rules on a blind set with headers and quoted originals. Totals only, so that the set stays blind; -v prints the rows and makes it development data.
Fixed before the set was read. What counts, worst first:
  stop answered     wants no more mail, but gets a draft of an answer
  stop as machine   wants no more mail, but is taken for a mail system (held, but nobody sees a refusal)
  lost              interested, later or unclear, but blocked for good
  person as machine a person answered, but is taken for a mail system
A person who is held for reading is never an error, only work: the share is given as 'to a person'."""
import collections, hashlib, json, pathlib, sys
from cme.sales.replies import ANSWERS, MACHINE, classify
SHUT = ("opt_out", "negative", "complaint")
group = lambda c: "blocked" if c in SHUT else "to a person" if c == "ambiguous" else "machine" if c in MACHINE else "draft"
fs = [pathlib.Path(x) for x in sys.argv[1:] if x != "-v"]; rows = [r for f in fs for r in json.loads(f.read_text())]
for f in fs: print(f.name, hashlib.sha256(f.read_bytes()).hexdigest()[:8])
n, bad = collections.defaultdict(collections.Counter), collections.defaultdict(list)
for r in rows:
    r["class"] = classify(r["text"], {**(r.get("headers") or {}), "Subject": r.get("subject", "")}, r.get("sent", "")); g = group(r["class"]); n[r["label"]][g] += 1; person = r["label"] != "machine"
    if r["label"] == "stop" and g in ("draft", "machine"): bad["stop answered" if g == "draft" else "stop as machine"].append(r)
    if r["label"] in ("engaged", "later", "unclear", "machine") and g == "blocked": bad["lost"].append(r)
    if person and r["label"] != "stop" and g == "machine": bad["person as machine"].append(r)
for k in ("stop", "decline", "engaged", "later", "unclear", "machine"): print(f"{k:8} {sum(n[k].values()):4}", dict(sorted(n[k].items())))
for k in ("stop answered", "stop as machine", "lost", "person as machine"): print(f"{k:18} {len(bad[k]):3}", dict(collections.Counter(r["lang"] for r in bad[k])))
if "-v" in sys.argv:
    for k, rs in bad.items():
        for r in rs: print("\n##", k, r["id"], r["label"], "->", r["class"], "|", r.get("subject"), r.get("headers") or "", "\n" + r["text"][:600])
