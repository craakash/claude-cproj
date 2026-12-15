"""Find a project from a loose description: tf-idf over each project's own text, typo tolerant."""
import difflib
import math
import os
import re

from . import projects

STOPWORDS = set("a an and the of for to in on with my our that this it is was i we me project "
                "thing stuff one about from by at as be or work which where did".split())


def words(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower().replace("_", " ")):
        if w in STOPWORDS or len(w) < 2:
            continue
        for suf in ("ing", "ies", "es", "ed", "s"):
            if len(w) > 4 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def corpus(path):
    """Weighted word counts for one project: folder name and label count 3x, the rest 1x."""
    counts = {}

    def add(text, wt):
        for w in words(text):
            counts[w] = counts.get(w, 0) + wt

    add(os.path.basename(path.rstrip("/ ")) + " " + os.path.basename(os.path.dirname(path)), 3)
    add(projects.describe(path), 3)
    for f in projects.memory_files(path):
        head = open(f, errors="replace").read(800)
        add(os.path.basename(f)[:-3], 1)
        m = re.search(r"^description:\s*(.+)$", head, re.M)
        add(m.group(1) if m else (head if f.endswith("MEMORY.md") else ""), 1)
    for name, n in (("CLAUDE.md", 40), ("README.md", 20)):
        try:
            add("".join(open(os.path.join(path, name), errors="replace").readlines()[:n]), 1)
        except OSError:
            pass
    return counts


def find(picks, query, limit=6):
    """Projects ranked by how well their text matches the query, best first."""
    q = words(query)
    if not q:
        return []
    docs = [(n, corpus(n["path"])) for n in picks]
    vocab = {}
    for _, c in docs:
        for w in c:
            vocab[w] = vocab.get(w, 0) + 1
    total = len(docs)
    terms = {}
    for t in q:
        if t in vocab:
            terms[t] = [(t, 1.0)]
            continue
        close = difflib.get_close_matches(t, vocab, n=3, cutoff=0.78)
        pref = [w for w in vocab if len(t) >= 4 and w.startswith(t)][:3]
        terms[t] = [(w, 0.8) for w in dict.fromkeys(close + pref)]
    ranked = []
    for n, c in docs:
        score, hit = 0.0, 0
        for cands in terms.values():
            best = max((math.log1p(c[w]) * math.log(1 + total / vocab[w]) * sim
                        for w, sim in cands if w in c), default=0)
            if best:
                score += best
                hit += 1
        if score:
            ranked.append((score * hit / len(q), n))  # reward matching more of the words
    ranked.sort(key=lambda x: -x[0])
    return [n for _, n in ranked[:limit]]
