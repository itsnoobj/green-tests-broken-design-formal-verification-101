#!/usr/bin/env bash
# Draw the reachable state graph of a Quint spec as a clean PNG (and optionally SVG).
# Usage: ./scripts/draw_state_graph.sh specs/refunds/refund.qnt [--bad EXPR] [--keep-finished] [--no-open]
#                                      [--svg] [--project VAR[,VAR]] [--max-states N]
# --project draws only those variables and merges states that look the same afterwards. VAR is a state
#   variable or a record field inside one (refund_n.qnt: `phase` = the phase of every order, as a sorted
#   multiset, so orders are interchangeable). Action arguments like (1) are dropped from merged labels.
# --bad is a Python expression over the state variables (any/all/max/min/sum/len allowed).
# Pipeline: quint compile (TLA+) -> TLC state dump (dot) -> python3 relabel -> graphviz dot -> PNG.
# Assumes the spec has actions `init` and `step`. Output: shopfront/out/<spec-name>/.
set -euo pipefail

die() { echo "draw_state_graph: $*" >&2; exit 1; }

SPEC="" BAD="" KEEP=0 OPEN=1 MAX_STATES=60 SVG=0 PROJECT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --bad) [ $# -ge 2 ] || die "--bad needs an expression"; BAD="$2"; shift 2 ;;
    --keep-finished) KEEP=1; shift ;;
    --no-open) OPEN=0; shift ;;
    --svg) SVG=1; shift ;;
    --project) [ $# -ge 2 ] || die "--project needs VAR[,VAR]"; PROJECT="$2"; shift 2 ;;
    --max-states) [ $# -ge 2 ] || die "--max-states needs a number"; MAX_STATES="$2"; shift 2 ;;
    -*) die "unknown flag: $1" ;;
    *) SPEC="$1"; shift ;;
  esac
done
[ -n "$SPEC" ] || die "usage: draw_state_graph.sh <spec.qnt> [--bad EXPR] [--keep-finished] [--no-open] [--svg] [--project VAR[,VAR]] [--max-states N]"
[[ "$MAX_STATES" =~ ^[0-9]+$ ]] || die "--max-states needs a number"
[ -f "$SPEC" ] || die "spec not found: $SPEC"

command -v quint >/dev/null || die "quint not found (npm i -g @informalsystems/quint)"
command -v dot >/dev/null || die "graphviz 'dot' not found (brew install graphviz)"
command -v python3 >/dev/null || die "python3 not found"

# Java: try java_home 17+, then brew openjdk@17, then JAVA_HOME as already set.
for cand in "$(/usr/libexec/java_home -v 17+ 2>/dev/null || true)" \
            "$(brew --prefix openjdk@17 2>/dev/null || true)/libexec/openjdk.jdk/Contents/Home" \
            "${JAVA_HOME:-}"; do
  if [ -n "$cand" ] && [ -x "$cand/bin/java" ]; then JAVA_HOME="$cand"; break; fi
done
[ -x "${JAVA_HOME:-}/bin/java" ] || die "java 17+ not found (brew install openjdk@17)"
export JAVA_HOME

JAR=$(ls ~/.quint/apalache-dist-*/apalache/lib/apalache.jar 2>/dev/null | sort | tail -1 || true)
[ -n "$JAR" ] || die "apalache.jar not found under ~/.quint (run: quint verify once to download it)"

NAME=$(basename "$SPEC" .qnt)
SPEC_ABS=$(cd "$(dirname "$SPEC")" && pwd)/$(basename "$SPEC")
OUT="$(cd "$(dirname "$0")/.." && pwd)/out/$NAME"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"

quint compile --target tlaplus "$SPEC_ABS" > compiled.tla 2> compile.err || { cat compile.err >&2; die "quint compile failed"; }
MODULE=$(sed -n 's/^-* MODULE \([A-Za-z0-9_]*\) -*$/\1/p' compiled.tla | head -1)
[ -n "$MODULE" ] || die "no MODULE line in compiled TLA+"
mv compiled.tla "$MODULE.tla"   # TLC needs file name == module name
printf 'INIT q_init\nNEXT q_step\n' > "$MODULE.cfg"

# -deadlock: finished flows are not errors. -workers 1: stable output.
java -cp "$JAR" tlc2.TLC -deadlock -workers 1 -dump dot,actionlabels states.raw.dot \
  -config "$MODULE.cfg" "$MODULE.tla" > tlc.log 2>&1 || { tail -20 tlc.log >&2; die "TLC failed"; }
N=$(sed -n 's/.* \([0-9][0-9,]*\) distinct states found.*/\1/p' tlc.log | tail -1 | tr -d ,)
[ -n "$N" ] || die "could not read distinct state count from TLC output"
echo "TLC: $N distinct states"
[ "$N" -le 200000 ] || echo "warning: $N states; TLC dump and Python parse will be slow and large" >&2
# Projection can shrink the graph, so then the limit applies to the projected node count (checked below).
[ -n "$PROJECT" ] || [ "$N" -le "$MAX_STATES" ] || die "too many states to draw ($N > $MAX_STATES); try --project VAR or --max-states"

