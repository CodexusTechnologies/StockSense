"""Minimal S-expression reader for KiCad files."""
import re

_TOK = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')


def parse(text):
    stack, cur = [], []
    for t in _TOK.findall(text):
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(t)
    return cur[0]


def dump(x, depth=0):
    if not isinstance(x, list):
        return x
    if all(not isinstance(i, list) for i in x):
        return "(" + " ".join(x) + ")"
    pad = "\n" + "  " * (depth + 1)
    out = "("
    for n, i in enumerate(x):
        out += (pad if isinstance(i, list) else (" " if n else "")) + dump(i, depth + 1)
    return out + ")"


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace(chr(10), '\\n') + '"'


def find(x, key):
    return [i for i in x if isinstance(i, list) and i and i[0] == key]
