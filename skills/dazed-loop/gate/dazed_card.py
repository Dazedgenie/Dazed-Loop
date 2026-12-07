#!/usr/bin/env python3
"""dazed_card.py - the builder's fail card: every gate failure on one short page.

The gate's stdout names the failed gates and nothing else, and gate_report.json
is long. A builder with a small context (a local model) either never sees the
numbers or spends its context reading them. The card lists, in a few KB:

  - every failing gate, under its criterion, worst first: the value, the mark,
    how far off and which way, the part or view, the picture to look at, and a
    one-line hint for that kind of gate
  - near misses: gates that pass by less than --near (2% of the mark by
    default), so a fix elsewhere does not quietly break them
  - with --prev: gates that passed last round and fail now (regressions)

It only reads the report; it never changes a mark. dazed_gate.py writes
gate_card.md beside gate_report.json on every run.

usage: dazed_card.py GATE_REPORT.json [--prev PREV_GATE_REPORT.json] [--near 0.02] [--out CARD.md]
"""
import json, os, sys

CRITERIA = ("silhouette", "topology", "deformation", "other")
MAX_LINES = 40          # failing gates shown in full; the rest are counted
PICTURE = {"silhouette": "gate_overlay.png (blue: model outside the sheet, orange: sheet outside the model)",
           "topology": None, "deformation": "deform_poses.png (red stretch, magenta clipping, yellow lifted)"}

# One hint per kind of gate: what usually moves the number. First match wins.
HINTS = (
    ("part_", "fix this part's shape in its own box (gate_parts.png); move whole limbs before nudging radii"),
    ("iou_", "compare the overlay: orange means add volume there, blue means take it away"),
    ("height", "scale or rebuild to the target height; don't stretch one part"),
    ("feet_on_ground", "move the model so its lowest point sits at y = 0"),
    ("centred_x", "centre the model on x = 0"),
    ("tri_budget", "decimate or drop hidden faces; keep loops at the joints"),
    ("closed", "close the holes (cap open rings, weld seams)"),
    ("topo_open_edges", "close the holes (cap open rings, weld seams)"),
    ("winding", "recalculate normals outside; check inside-out pieces"),
    ("loose_parts", "join pieces that should touch, or delete strays"),
    ("topo_non_manifold", "remove internal faces and edges shared by 3+ faces"),
    ("topo_degenerate", "dissolve zero-area faces (merge by distance)"),
    ("topo_duplicate", "delete duplicate faces"),
    ("topo_sliver", "remove thin wedge faces: bevel with 1 segment, avoid fan caps, add cross cuts"),
    ("topo_poles", "reroute edge flow so fewer vertices meet 6+ edges"),
    ("topo_joint_loops", "add edge loops across this joint (at least the mark)"),
    ("topo_joint_poles", "move poles out of the bending band round this joint"),
    ("topo_uv_present", "unwrap the mesh (TEXCOORD_0)"),
    ("topo_uv_outside", "pack UVs inside 0..1"),
    ("topo_uv_flipped", "flip the mirrored faces in their island"),
    ("topo_uv_overlap", "unfold the overlapping islands"),
    ("topo_uv_stretch", "add seams so no face maps more than the aniso limit one way"),
    ("deform_rig_present", "skin the mesh, or say in the locked config why it has no rig (the user's OK)"),
    ("deform_bones_present", "add the missing bones with the names the config wants"),
    ("deform_front_matches_rig", "the rig faces the other way from deform.front: ask the main session, don't edit the config"),
    ("deform_weights", "give every vertex weight; clear weights on far bones"),
    ("deform_joint_", "the joint is missing or too sparse: add faces round its head"),
    ("deform_pose_", "fix weights and loops round the joint named in the reason"),
    ("deform_clip_", "the worst frame of this clip; fix weights and loops round the named joint"),
    ("bend_", "smooth the weights round the bending joint; add loops"),
    ("bones_present", "add the missing bones"),
)
MIN_GATES = ("iou_", "part_", "topo_joint_loops_")   # higher is better; every other limit is a ceiling


def hint(name):
    for prefix, text in HINTS:
        if name.startswith(prefix):
            return text
    return None


