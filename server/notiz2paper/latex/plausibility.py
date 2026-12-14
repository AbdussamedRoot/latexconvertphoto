"""Mathe-Plausibilitätsprüfung: Klammern, Indizes, Symbol-Konsistenz.

Die Prüfung **warnt nur** – sie ändert nie etwas. Fehlalarme sind schlimmer als verpasste
Fälle; im Zweifel wird nicht gewarnt.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from . import _indexcheck as IX
from . import _tables as T
from .normalize import normalize
from .tokenize import is_control_word, tokenize


@dataclass
class Warnung:
    code: str
    message: str
    span: tuple[int, int] | None = None


# ------------------------------------------------------------------ Hilfen
def _p(x: str) -> str:
    base = x.rstrip("'")
    return T.PRETTY.get(base, base) + x[len(base):]


def pretty(s: str) -> str:
    """LaTeX-Ausschnitt lesbar machen (∇_b ξ_b statt \\nabla_b \\xi_b)."""
    toks = [t for t in tokenize(s) if t.text not in T.SPACING and t.text not in T.SIZE
            and t.text not in T.DROP]
    match: dict[int, int] = {}
    st: list[int] = []
    for k, t in enumerate(toks):
        if t.text == "{":
            st.append(k)
        elif t.text == "}" and st:
            o = st.pop()
            match[o], match[k] = k, o
    out: list[str] = []
    after_arg = False
    for k, t in enumerate(toks):
        x = t.text
        prev = toks[k - 1] if k else None
        if x in ("{", "}") and k in match and abs(match[k] - k) == 2:
            if x == "}" and k >= 3 and toks[match[k] - 1].text in ("^", "_"):
                after_arg = True
            continue
        y = T.PRETTY.get(T.SYNONYMS.get(x, x), x)
        starts_atom = x[:1].isalpha() or (is_control_word(x) and x not in ("\\left", "\\right"))
        if out and starts_atom and (after_arg or (prev is not None and t.start > prev.end)):
            out.append(" ")
        elif out and prev is not None and is_control_word(prev.text) and y == x and x[:1].isalpha():
            out.append(" ")
        out.append(y)
        after_arg = prev is not None and prev.text in ("^", "_") and x not in ("{",)
        if x == "}" and k in match and match[k] > 0 and toks[match[k] - 1].text in ("^", "_"):
            after_arg = True
    return "".join(out).strip()


def _fmt(letters) -> str:
    items = sorted(_p(x) for x in letters)
    return "{" + ", ".join(items) + "}" if items else "keine"


class _Sink:
    def __init__(self):
        self.items: list[Warnung] = []
        self._seen: set[str] = set()

    def add(self, code: str, msg: str, span=None):
        if msg not in self._seen:
            self._seen.add(msg)
            self.items.append(Warnung(code, msg, tuple(span) if span else None))


# ------------------------------------------------------------------ Klammern
_KIND_TXT = {"(": "(", "[": "[", "\\{": "\\{", "{": "{"}


def _check_brackets(latex: str, sink: _Sink) -> None:
    toks = [t for t in IX.sem_tokens(latex) if t.text not in T.SPACING and t.text not in T.DROP]
    stack: list[dict] = []
    idx: list[dict] = []
    last_letter = None

    def unclosed(e):
        if e["kind"] == "left":
            sink.add("klammer", f"\\left{e['d']} wird nicht durch \\right geschlossen", (e["s"], e["e"]))
        elif e["kind"] == "begin":
            sink.add("umgebung", f"Umgebung {e['d']} wird nicht geschlossen (\\end{{{e['d']}}} fehlt)",
                     (e["s"], e["e"]))
        else:
            sink.add("klammer", f"Klammer {_KIND_TXT[e['kind']]} wird nicht geschlossen", (e["s"], e["e"]))

    def idx_unclosed(e):
        name = "Antisymmetrisierung" if e["ch"] == "[" else "Symmetrisierung"
        first = _p(e["first"]) if e["first"] else ""
        sink.add("antisymmetrisierung", f"{name} {e['ch']}{first}… wird nicht geschlossen", (e["s"], e["e"]))

    def close_idx(t):
        e = idx.pop()
        if e["ch"] == "[" and e["count"] == 1 and t.text == "]":
            sink.add("antisymmetrisierung",
                     f"Antisymmetrisierung [{_p(e['first'])}] umfasst nur einen Index", (e["s"], t.end))

    def pop_to(kinds, stop_at_brace=True):
        for k in range(len(stack) - 1, -1, -1):
            e = stack[k]
            if e["kind"] in kinds:
                for e2 in stack[k + 1:]:
                    unclosed(e2)
                del stack[k:]
                return e
            if stop_at_brace and e["kind"] == "{":
                return None
        return None

    i, n = 0, len(toks)
    while i < n:
        t = toks[i]
        x = t.text
        prev = toks[i - 1].text if i else ""
        parent_script = stack[-1]["script"] if stack else False
        parent_text = stack[-1]["text"] if stack else False
        script = parent_script or prev in ("^", "_")
        if x in ("\\left", "\\right", "\\middle") and i + 1 < n:
            d = toks[i + 1].text
            if x == "\\left":
                stack.append({"kind": "left", "d": d, "s": t.start, "e": toks[i + 1].end,
                              "script": parent_script, "text": parent_text})
            elif x == "\\right" and pop_to({"left"}) is None:
                sink.add("klammer", f"\\right{d} ohne passendes \\left", (t.start, toks[i + 1].end))
            i += 2
            continue
        if x in ("\\begin", "\\end") and i + 1 < n and toks[i + 1].text == "{":
            j = i + 2
            while j < n and toks[j].text != "}":
                j += 1
            name = "".join(tt.text for tt in toks[i + 2:j])
            if x == "\\begin":
                stack.append({"kind": "begin", "d": name, "s": t.start, "e": toks[min(j, n - 1)].end,
                              "script": parent_script, "text": parent_text})
            else:
                e = pop_to({"begin"}, stop_at_brace=False)
                if e is None:
                    sink.add("umgebung", f"\\end{{{name}}} ohne passendes \\begin{{{name}}}", (t.start, t.end))
                elif e["d"] != name:
                    sink.add("umgebung", f"\\begin{{{e['d']}}} wird mit \\end{{{name}}} geschlossen", (e["s"], t.end))
            i = j + 1
            continue
        if x == "{":
            stack.append({"kind": "{", "s": t.start, "e": t.end, "script": script,
                          "text": parent_text or prev in IX.TEXTLIKE})
        elif x == "}":
            if pop_to({"{"}, stop_at_brace=False) is None:
                sink.add("klammer", "Klammer } wird nicht geöffnet", (t.start, t.end))
        elif parent_text:
            pass
        elif x in ("(", "["):
            if script:
                idx.append({"ch": x, "s": t.start, "e": t.end, "count": 0, "first": None})
            else:
                stack.append({"kind": x, "s": t.start, "e": t.end, "script": False, "text": False})
        elif x in (")", "]"):
            if script:
                if idx:
                    close_idx(t)
                else:
                    name = "Antisymmetrisierung" if x == "]" else "Symmetrisierung"
                    sink.add("antisymmetrisierung",
                             f"{name} …{_p(last_letter) if last_letter else ''}{x} wird nicht geöffnet", (t.start, t.end))
            elif pop_to({"(", "["}) is None:
                if idx:
                    close_idx(t)
                else:
                    sink.add("klammer", f"Klammer {x} wird nicht geöffnet", (t.start, t.end))
        elif x == "\\{":
            stack.append({"kind": "\\{", "s": t.start, "e": t.end, "script": False, "text": False})
        elif x == "\\}":
            if pop_to({"\\{"}) is None:
                sink.add("klammer", "Klammer \\} wird nicht geöffnet", (t.start, t.end))
        elif script and IX._is_letter(x):
            last_letter = x
            for e in idx:
                e["count"] += 1
                e["first"] = e["first"] or x
        elif not stack and idx and (x in IX.TERMSEP or x in IX.RELATIONS or x == ","):
            for e in idx:
                idx_unclosed(e)
            idx.clear()
        i += 1
    for e in stack:
        unclosed(e)
    for e in idx:
        idx_unclosed(e)


# ------------------------------------------------------------------ Indizes
class _Eval:
    def __init__(self, ctx: IX.Ctx, excl: set, sink: _Sink):
        self.ctx, self.excl, self.sink = ctx, excl, sink

    def txt(self, term: IX.TermA) -> str:
        return pretty(self.ctx.latex[term.span[0]:term.span[1]])

    def term(self, term: IX.TermA):
        occ: list[tuple[str, bool]] = []
        wild = term.wild
        for it in term.items:
            if isinstance(it, IX.Occ):
                if it.letter not in self.excl:
                    occ.append((it.letter, it.up))
            else:
                f = self.sub(it)
                if f is None:
                    wild = True
                else:
                    occ.extend((L, up != it.flip) for L, up in f)
        cnt: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for L, up in occ:
            cnt[L][0 if up else 1] += 1
        free = []
        for L, (u, d) in cnt.items():
            tot = u + d
            if tot == 1:
                free.append((L, u == 1))
            elif tot == 2:
                if u == 1 or L.rstrip("'") in self.ctx.weak:
                    continue
                where = "oben" if u == 2 else "unten"
                self.sink.add("index_summe", f"Summenindex {_p(L)} steht in {self.txt(term)} zweimal {where}",
                              term.span)
            else:
                word = {3: "dreimal", 4: "viermal"}.get(tot, f"{tot}-mal")
                self.sink.add("index_mehrfach", f"Index {_p(L)} kommt in {self.txt(term)} {word} vor",
                              term.span)
        return None if wild else free

    def terms(self, terms: list[IX.TermA]):
        """Alle Summanden müssen dieselben freien Indizes haben; Rückgabe: deren freie Indizes."""
        ref, ref_t = None, None
        for t in terms:
            f = self.term(t)
            if f is None or t.zero:
                continue
            if ref is None:
                ref, ref_t = f, t
                continue
            la, lb = {L for L, _ in ref}, {L for L, _ in f}
            if la != lb:
                self.sink.add("index_summanden",
                              f"Freie Indizes der Summanden stimmen nicht überein: {self.txt(ref_t)} hat "
                              f"{_fmt(la)}, {self.txt(t)} hat {_fmt(lb)}", t.span)
            else:
                pa, pb = dict(ref), dict(f)
                for L in sorted(la):
                    if pa[L] != pb[L]:
                        self.sink.add("index_position",
                                      f"Index {_p(L)} steht in {self.txt(ref_t)} {'oben' if pa[L] else 'unten'}, "
                                      f"in {self.txt(t)} {'oben' if pb[L] else 'unten'}", t.span)
                        break
        return ref

    def sub(self, sx: IX.SubItem):
        frees = []
        for part in sx.parts:
            f = self.terms(part)
            if f is None and any(not t.zero for t in part):
                return None
            frees.append(f or [])
        if len(frees) > 1:
            if not any(frees):
                return None      # Tupel/Argumentliste ohne Indizes
            return [x for f in frees for x in f]
        return frees[0] if frees else []

    def formula(self, f: IX.Formula):
        ref = None
        for side, zero in zip(f.sides, f.zero):
            free = self.terms(side)
            if zero or free is None:
                continue
            if ref is None:
                ref = free
                continue
            la, lb = {L for L, _ in ref}, {L for L, _ in free}
            span = (side[0].span[0], side[-1].span[1]) if side else None
            if la != lb:
                self.sink.add("index_frei",
                              f"Freie Indizes stimmen nicht überein: links {_fmt(la)}, rechts {_fmt(lb)}", span)
            else:
                pa, pb = dict(ref), dict(free)
                for L in sorted(la):
                    if pa[L] != pb[L]:
                        self.sink.add("index_position",
                                      f"Freier Index {_p(L)} steht links {'oben' if pa[L] else 'unten'}, "
                                      f"rechts {'oben' if pb[L] else 'unten'}", span)
                        break


def _make_ctx(latex, index_letters, label_symbols, coordinate_names) -> IX.Ctx:
    if index_letters is not None:
        letters = set(index_letters)
        sure, weak = letters - IX.WEAK, letters & IX.WEAK
    else:
        sure, weak = IX.LATIN_SURE | IX.GREEK_INDEX, set(IX.WEAK)
    coords = set(coordinate_names) if coordinate_names is not None else set(IX.DEFAULT_COORDS)
    labels = {normalize(x) for x in IX.DEFAULT_LABELS | set(label_symbols or ())}
    return IX.Ctx(sure=sure, weak=weak, coords=coords, labels=labels, latex=latex)


def check_formula(latex: str, *, index_letters: set[str] | None = None, label_symbols: set[str] | None = None,
                  coordinate_names: set[str] | None = None) -> list[Warnung]:
    """Warnungen (deutsch) zu Klammern, Antisymmetrisierung und Indizes einer Formel."""
    sink = _Sink()
    if not latex or not latex.strip():
        return []
    try:
        _check_brackets(latex, sink)
    except Exception:  # pragma: no cover - Prüfung darf nie die Pipeline stören
        pass
    try:
        ctx = _make_ctx(latex, index_letters, label_symbols, coordinate_names)
        formulas = IX.analyze(latex, ctx)
        occs = IX.all_occs(formulas)
        excl = {o.letter for o in occs if o.status == "amb"}
        sure = [o for o in occs if o.letter not in excl]
        if sure and not (all(o.labelish for o in sure) and len({o.letter for o in sure}) == len(sure)):
            ev = _Eval(ctx, excl, sink)
            for f in formulas:
                ev.formula(f)
    except Exception:  # pragma: no cover
        pass
    return sink.items


# ------------------------------------------------------------------ Dokument
_PAIRS = [("\\xi", "\\zeta"), ("\\nu", "v"), ("\\omega", "w"), ("\\alpha", "a"), ("\\partial", "\\delta"),
          ("\\partial", "d"), ("\\delta", "d"), ("\\epsilon", "\\in"), ("\\epsilon", "\\varepsilon"),
          ("\\varepsilon", "\\in"), ("\\kappa", "k"), ("\\phi", "\\varphi"), ("1", "l"), ("1", "I"),
          ("l", "I"), ("\\eta", "n"), ("\\rho", "p"), ("\\chi", "x"), ("\\Sigma", "E"), ("\\tau", "t")]
CONFUSION: dict[str, set[str]] = defaultdict(set)
for _a, _b in _PAIRS:
    CONFUSION[_a].add(_b)
    CONFUSION[_b].add(_a)


def symbol_occurrences(latex: str, sure: set | None = None, weak: set | None = None) -> list[tuple]:
    """(Symbol, Index-Signatur, Skript-Text, Span) für jedes Symbol mit Hoch-/Tiefstellung."""
    sure = sure if sure is not None else IX.LATIN_SURE | IX.GREEK_INDEX
    weak = weak if weak is not None else IX.WEAK
    toks = [t for t in IX.sem_tokens(latex) if t.text not in T.SPACING and t.text not in T.SIZE
            and t.text not in T.DROP]
    match: dict[int, int] = {}
    st: list[int] = []
    for k, t in enumerate(toks):
        if t.text == "{":
            st.append(k)
        elif t.text == "}" and st:
            match[st.pop()] = k
    res = []
    for k, t in enumerate(toks):
        x = t.text
        if not (IX._is_letter(x) or x in IX.TENSOR_CMDS or x == "1"):
            continue
        if k and toks[k - 1].text in ("^", "_"):
            continue
        if k >= 2 and toks[k - 1].text == "{" and (toks[k - 2].text in T.ARGS1 | T.ARGS2 | IX.TEXTLIKE):
            continue
        j, parts = k + 1, []
        while j < len(toks):
            y = toks[j].text
            if y in ("^", "_") and j + 1 < len(toks):
                a = j + 1
                e = match.get(a, a) if toks[a].text == "{" else a
                parts.append((y, [tt.text for tt in toks[a:e + 1] if tt.text not in ("{", "}")]))
                j = e + 1
                continue
            if y == "'":
                j += 1
                continue
            if y == "{" and match.get(j) == j + 1 and j + 2 < len(toks) and toks[j + 2].text in ("^", "_"):
                j += 2
                continue
            break
        if not parts:
            continue
        sig = "".join(op + "".join("•" if (c in sure or c in weak) else c for c in content) for op, content in parts)
        res.append((x, sig, latex[t.end:toks[j - 1].end], (t.start, toks[j - 1].end)))
    return res


def check_document(formulas: list[str], *, glossary: list[str] | None = None, **kw) -> list[list[Warnung]]:
    """Wie :func:`check_formula` je Formel, plus Symbol-Konsistenz über das ganze Dokument."""
    res = [check_formula(f, **kw) for f in formulas]
    occs = [symbol_occurrences(f or "") for f in formulas]
    counts = Counter((b, sig) for oc in occs for b, sig, _s, _sp in oc)
    gl = []
    for g in glossary or []:
        gt = IX.sem_tokens(g)
        if len(gt) >= 2:
            sn = normalize(g[gt[0].end:])
            if sn:
                gl.append((gt[0].text, sn, g))
    gl_set = {(b, s) for b, s, _ in gl}
    for k, oc in enumerate(occs):
        seen = {w.message for w in res[k]}
        for b, sig, stext, span in oc:
            msgs = []
            for partner in sorted(CONFUSION.get(b, ())):
                n_a, n_b = counts[(partner, sig)], counts[(b, sig)]
                if n_a >= 3 and n_b * 3 <= n_a:
                    shown = f"{_p(b)}{pretty(stext)}"
                    other = f"{_p(partner)}{pretty(stext)}"
                    how = "taucht nur hier auf" if n_b == 1 else f"taucht nur {n_b}× auf"
                    msgs.append(("symbol_verwechslung", f"{shown} {how} – sonst steht überall {other}. Verlesen?"))
            if gl:
                sn = normalize(stext)
                if (b, sn) not in gl_set:
                    for gb, gs, graw in gl:
                        if (sn == gs and b != gb and (b.lower() == gb.lower() or b in CONFUSION.get(gb, ()))) or \
                                (b == gb and sn != gs and sn.lower() == gs.lower()):
                            msgs.append(("glossar", f"{_p(b)}{pretty(stext)} weicht vom Glossar ab "
                                                    f"(dort {pretty(graw)}). Verlesen?"))
                            break
            for code, msg in msgs:
                if msg not in seen:
                    seen.add(msg)
                    res[k].append(Warnung(code, msg, span))
    return res