python3 - "$SPEC_ABS" "$BAD" "$KEEP" "$PROJECT" "$MAX_STATES" <<'PY'
import html, re, sys
from collections import Counter, deque

spec, bad_expr, keep, project, max_states = sys.argv[1], sys.argv[2], sys.argv[3] == "1", sys.argv[4], int(sys.argv[5])
raw = open("states.raw.dot").read()

def die(msg): sys.exit(f"draw_state_graph: {msg}")

# Variable order = declaration order in the .qnt file.
declared = re.findall(r"^\s*var\s+(\w+)\s*:", open(spec).read(), re.M)

def unescape(s):
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), s)

class V(str): pass            # Quint variant without payload, e.g. Idle
class MS(tuple): pass         # sorted multiset of projected values

TOK = re.compile(r'\s*(<<|>>|\|->|\[|\]|\{|\}|,|"(?:[^"\\]|\\.)*"|-?\d+|[A-Za-z_]\w*)')

def parse_tla(text):
    """TLC value text -> bool/int/str/V/list/dict. Anything unparseable stays a one-line string."""
    if TOK.sub("", text).strip(): return " ".join(text.split())
    toks, pos = TOK.findall(text), 0
    def items(close, one):
        nonlocal pos
        out = []
        while toks[pos] != close:
            out.append(one())
            if toks[pos] == ",": pos += 1
        pos += 1
        return out
    def field():
        nonlocal pos
        k = toks[pos]; pos += 2   # name, '|->'
        return (k, val())
    def val():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t in ("<<", "{"): return items(">>" if t == "<<" else "}", val)
        if t == "[":
            d = dict(items("]", field))
            if len(d) == 1 and list(d.values()) == [{"tag": "UNIT"}]: return V(next(iter(d)))
            return d
        if t in ("TRUE", "FALSE"): return t == "TRUE"
        if t[0] == '"': return t[1:-1]
        if t[0] in "-0123456789": return int(t)
        return t
    try:
        return val()
    except (IndexError, ValueError):
        return " ".join(text.split())

def parse_state(label):
    text = unescape(label)
    ms = list(re.finditer(r"^(?:/\\ )?([A-Za-z_]\w*) = ", text, re.M))
    return {m.group(1): parse_tla(text[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(text)].strip())
            for i, m in enumerate(ms)}

nodes = {}   # tlc id -> {var: value}
for nid, lab in re.findall(r'^(-?\d+) \[label="((?:[^"\\]+|\\.)*)"', raw, re.M):
    nodes[nid] = parse_state(lab)
edges = re.findall(r'^(-?\d+) -> (-?\d+) \[label="([^"]*)"', raw, re.M)
start = re.search(r"^(-?\d+) \[[^\n]*style = filled", raw, re.M).group(1)

order = [v for v in declared if any(v in n for n in nodes.values())]
order += sorted({v for n in nodes.values() for v in n} - set(order))

def is_rec_seq(x): return isinstance(x, list) and x and all(isinstance(e, dict) for e in x)
first = nodes[start]
if not bad_expr:
    if "refunded" in order and not is_rec_seq(first.get("refunded")): bad_expr = "refunded > 100"
    else:
        seqs = [v for v in order if is_rec_seq(first[v]) and "refunded" in first[v][0]]
        if seqs: bad_expr = f"any(o['refunded'] > 100 for o in {seqs[0]})"
SAFE = {"any": any, "all": all, "max": max, "min": min, "sum": sum, "len": len}
bad_code = compile(bad_expr, "<--bad>", "eval") if bad_expr else None
def is_bad(vals):
    return bool(bad_code and eval(bad_code, {"__builtins__": SAFE, **vals}))

def sortkey(x): return (0, x, "") if isinstance(x, int) else (1, 0, str(x))

def fmt(x):
    if isinstance(x, MS):
        return ", ".join(f"{fmt(v)} x{c}" if c > 1 else fmt(v) for v, c in sorted(Counter(x).items(), key=lambda e: sortkey(e[0])))
    if isinstance(x, bool): return str(x).lower()
    if isinstance(x, list): return "[" + ", ".join(fmt(e) for e in x) + "]"
    if isinstance(x, dict): return "{" + ", ".join(f"{k}: {fmt(v)}" for k, v in x.items()) + "}"
    return str(x)

def lookup(vals, name):
    """State variable, or a record field inside one (all elements of a sequence -> sorted multiset)."""
    if name in vals: return vals[name]
    for v in order:
        x = vals[v]
        if is_rec_seq(x) and all(name in e for e in x): return MS(sorted((e[name] for e in x), key=sortkey))
        if isinstance(x, dict) and name in x: return x[name]
    die(f"--project: no variable or field '{name}' (variables: {', '.join(order)})")

pvars = [p for p in project.split(",") if p] or order
def proj(vals):
    return {v: lookup(vals, v) for v in pvars} if project else {v: vals[v] for v in order}