def measure(name, g):
    """(text, shortfall as a share of the mark or None) for one gate."""
    v = g.get("value")
    if "target" in g and "tol" in g and isinstance(v, (int, float)):
        off = v - g["target"]
        need = abs(off) - g["tol"]
        way = "lower" if off > 0 else "raise"
        if need > 0:
            return f"{v} vs {g['target']} +/- {g['tol']}: {way} by {need:.4g}", need / max(abs(g["target"]), 1e-9)
        spare = g["tol"] - abs(off)  # near only when under a tenth of the tolerance is left
        return f"{v} vs {g['target']} +/- {g['tol']}: {spare:.4g} to spare", (0.0 if spare < 0.1 * g["tol"] else None)
    if "limit" in g and isinstance(v, (int, float)) and isinstance(g["limit"], (int, float)):
        lim = g["limit"]
        if name.startswith(MIN_GATES):
            gap = lim - v
            text = f"{v} (needs >= {lim}): " + (f"raise by {gap:.4g}" if gap > 0 else f"{-gap:.4g} to spare")
        else:
            gap = v - lim
            text = f"{v} (limit <= {lim}): " + (f"lower by {gap:.4g}" if gap > 0 else f"{-gap:.4g} to spare")
        if gap <= 0 and isinstance(v, int) and isinstance(lim, int):
            return text, None  # a count at or under its limit (one body, no holes) is normal, not a near miss
        return text, (gap / abs(lim) if lim else None)
    if isinstance(g.get("why"), list) and g["why"]:     # a deform pose or clip
        return "; ".join(g["why"]), None
    if g.get("why"):
        return str(g["why"]), None
    return f"value {json.dumps(v)}", None


def extras(g):
    bits = []
    if "box_px" in g:
        bits.append(f"box {g['box_px']}")
    if g.get("worst_frame") is not None:
        bits.append(f"worst frame {g['worst_frame']}")
    if g.get("worst_edge_bone"):
        bits.append(f"worst edge on {g['worst_edge_bone']}")
    return ", ".join(bits)


def card(rep, prev=None, near=0.02):
    gates = rep.get("gates", {})
    fails = {c: [] for c in CRITERIA}
    nears = []
    for name, g in gates.items():
        text, gap = measure(name, g)
        c = g.get("criterion") if g.get("criterion") in fails else "other"
        if not g.get("ok"):
            fails[c].append((-(gap if gap is not None else 1e9), name, text, g))
        elif gap is not None and -near <= gap <= 0:
            nears.append((gap, name, text))
    nfail = sum(len(v) for v in fails.values())
    head = "PASS: every gate passed" if rep.get("passed") else f"FAIL: {nfail} gate(s) failed"
    if rep.get("calibration"):
        head += " (calibration run: never passes)"
    out = [f"# Gate card: {rep.get('model', '?')}", "", head + ". Fix every line below; the gate decides, not this card.", ""]
    crit = rep.get("criteria", {})
    out.append("Criteria: " + ", ".join(f"{c} {'pass' if v.get('passed') else ('judged later' if v.get('passed') is None else 'FAIL')}"
                                        for c, v in crit.items()))
    shown = 0
    for c in CRITERIA:
        if not fails[c]:
            continue
        rows = sorted(fails[c], key=lambda r: r[0])
        out += ["", f"## {c} ({len(rows)} failing)"]
        if PICTURE.get(c):
            out.append(f"Look at: {PICTURE[c]}")
        for _, name, text, g in rows:
            if shown >= MAX_LINES:
                break
            line = f"- {name}: {text}"
            ex = extras(g)
            if ex:
                line += f" [{ex}]"
            h = hint(name)
            if h:
                line += f". Try: {h}"
            out.append(line)
            shown += 1
    if shown < nfail:
        out.append(f"- ... {nfail - shown} more failing gates in gate_report.json")
    if nears:
        out += ["", f"## Near misses (pass by under {near:.0%} of the mark, or a tenth of a tolerance; keep them passing)"]
        out += [f"- {name}: {text}" for _, name, text in sorted(nears, reverse=True)]
    if prev is not None:
        pg = prev.get("gates", {})
        broke = [n for n, g in gates.items() if not g.get("ok") and pg.get(n, {}).get("ok")]
        fixed = [n for n, g in gates.items() if g.get("ok") and n in pg and not pg[n].get("ok")]
        out += ["", "## Since last round"]
        out.append("- Broke (passed last round): " + (", ".join(broke) if broke else "none"))
        out.append("- Fixed: " + (", ".join(fixed) if fixed else "none"))
    return "\n".join(out) + "\n"


def write(report_path, prev_path=None, near=0.02, out_path=None):
    rep = json.load(open(report_path))
    prev = json.load(open(prev_path)) if prev_path and os.path.exists(prev_path) else None
    text = card(rep, prev, near)
    out_path = out_path or os.path.join(os.path.dirname(os.path.abspath(report_path)), "gate_card.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return out_path, text


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0].startswith("--"):
        print(__doc__); sys.exit(2)
    opts = {"--prev": None, "--near": "0.02", "--out": None}
    rest = a[1:]
    while rest:
        k = rest.pop(0)
        if k not in opts or not rest:
            print(__doc__); sys.exit(2)
        opts[k] = rest.pop(0)
    _, text = write(a[0], opts["--prev"], float(opts["--near"]), opts["--out"])
    print(text, end="")
