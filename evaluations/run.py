# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = [
#     "click==8.1.8",
#     "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl",
#     "spacy==3.8.7",
#     "typer==0.15.4",
# ]
# ///
"""Run an offline writing evaluation on a private JSONL manifest."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from importlib import import_module
import itertools
from itertools import combinations
import json
from pathlib import Path
import re
import statistics as st
from statistics import mean
from typing import Any


def lex(text: str) -> list[str]:
    return re.findall("[^\\W_]+(?:['\u2019][^\\W_]+)*", text.casefold().replace("\u2019", "'"))


def local_returns(doc: Any) -> float | None:
    """Nearby repeated trigram runs per 1,000 words, outside quotes, names excluded."""
    offsets = {i: t.pos_ for t in doc for i in range(t.idx, t.idx + len(t))}
    quotes = [m.start() for m in re.finditer('["\u201c\u201d]', doc.text)]
    tags = []
    words = []
    for m in re.finditer(r"[^\W_]+(?:['\u2019][^\W_]+)*", doc.text):
        words.append(m[0].casefold().replace("\u2019", "'"))
        tags.append("quoted" if bisect_right(quotes, m.start()) % 2 else offsets[m.start()])
    last: dict[tuple[str, ...], int] = {}
    previous = -2
    runs = 0
    for i in range(len(words) - 2):
        key = tuple(words[i : i + 3])
        j = last.get(key, -100)
        last[key] = i
        if not 3 <= i - j <= 50:
            continue
        pos = set(tags[i : i + 3] + tags[j : j + 3])
        if pos.intersection({"quoted", "PROPN"}) or not pos.intersection({"NOUN", "VERB", "ADJ", "ADV"}):
            continue
        runs += int(i > previous + 1)
        previous = i
    return 1000 * runs / len(words) if words else None


def mtld(seq: list[str]) -> float | None:
    def f(w: list[str]) -> float | None:
        types = set()
        span = 0
        g = 0
        for t in w:
            types.add(t)
            span += 1
            if len(types) / span <= 0.72:
                g += 1
                types.clear()
                span = 0
        if span:
            g += (1 - len(types) / span) / 0.28
        return len(w) / g if g else None

    forward, reverse = f(seq), f(seq[::-1])
    return (forward + reverse) / 2 if forward is not None and reverse is not None else None


def obs(t: str) -> list[float | None]:
    w = lex(t)
    par = [x for x in t.splitlines() if x.strip()]
    s = re.sub(r"\b(Mr|Mrs|Dr|Ms|St|Jr|Sr|Prof|Rev|Capt|Lt|Sgt|Gen)\.", r"\1", t)
    lens = [len(lex(x)) for x in re.split(r"""[.?!]+["'\u201d\u2019)]*(?:\s+|$)""", s) if lex(x)]
    tri = list(zip(w, w[1:], w[2:], strict=False))
    blocks = [w[i * len(w) // 5 : (i + 1) * len(w) // 5] for i in range(5)]
    fw = {"a", "an", "the"}

    def ar(x: list[str]) -> float:
        return 100 * sum(v in fw for v in x) / len(x)

    lc = [set(lex(x)) for x in re.split(r"""[.?!]+["'\u201d\u2019)]*(?:\s+|$)""", s) if lex(x)]
    overlaps = [100 * len(a & b) / len(a | b) for a, b in itertools.pairwise(lc)]
    q = re.split('["\u201c\u201d]', t)
    if len(q) % 2 == 0:
        raise ValueError("Check unbalanced double quotes in story body.")
    opener = [lex(x)[0] for x in par if lex(x)]
    return [
        len(w),
        st.mean(map(len, w)),
        mtld(w),
        st.mean(lens),
        st.pstdev(lens),
        len(w) / len(par),
        100 * (1 - len(set(tri)) / len(tri)),
        100 * t.count(",") / len(w),
        100 * len(lex(" ".join(q[1::2]))) / len(w),
        st.mean(overlaps) if overlaps else None,
        ar(blocks[-1]) - ar(blocks[0]),
        100 * sum(x == y for x, y in itertools.pairwise(opener)) / (len(opener) - 1) if len(opener) > 1 else None,
        100 * st.mean(len(set(w[k : k + 50])) / 50 for k in range(len(w) - 49)),
    ]


def safe(f: Any, seq: list[int]) -> float | None:
    return f(seq) if seq else None


def echoes(text: str) -> list[float | None]:
    words = lex(text)
    last = {}
    gaps = []
    for i, g in enumerate(zip(words, words[1:], words[2:], strict=False)):
        if g in last and i - last[g] >= 3:
            gaps.append(i - last[g])
        last[g] = i
    return [safe(st.median, gaps), 1000 * sum(v >= len(words) / 4 for v in gaps) / len(words), len(gaps)]


def perspective(text: str) -> list[float | None]:
    words = re.findall(r"[^\W_]+", " ".join(re.split('["\u201c\u201d]', text)[::2]).lower())
    categories = (
        "i me my mine myself",
        "we us our ours ourselves",
        "he him his himself she her hers herself they them their theirs themselves",
    )
    return [100 * sum(t in cat.split() for t in words) / len(words) if words else None for cat in categories]


CLAUSE = {"advcl", "ccomp", "xcomp", "relcl", "acl", "csubj", "csubjpass"}


def syntax(doc: Any) -> list[float | None]:
    # Exclude punctuation and whitespace from all positions and POS sequences.
    ends = [m.start() for m in re.finditer('["\u201c\u201d]', doc.text)]
    assert len(ends) % 2 == 0
    tri = []
    lens = []
    depth = []
    links = []
    nocite = []
    arcs = []
    wordpos = [Counter(), Counter()]
    lengths = [[], []]
    for s in doc.sents:
        toks = [v for v in s if not (v.is_space or v.is_punct)]
        if not toks:
            continue
        pos = {v.i: i for i, v in enumerate(toks)}
        tags = [v.pos_ for v in toks]
        tri.extend(zip(tags, tags[1:], tags[2:], strict=False))
        lens.append(len(toks))
        flags = [bisect_right(ends, v.idx) % 2 for v in toks]
        if not any(flags):
            nocite.append(len(toks))
        deep = 0
        for v, quoted in zip(toks, flags, strict=True):
            wordpos[quoted][v.pos_] += 1
            lengths[quoted].append(len(v.text))
            if v.head.i in pos and v.i != v.head.i:
                arcs.append(abs(pos[v.i] - pos[v.head.i]))
            if v.dep_ in CLAUSE:
                deep = max(deep, 1 + sum(x.dep_ in CLAUSE for x in v.ancestors))
                links.append(v.dep_)
        depth.append(deep)
    if not lens:
        raise ValueError("No parsed sentences. Supply English prose.")

    def pct(q: int, tag: str) -> float | None:
        return 100 * wordpos[q][tag] / sum(wordpos[q].values()) if lengths[q] else None

    qlen = [len(lex(x)) for x in re.split('["\u201c\u201d]', doc.text)[1::2] if lex(x)]
    return [
        st.mean(depth),
        100 * sum(x >= 2 for x in depth) / len(depth),
        100 * len(links) / sum(lens),
        st.mean(arcs) if arcs else None,
        100 * st.mean(len(set(tri[i : i + 50])) / 50 for i in range(len(tri) - 49)) if len(tri) >= 50 else None,
        st.mean(lens),
        safe(st.mean, nocite),
        1000 * len(qlen) / len(lex(doc.text)),
        safe(st.mean, qlen),
        pct(1, "PRON"),
        pct(0, "PRON"),
        pct(1, "VERB"),
        pct(0, "VERB"),
        len(lens),
        len(nocite),
        len(lengths[1]),
    ]


KEYS = [
    "words",
    "chars",
    "mtld",
    "sent",
    "sent_sd",
    "para",
    "repeated",
    "comma",
    "quote",
    "overlap",
    "article",
    "opener",
    "mattr",
    "depth",
    "nested",
    "clauses",
    "link",
    "pos3",
    "parsed",
    "unquoted",
    "quote_count",
    "quote_run",
    "qpron",
    "npron",
    "qverb",
    "nverb",
    "parser_sentences",
    "unquoted_sentences",
    "parser_quoted_tokens",
    "gap",
    "far",
    "repeats",
    "first",
    "we",
    "third",
]


def measure(doc: Any) -> dict[str, float | None]:
    text = doc.text
    if len(lex(text)) < 50:
        raise ValueError("Supply at least 50 word tokens for the sliding window.")
    return dict(zip(KEYS, obs(text) + syntax(doc) + echoes(text) + perspective(text), strict=True))


def fingerprints(doc: Any) -> dict[str, set[str]]:
    """Collect literal patterns once per story. The input can also be a pitch."""
    words = lex(doc.text)
    result = {f"words{n}": {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)} for n in (4, 5, 6)}
    result["verb_object"] = {
        v.head.lemma_.lower() + " " + v.lemma_.lower()
        for v in doc
        if v.dep_ in {"dobj", "obj"} and v.pos_ == "NOUN" and v.head.pos_ == "VERB" and v.is_alpha
    }
    return result


Row = dict[str, Any]
Patterns = dict[str, set[str]]


def digest(value: str) -> str:
    return sha256(value.encode("utf8")).hexdigest()


def key(row: Row) -> tuple[str, ...]:
    return (row["writer"], row["premise"], row["pitch_hash"], row["replicate"])


def read_manifest(path: Path) -> list[Row]:
    rows = []
    ids = set()
    cells = set()
    bodies = set()
    with path.open(encoding="utf-8-sig") as source:
        for i, line in enumerate(source, 1):
            d = json.loads(line)
            if not isinstance(d, dict):
                raise ValueError(f"Line {i} must be a JSON object.")
            d.setdefault("replicate", "1")
            for field in ("id", "writer", "arm", "premise", "pitch", "body", "replicate"):
                if not isinstance(d.get(field), str) or not d[field].strip():
                    raise ValueError(f"Line {i} needs a nonempty string for {field}.")
            if len(lex(d["body"])) < 50:
                raise ValueError(f"Line {i} needs a complete work of at least 50 words.")
            d["pitch_hash"] = digest(d["pitch"])
            d["body_hash"] = digest(d["body"])
            cell = (key(d), d["arm"])
            if d["id"] in ids or cell in cells or d["body_hash"] in bodies:
                raise ValueError(f"Line {i} duplicates an ID, experimental cell or finished text. Check the manifest.")
            ids.add(d["id"])
            cells.add(cell)
            bodies.add(d["body_hash"])
            rows.append(d)
    if not rows:
        raise ValueError("Supply at least one finished work.")
    return rows


def compare(rows: list[Row], baseline: str) -> list[Row]:
    refs = {key(r): r for r in rows if r["arm"] == baseline}
    results = []
    for arm in sorted({r["arm"] for r in rows} - {baseline}):
        sample = [r for r in rows if r["arm"] == arm]
        if {key(r) for r in sample} != refs.keys():
            raise ValueError(
                f"Match {arm} to {baseline} on writer, premise, exact pitch and replicate. Split studies if needed."
            )
        for writer in sorted({r["writer"] for r in sample}):
            subset = [r for r in sample if r["writer"] == writer]
            for name in subset[0]["measures"]:
                values = [(refs[key(r)]["measures"][name], r["measures"][name]) for r in subset]
                pairs = [(a, b) for a, b in values if a is not None and b is not None]
                results.append(
                    {
                        "writer": writer,
                        "baseline": baseline,
                        "arm": arm,
                        "measure": name,
                        "available": len(subset),
                        "n": len(pairs),
                        "base_mean": mean(a for a, b in pairs) if pairs else None,
                        "arm_mean": mean(b for a, b in pairs) if pairs else None,
                        "mean_delta": mean(b - a for a, b in pairs) if pairs else None,
                        "higher": sum(b > a for a, b in pairs),
                        "tied": sum(b == a for a, b in pairs),
                    }
                )
    return results


def recurrence(rows: list[Row], patterns: dict[str, Patterns], excluded: Patterns) -> tuple[list[Row], list[Row]]:
    groups: dict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
    types: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    evidence = []
    clean = {i: {name: vals - excluded[name] for name, vals in fp.items()} for i, fp in patterns.items()}
    for a, b in combinations(rows, 2):
        if a["arm"] != b["arm"] or a["premise"] == b["premise"]:
            continue
        left, right = sorted((a["writer"], b["writer"]))
        for name, x in clean[a["id"]].items():
            y = clean[b["id"]][name]
            group = (a["arm"], left, right, name)
            overlap = x & y
            groups[group].append((len(overlap), len(x) + len(y) - len(overlap)))
            types[group].update(overlap)
            if overlap:
                evidence.append({"a": a["id"], "b": b["id"], "feature": name, "shared": sorted(overlap)})
    summary = []
    for (arm, left, right, name), counts in sorted(groups.items()):
        total = sum(u for _, u in counts)
        hits = types[arm, left, right, name]
        shared = sum(hits.values())
        peak = max(hits.values(), default=0)
        summary.append(
            {
                "arm": arm,
                "writer": left,
                "other": right,
                "feature": name,
                "pairs": len(counts),
                "pairs_with_match": sum(v > 0 for v, _ in counts),
                "distinct": len(types[arm, left, right, name]),
                "shared": shared,
                "peak": peak,
                "remaining": shared - peak,
                "union": total,
                "per_1000": 1000 * shared / total if total else None,
            }
        )
    return summary, evidence


def prevalence(rows: list[Row], patterns: dict[str, Patterns], evidence: list[Row]) -> list[Row]:
    """Count one occurrence per work, including singleton uses in comparison groups."""
    candidates: dict[str, set[str]] = defaultdict(set)
    for entry in evidence:
        candidates[entry["feature"]].update(entry["shared"])
    result = []
    for r in rows:
        for feature, values in candidates.items():
            found = sorted(values & patterns[r["id"]][feature])
            result.append(
                {field: r[field] for field in ("id", "writer", "arm", "premise")} | {"feature": feature, "found": found}
            )
    return result


def table(path: Path, rows: list[Row]) -> None:
    if rows:
        with path.open("x", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def spans(doc: Any, split: bool) -> list[list[int]]:
    """Anchor labels to sentence spans, splitting explicit secondary clauses."""
    result = []
    for sentence in doc.sents:
        cuts = {sentence.start, sentence.end}
        if split:
            cuts.update(t.i + 1 for t in sentence if "\n" in t.text_with_ws)
            for t in sentence:
                if t.dep_ not in {"conj", "advcl", "parataxis"} or not any(
                    c.dep_ in {"nsubj", "nsubjpass", "expl"} for c in t.children
                ):
                    continue
                start, end = t.left_edge.i, t.right_edge.i + 1
                if start > sentence.start and doc[start - 1].dep_ == "cc":
                    start -= 1
                if start > sentence.start and doc[start - 1].text in {",", ";", ":"}:
                    cuts.add(start)
                elif start == sentence.start and end < sentence.end and doc[end].text in {",", ";", ":"}:
                    cuts.add(end + 1)
        for lo, hi in itertools.pairwise(sorted(cuts)):
            piece = doc[lo:hi]
            if lex(piece.text):
                result.append([piece.start_char, piece.end_char])
    return result


def prepare(path: Path, out: Path, baseline: str) -> None:
    rows = read_manifest(path)
    if baseline not in {r["arm"] for r in rows}:
        raise ValueError("Supply the study baseline.")
    nlp = import_module("spacy").load("en_core_web_sm", disable=["ner"])
    pitches = {v.text: spans(v, False) for v in nlp.pipe(sorted({r["pitch"] for r in rows}))}
    for row, doc in zip(rows, nlp.pipe((r["body"] for r in rows), batch_size=6), strict=True):
        row["units"] = spans(doc, True)
        row["anchors"] = pitches[row["pitch"]]
    with out.open("x", encoding="utf8") as f:
        json.dump({"parser": nlp.meta["version"], "rows": rows}, f)


def evaluate(path: Path, out: Path, baseline: str, individual: bool = False) -> None:
    if out.exists():
        raise FileExistsError("Choose a new private output directory.")
    rows = read_manifest(path)
    if baseline not in {r["arm"] for r in rows}:
        raise ValueError("Pass --baseline with the name of an arm in this study.")
    if not individual:
        compare([dict(r, measures={}) for r in rows], baseline)
    spacy = import_module("spacy")
    nlp = spacy.load("en_core_web_sm", disable=["ner"])
    excluded: Patterns = defaultdict(set)
    if not individual:
        for doc in nlp.pipe(sorted({r["pitch"] for r in rows}), batch_size=6):
            for name, values in fingerprints(doc).items():
                excluded[name].update(values)
    patterns = {}
    scores = []
    for r, doc in zip(rows, nlp.pipe((r["body"] for r in rows), batch_size=6), strict=True):
        try:
            result = measure(doc)
        except ValueError as exc:
            raise ValueError(f"Story {r['id']}: {exc}") from exc
        if not individual:
            patterns[r["id"]] = fingerprints(doc)
        scores.append(
            {k: r[k] for k in ("id", "writer", "arm", "premise", "replicate", "pitch_hash", "body_hash")}
            | {"measures": result}
            | ({"local_returns_v1": local_returns(doc)} if individual else {})
        )
    extra = {}
    out.mkdir(parents=True)
    if not individual:
        comparisons = compare(scores, baseline)
        summary, evidence = recurrence(scores, patterns, excluded)
        table(out / "matched.csv", comparisons)
        table(out / "recurrence.csv", summary)
        with Path(__file__).with_name("definitions.json").open(encoding="utf8") as source:
            definitions = json.load(source)
        with Path(__file__).with_name("report.html").open(encoding="utf8") as source:
            template = source.read()
        occurrences = prevalence(scores, patterns, evidence)
        data = json.dumps([definitions, comparisons, summary, occurrences], allow_nan=False).replace("<", r"\u003c")
        with (out / "index.html").open("x", encoding="utf8") as report:
            report.write(template.replace("__DATA__", data))
        extra["evidence"] = evidence
    for name, payload in {
        "stories": scores,
        **extra,
        "run": {
            "manifest_sha256": sha256(path.read_bytes()).hexdigest(),
            "baseline": baseline,
            "spacy": spacy.__version__,
            "parser": nlp.meta["version"],
            "works": len(rows),
            "code": {p.name: sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parents[0].glob("*.py")},
        },
    }.items():
        with (out / f"{name}.json").open("x", encoding="utf8") as f:
            json.dump(payload, f, indent=2, allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", default="Generic")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--individual", action="store_true", help="Write per-work measurements without comparisons.")
    mode.add_argument(
        "--prepare", action="store_true", help="Write one private JSON file with fixed text spans for annotation."
    )
    args = parser.parse_args()
    if args.prepare:
        prepare(args.manifest, args.output, args.baseline)
    else:
        evaluate(args.manifest, args.output, args.baseline, individual=args.individual)
