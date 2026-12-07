#!/usr/bin/env python3
"""dazed_reconcile.py - let measurements overrule the judge.

Run by the loop's main session after the judge, never by the builder or the
judge. Reads the judge's verdict.json, gate_report.json, looks_report.json
(dazed_looks.py) and the previous round's verdict.json, and writes
verdict_final.json and verdict_final.md: the verdict the loop acts on.

Where the judge and a measurement disagree, the measurement wins:
  no_change_claim       judge says nothing changed, but a view changed
  fixed_but_unchanged   a previous gap marked fixed where nothing changed
  outline_on_passing    an outline gap on a part whose gate crops all pass
  colour_on_matching    a colour-region gap on a part whose colours match
  colour_score          the colour category is the measured score, always
Two more are flagged, not overruled (eyes still decide them):
  changed_still_there   a gap kept "still there" where its part changed a
                        lot: ask one narrow look (that crop, that question)
                        before it counts toward a stall
  repeat_suspected      every score equals last round's though the model
                        changed: a copied verdict; rerun the judge

usage: dazed_reconcile.py VERDICT.json GATE_REPORT.json LOOKS_REPORT.json OUT_DIR
                          [--prev PREV_VERDICT.json] [--config reconcile.json]
       dazed_reconcile.py --render-diff RENDER.png PREV_RENDER.png [--views N]
           (per-view change from two fixed-camera renders, for loops without
            dazed_looks.py state; prints JSON)

verdict.json (the judge writes it; the prompt in README.md):
 {"previous_gaps": [{"id": 1, "status": "fixed|still there", "checked": "..."}],
  "changed_since_previous": true,
  "scores": {"form": 1.5, "finish": 0.75, "face": 1.0, "paws": 0.75, "appeal": 0.75},
  "parts": [{"part": "<gate part name or whole>", "pass": false, "reason": "..."}],
  "gaps": [{"id": 1, "part": "<gate part name or whole>", "view": "front",
            "kind": "outline|form|colour|paint|face|paws|other",
            "where": "...", "fix": "..."}]}
Exit 0. Exit 2 on bad input.
"""
import json, os, sys
import numpy as np

DEFAULTS = dict(
    change_min=0.03,        # share of a part/view that must change to count as "changed"
    unchanged_max=0.005,    # at or below this, nothing changed there
    colour_part_min=0.80,   # part colour agreement at or above this: colours match
    category_max=dict(form=2.5, colour=2.0, finish=1.5, face=1.5, paws=1.5, appeal=1.0),
)


def load(p):
    return json.load(open(p)) if p and os.path.exists(p) else None


def gate_parts(gate):
    """{part name: pass} from either gate version (dict of parts, or part_ gates)."""
    out = {}
    for k, p in (gate or {}).get("parts", {}).items():
        out[k] = bool(p.get("pass", p.get("ok")))
    for k, g in (gate or {}).get("gates", {}).items():
        if k.startswith("part_"):
            out.setdefault(k[5:], bool(g.get("pass", g.get("ok"))))
    return out


def related(name, names):
    """Gate parts a judge part name refers to: exact, or sharing its stem
    ("chest" -> chest_front, chest_bib_side)."""
    if not name or name in ("whole", "other"):
        return []
    if name in names:
        return [name]
    stem = name.lower().replace(" ", "_")
    return sorted(n for n in names if n.startswith(stem) or stem in n)


def change_of(part, view, changes):
    if not changes:
        return None
    if part and part in changes.get("parts", {}):
        return changes["parts"][part]["changed_frac"]
    if view and view in changes.get("views", {}):
        return changes["views"][view]["changed_frac"]
    return None


def reconcile(verdict, gate, looks, prev=None, cfg=None):
    c = dict(DEFAULTS); c.update(cfg or {})
    out = dict(overrides=[], flags=[], gaps=[], previous_gaps=[], parts=verdict.get("parts", []))
    changes = (looks or {}).get("changes")
    gparts = gate_parts(gate)
    lparts = (looks or {}).get("parts", {})

    # 1. "nothing changed"
    if changes and verdict.get("changed_since_previous") is False:
        moved = {v: d["changed_frac"] for v, d in changes["views"].items() if d["changed_frac"] >= c["change_min"]}
        if moved:
            out["overrides"].append(dict(rule="no_change_claim", judge="nothing changed since the previous round",
                                         measured=moved, result="changed"))
    out["changed_since_previous"] = (max((d["changed_frac"] for d in changes["views"].values()), default=0) >= c["change_min"]
                                     if changes else verdict.get("changed_since_previous"))

    # 2. previous gaps
    prev_gaps = {g["id"]: g for g in (prev or {}).get("gaps", [])}
    for pg in verdict.get("previous_gaps", []):
        g = prev_gaps.get(pg["id"], {})
        frac = None
        for p in related(g.get("part"), set(gparts) | set(lparts)) or [None]:
            f = change_of(p, g.get("view"), changes)
            if f is not None:
                frac = f if frac is None else max(frac, f)
        rec = dict(pg, part=g.get("part"), view=g.get("view"), kind=g.get("kind"), measured_change=frac)
        st = pg.get("status", "").lower()
        if st.startswith("fixed") and frac is not None and frac <= c["unchanged_max"]:
            rec["status"] = "still there"
            out["overrides"].append(dict(rule="fixed_but_unchanged", gap=pg["id"], judge="fixed",
                                         measured=frac, result="still there"))
        elif st.startswith("still") and frac is not None and frac >= c["change_min"]:
            rec["status"] = "contested"
            out["flags"].append(dict(rule="changed_still_there", gap=pg["id"], measured=frac,
                                     action="one narrow look at this part before it counts toward a stall"))
        out["previous_gaps"].append(rec)

    # 3. new gaps
    for g in verdict.get("gaps", []):
        kind = g.get("kind", "other")
        rel = related(g.get("part"), set(gparts) | set(lparts))
        if kind == "outline" and rel and all(gparts.get(p, False) for p in rel if p in gparts):
            out["overrides"].append(dict(rule="outline_on_passing", gap=g["id"], parts=rel,
                                         result="dropped: the gate measures outlines and these parts pass"))
            continue
        if kind == "colour" and rel:
            agree = [lparts[p]["colour_agreement"] for p in rel if p in lparts]
            if agree and min(agree) >= c["colour_part_min"]:
                out["overrides"].append(dict(rule="colour_on_matching", gap=g["id"], parts=rel, measured=min(agree),
                                             result="dropped: measured colour regions match here"))
                continue
        out["gaps"].append(g)

    # 4. scores: the judge's looks, the measured colour
    s = dict(verdict.get("scores", {}))
    if looks and "colour_score" in looks:
        if "colour" in s and abs(s["colour"] - looks["colour_score"]["value"]) > 0.25:
            out["overrides"].append(dict(rule="colour_score", judge=s["colour"], measured=looks["colour_score"]["value"]))
        s["colour"] = looks["colour_score"]["value"]
    out["scores"] = s
    out["total"] = round(sum(s.get(k, 0) for k in c["category_max"]), 2)
    out["total_max"] = sum(c["category_max"].values())
    lows = [k for k, m in c["category_max"].items() if s.get(k, 0) < m / 2]
    out["below_half"] = lows

    # 5. a copied verdict
    if prev and prev.get("scores") and out["changed_since_previous"]:
        ps = prev["scores"]
        if all(ps.get(k) == verdict.get("scores", {}).get(k) for k in ("form", "finish", "face", "paws", "appeal")):
            out["flags"].append(dict(rule="repeat_suspected", action="every judged score equals last round's though the model changed: rerun the judge fresh"))
    return out


