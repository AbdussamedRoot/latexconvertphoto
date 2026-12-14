"""Natürliches LaTeX einer Seite ↔ Blöcke in Lesereihenfolge (Ground-Truth-Format)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .tokenize import tokenize


@dataclass
class Block:
    kind: str                 # 'text' | 'formel' | 'skizze'
    latex: str
    boxed: bool = False
    group: str | None = None


_SKETCH = "\x00SKIZZE\x00"
_ENVS = "equation|align|gather|multline|eqnarray|flalign|alignat|displaymath"
_OPEN = re.compile(r"\\\[|\$\$|\\begin\{(" + _ENVS + r")(\*?)\}|" + re.escape(_SKETCH))
_MULTI = {"align", "gather", "multline", "eqnarray", "flalign", "alignat"}
_INNER_MULTI = {"aligned", "gathered", "split", "alignedat", "multlined"}
_LAYOUT_LINE = re.compile(
    r"^(\\(noindent|newpage|clearpage|medskip|bigskip|smallskip|par|maketitle|centering|"
    r"vfill|hfill|linebreak|pagebreak)\b|\\vspace\*?\{[^}]*\}|\\\\(\[[^\]]*\])?|\s)*$")
_DROP_CMDS = re.compile(r"\\(label|tag\*?)\{[^{}]*\}|\\nonumber\b|\\notag\b")
_DIM_START = re.compile(r"^\s*\[\s*-?[\d.]+\s*[a-z]{2}\s*\]")


def _comment_pos(line: str) -> int:
    for m in re.finditer("%", line):
        k, bs = m.start() - 1, 0
        while k >= 0 and line[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            return m.start()
    return -1


def _odd_backslashes_before(s: str, pos: int) -> bool:
    k, bs = pos - 1, 0
    while k >= 0 and s[k] == "\\":
        bs += 1
        k -= 1
    return bs % 2 == 1


def _match_brace(s: str, i: int) -> int:
    depth = 0
    j = i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return -1


def _unbox(s: str) -> tuple[str, bool]:
    boxed = False
    while True:
        k = s.find("\\boxed")
        if k < 0:
            return s, boxed
        j = k + len("\\boxed")
        while j < len(s) and s[j].isspace():
            j += 1
        e = _match_brace(s, j) if j < len(s) and s[j] == "{" else -1
        if e < 0:
            return s, boxed
        s = s[:k] + s[j + 1:e] + s[e + 1:]
        boxed = True


def _split_lines(content: str) -> list[str]:
    """An ``\\\\`` auf oberster Ebene trennen und ``&`` dort entfernen (nicht in pmatrix/cases)."""
    toks = tokenize(content)
    depth = env = 0
    lines: list[str] = []
    pos = 0
    buf: list[str] = []
    for t in toks:
        if t.text == "{":
            depth += 1
        elif t.text == "}":
            depth -= 1
        elif t.text == "\\begin":
            env += 1
        elif t.text == "\\end":
            env -= 1
        elif depth == 0 and env == 0 and t.text in ("\\\\", "&"):
            buf.append(content[pos:t.start])
            pos = t.end
            if t.text == "\\\\":
                lines.append("".join(buf))
                buf = []
    buf.append(content[pos:])
    lines.append("".join(buf))
    out = []
    for ln in lines:
        ln = _DIM_START.sub("", ln).strip()
        if ln:
            out.append(ln)
    return out


def _inner_multi(content: str) -> str | None:
    m = re.match(r"^\s*\\begin\{(" + "|".join(_INNER_MULTI) + r")\}(\{[^}]*\})?(.*)\\end\{\1\}\s*$",
                 content, re.S)
    return m.group(3) if m else None


def _formula_blocks(content: str, multi: bool, counter: list[int]) -> list[Block]:
    content = _DROP_CMDS.sub("", content).strip()
    inner = _inner_multi(content)
    if inner is not None:
        content, multi = inner, True
    lines = _split_lines(content) if (multi or "\\\\" in content) else [content.strip()]
    lines = [ln for ln in lines if ln]
    group = None
    if len(lines) > 1:
        counter[0] += 1
        group = f"g{counter[0]}"
    out = []
    for ln in lines:
        body, boxed = _unbox(ln)
        out.append(Block("formel", body.strip(), boxed, group))
    return out


def _text_blocks(chunk: str) -> list[Block]:
    out = []
    for line in chunk.split("\n"):
        line = line.strip()
        if not line or _LAYOUT_LINE.match(line):
            continue
        line = re.sub(r"\\\\(\[[^\]]*\])?\s*$", "", line).strip()
        if line:
            out.append(Block("text", " ".join(line.split())))
    return out


def parse_page_tex(tex: str) -> list[Block]:
    """Natürliches LaTeX einer Seite → Blöcke in Lesereihenfolge."""
    s = tex.replace("\r\n", "\n").replace("\r", "\n")
    b = s.find("\\begin{document}")
    if b >= 0:
        s = s[b + len("\\begin{document}"):]
        e = s.find("\\end{document}")
        if e >= 0:
            s = s[:e]
    lines = []
    for line in s.split("\n"):
        cut = _comment_pos(line)
        if cut >= 0:
            if line[cut + 1:].strip().upper().startswith("SKIZZE"):
                lines.extend([line[:cut], _SKETCH])
                continue
            line = line[:cut]
        lines.append(line)
    s = "\n".join(lines)
    blocks: list[Block] = []
    counter = [0]
    i = 0
    while i < len(s):
        m = _OPEN.search(s, i)
        while m and m.group(0) == "\\[" and _odd_backslashes_before(s, m.start()):
            m = _OPEN.search(s, m.start() + 1)
        if not m:
            blocks.extend(_text_blocks(s[i:]))
            break
        blocks.extend(_text_blocks(s[i:m.start()]))
        tok = m.group(0)
        if tok == _SKETCH:
            blocks.append(Block("skizze", ""))
            i = m.end()
            continue
        if tok == "\\[":
            close, multi = "\\]", False
        elif tok == "$$":
            close, multi = "$$", False
        else:
            env = m.group(1) + m.group(2)
            close, multi = "\\end{" + env + "}", m.group(1) in _MULTI
        j = s.find(close, m.end())
        if j < 0:
            j = len(s)
        content = s[m.end():j]
        if m.group(1) == "alignat":
            content = re.sub(r"^\s*\{\d+\}", "", content)
        blocks.extend(_formula_blocks(content, multi, counter))
        i = j + len(close)
    return blocks


def blocks_to_tex(blocks: list[Block]) -> str:
    """Umkehrung von :func:`parse_page_tex` (gleiches Format)."""
    out: list[str] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind == "skizze":
            out.append("% SKIZZE")
        elif b.kind == "text":
            out.append(b.latex)
        elif b.group:
            j = i
            lines = []
            while j < len(blocks) and blocks[j].kind == "formel" and blocks[j].group == b.group:
                x = blocks[j]
                lines.append(f"\\boxed{{{x.latex}}}" if x.boxed else x.latex)
                j += 1
            out.append("\\begin{gather*}\n" + " \\\\\n".join(lines) + "\n\\end{gather*}")
            i = j
            continue
        else:
            out.append("\\[\n" + (f"\\boxed{{{b.latex}}}" if b.boxed else b.latex) + "\n\\]")
        i += 1
    return "\n\n".join(out) + ("\n" if out else "")