keyof, rep, members, bad_keys, n_bad = {}, {}, Counter(), set(), 0
for nid, vals in nodes.items():
    p = proj(vals)
    k = tuple(fmt(p[v]) for v in pvars)   # state content, independent of TLC fingerprints
    keyof[nid] = k; members[k] += 1; rep.setdefault(k, p)
    if is_bad(vals): bad_keys.add(k); n_bad += 1
if len(members) > max_states:
    die(f"too many nodes to draw ({len(members)} > {max_states}); use --project VAR[,VAR] or --max-states")

emap = {}   # (src key, dst key) -> set of action labels
for a, b, l in edges:
    ka, kb = keyof[a], keyof[b]
    if not keep and ka == kb and (project or l == "finished"): continue
    emap.setdefault((ka, kb), set()).add(re.sub(r"\(.*\)$", "", l) if project else l)
kept = {e: ", ".join(sorted(ls)) for e, ls in emap.items()}
out_edges = {}
for (ka, kb), l in kept.items(): out_edges.setdefault(ka, []).append((l, kb))

# BFS from start gives stable ids; ties broken by action name, then state content.
start_key = keyof[start]
ids, queue = {start_key: 0}, deque([start_key])
while queue:
    cur = queue.popleft()
    for _, nxt in sorted(out_edges.get(cur, [])):
        if nxt not in ids:
            ids[nxt] = len(ids); queue.append(nxt)
for k in sorted(members):   # states only reachable via dropped edges
    ids.setdefault(k, len(ids))

def node_label(p, bad, count):
    rows = []
    def is_variant(x): return isinstance(x, V) or (isinstance(x, MS) and x and all(isinstance(e, V) for e in x))
    heads = [v for v in pvars if is_variant(p[v])]
    for v in heads:
        parts = fmt(p[v]).split(", ") if isinstance(p[v], MS) else [str(p[v])]
        for part in parts:
            rows.append(f'<tr><td colspan="2"><font point-size="20" color="#e6edf7"><b>{html.escape(part)}</b></font></td></tr>')
    for v in pvars:
        if v in heads: continue
        val = p[v]
        text = fmt(val)
        color = "#fbbf24" if v == "refunded" and isinstance(val, int) and not isinstance(val, bool) and val > 0 else "#c9d1e0"
        rows.append(f'<tr><td align="left"><font color="#8b95a8">{html.escape(v)}</font></td>'
                    f'<td align="right"><font color="{color}">{html.escape(text)}</font></td></tr>')
    if count > 1:
        rows.append(f'<tr><td colspan="2"><font point-size="11" color="#8b95a8">x{count} states</font></td></tr>')
    if bad:
        rows.append('<tr><td colspan="2"><font color="#f87171"><b>BUG</b></font></td></tr>')
    return ('<<table border="0" cellborder="0" cellspacing="0" cellpadding="3">' + "".join(rows) + "</table>>")

L = ['digraph states {',
     'graph [rankdir=LR, bgcolor="#0a0c14", pad=0.4, nodesep=0.5, ranksep=1.1, dpi=100, size="16,9"];',
     'node [shape=box, style="rounded,filled", fontname="Menlo", fontsize=15, fillcolor="#161b26", color="#7cc4fa", penwidth=1.5, margin="0.18,0.1"];',
     'edge [fontname="Menlo", fontsize=14, color="#7cc4fa", fontcolor="#c9d1e0", arrowsize=0.9];',
     'start [shape=point, width=0.15, color="#7cc4fa", fillcolor="#7cc4fa"];']
for k in sorted(ids, key=ids.get):
    bad = k in bad_keys
    attrs = f"label={node_label(rep[k], bad, members[k])}"
    if bad: attrs += ', color="#f87171", fillcolor="#3b1219", penwidth=2.5'
    if k == start_key: attrs += ", penwidth=4"
    L.append(f"s{ids[k]} [{attrs}];")
L.append(f"start -> s{ids[start_key]};")
for (ka, kb), l in sorted(kept.items(), key=lambda e: (ids[e[0][0]], e[1], ids[e[0][1]])):
    L.append(f's{ids[ka]} -> s{ids[kb]} [label="{l}"];')
L.append("}")
open("states.dot", "w").write("\n".join(L) + "\n")
what = f"{len(nodes)} states" if not project else f"{len(nodes)} states -> {len(members)} nodes (project {project})"
print(f"{what}, {len(kept)} edges, {n_bad} violating states" + (f" in {len(bad_keys)} nodes" if project else "") + (f" for '{bad_expr}'" if bad_expr else ""))
PY

dot -Tpng states.dot -o states.png
[ "$SVG" = 0 ] || dot -Tsvg states.dot -o states.svg
mkdir -p "$OUT"
cp states.dot states.png "$MODULE.tla" "$OUT/"
[ "$SVG" = 0 ] || cp states.svg "$OUT/"
[ "$(wc -c < states.raw.dot)" -gt 10000000 ] || cp states.raw.dot "$OUT/"   # big dumps are not kept
echo "wrote $OUT/states.png"
[ "$SVG" = 0 ] || echo "wrote $OUT/states.svg"
[ "$OPEN" = 1 ] && open "$OUT/states.png"
exit 0