def to_md(r):
    L = []
    s = r["scores"]
    L.append("SCORES: " + " ".join(f"{k}={s.get(k, 0)}/{m}" for k, m in DEFAULTS["category_max"].items())
             + f" total={r['total']}/{r['total_max']} (colour measured)")
    if r["below_half"]:
        L.append("BELOW HALF: " + ", ".join(r["below_half"]))
    L.append(f"CHANGED SINCE PREVIOUS: {r['changed_since_previous']}")
    if r["overrides"]:
        L.append("OVERRULED BY MEASUREMENT:")
        L += [f"- {o['rule']}: " + ", ".join(f"{k}={v}" for k, v in o.items() if k != "rule") for o in r["overrides"]]
    if r["flags"]:
        L.append("FLAGS:")
        L += [f"- {f['rule']}: " + ", ".join(f"{k}={v}" for k, v in f.items() if k != "rule") for f in r["flags"]]
    if r["previous_gaps"]:
        L.append("PREVIOUS GAPS:")
        L += [f"{g['id']}. {g['status']} - {g.get('checked', '')}"
              + (f" (measured change {g['measured_change']:.1%})" if g.get("measured_change") is not None else "")
              for g in r["previous_gaps"]]
    L.append("GAPS:")
    L += [f"{g['id']}. [{g.get('kind', '')}] {g.get('part', '')} ({g.get('view', '')}): {g.get('where', '')} -> {g.get('fix', '')}"
          for g in r["gaps"]]
    return "\n".join(L) + "\n"


def render_diff(a, b, n_views=4, de_min=10.0):
    """Share of figure pixels per view (equal-width columns) whose colour moved
    more than de_min between two renders from the same cameras."""
    from PIL import Image
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from dazed_looks import srgb_to_lab
    A = np.asarray(Image.open(a).convert("RGB"), float); B = np.asarray(Image.open(b).convert("RGB"), float)
    if A.shape != B.shape:
        raise SystemExit("renders differ in size; cameras changed")
    bg = np.median(np.concatenate([A[:3].reshape(-1, 3), A[-3:].reshape(-1, 3)]), 0)
    fg = (np.linalg.norm(A - bg, axis=-1) > 12) | (np.linalg.norm(B - bg, axis=-1) > 12)
    moved = np.linalg.norm(srgb_to_lab(A) - srgb_to_lab(B), axis=-1) > de_min
    W = A.shape[1]
    views = {}
    for i in range(n_views):
        sl = np.s_[:, i * W // n_views:(i + 1) * W // n_views]
        f = fg[sl]
        views[f"view{i + 1}"] = dict(changed_frac=round(float(moved[sl][f].mean()) if f.any() else 0.0, 4))
    return dict(views=views, parts={})


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--render-diff"]:
        n = int(a[a.index("--views") + 1]) if "--views" in a else 4
        print(json.dumps(render_diff(a[1], a[2], n), indent=1)); sys.exit(0)
    prev = cfgp = None
    if "--prev" in a:
        i = a.index("--prev"); prev = a[i + 1]; del a[i:i + 2]
    if "--config" in a:
        i = a.index("--config"); cfgp = a[i + 1]; del a[i:i + 2]
    if len(a) != 4:
        print(__doc__); sys.exit(2)
    v, g, l, out = a
    r = reconcile(load(v), load(g), load(l), load(prev), load(cfgp))
    os.makedirs(out, exist_ok=True)
    json.dump(r, open(os.path.join(out, "verdict_final.json"), "w"), indent=1)
    open(os.path.join(out, "verdict_final.md"), "w").write(to_md(r))
    print(json.dumps(dict(total=r["total"], overrides=len(r["overrides"]), flags=len(r["flags"]))))
