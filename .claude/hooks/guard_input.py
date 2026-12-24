#!/usr/bin/env python3
"""PreToolUse hook: protect original files in projects/<name>/input/.

NOTE: this is a guard against accidents, NOT a sandbox. It reads Bash commands with
a simple tokenizer and can be bypassed (shell variables, scripts that generate commands,
`for f in ...; do rm "$f"`, `ls input | xargs rm`, python/node writing files from code...).
The goal is to stop common mistakes, not to stop someone doing it on purpose.

Protocol: read the hook JSON from stdin (tool_name, tool_input, cwd).
  - exit 2 + a short reason (English) on stderr  -> block
  - exit 0, silent                               -> allow
  - broken JSON / internal error                 -> exit 0 with a note on stderr
    (so a bug never breaks the whole session; exit 2 is reserved for real blocks)

Standard library only, Python 3.9 compatible (it runs before .venv exists).
The project root comes from $CLAUDE_PROJECT_DIR, defaulting to the parent of .claude/.
$UNFOLD_PROJECTS_DIR (if set) is treated as an additional projects folder.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import sys

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

# ----------------------------------------------------------------------------
# Path classification
# ----------------------------------------------------------------------------

_GLOB_CHARS = "*?["


def _split(path):
    return [p for p in re.split(r"[\\/]+", path.lower()) if p not in ("", ".")]


def _match(pat, comp):
    """Does pat (may contain a glob) match the path component comp (already lowercased)?"""
    if pat == comp:
        return True
    if any(ch in pat for ch in _GLOB_CHARS):
        return fnmatch.fnmatchcase(comp, pat)
    return False


class Ctx(object):
    def __init__(self, root):
        self.root = os.path.normpath(root)
        dirs = set()
        for base in {self.root, os.path.realpath(self.root)}:
            dirs.add(os.path.join(base, "projects"))
        extra = os.environ.get("UNFOLD_PROJECTS_DIR")
        if extra:
            dirs.add(os.path.normpath(os.path.abspath(extra)))
            dirs.add(os.path.realpath(extra))
        self.dirs = [_split(d) for d in sorted(dirs)]


def classify_abs(abs_path, ctx):
    """'input' if inside projects/<x>/input (or it is that folder),
    'ancestor' if it is projects, projects/<x> or a parent of those,
    None if unrelated. Both the raw and the symlink-resolved forms are checked."""
    result = None
    for cand in {os.path.normpath(abs_path), os.path.realpath(abs_path)}:
        pparts = _split(cand)
        for dparts in ctx.dirs:
            n = len(dparts)
            if len(pparts) < n:
                # p is a parent of projects/ (e.g. the repo root, "/")
                if all(_match(pparts[i], dparts[i]) for i in range(len(pparts))):
                    result = result or "ancestor"
                continue
            if not all(_match(pparts[i], dparts[i]) for i in range(n)):
                continue
            rest = pparts[n:]
            if len(rest) <= 1:
                result = result or "ancestor"
            elif _match(rest[1], "input"):
                return "input"
    return result


_VAR_RE = re.compile(r"\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)")


def expand(word, cwd, ctx):
    w = word
    if w == "~" or w.startswith("~/"):
        w = os.path.expanduser(w)

    def sub(m):
        name = m.group(1) or m.group(2)
        if name == "CLAUDE_PROJECT_DIR":
            return os.environ.get(name) or ctx.root
        if name == "PWD":
            return cwd
        return os.environ.get(name, m.group(0))

    return _VAR_RE.sub(sub, w)


def classify(word, cwd, ctx):
    w = expand(word, cwd, ctx)
    if not w:
        return None
    if "$" in w or "`" in w:  # unresolved variable: guess from the text
        if re.search(r"projects/[^/]*/input(/|$)", w, re.I):
            return "input"
        return None
    path = w if os.path.isabs(w) else os.path.join(cwd, w)
    return classify_abs(os.path.normpath(path), ctx)


def resolve(word, cwd, ctx):
    w = expand(word, cwd, ctx)
    path = w if os.path.isabs(w) else os.path.join(cwd, w)
    return os.path.normpath(path)


# ----------------------------------------------------------------------------
# Shell command splitting (good enough, quote-aware)
# ----------------------------------------------------------------------------


class ParseError(Exception):
    pass


def _read_subst(s, i):
    """s[i] is right after the '(' of $( or <( ; returns (content, position after ')')."""
    depth = 1
    j = i
    n = len(s)
    while j < n:
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "'":
            k = s.find("'", j + 1)
            if k < 0:
                raise ParseError("quote")
            j = k + 1
            continue
        if c == '"':
            j += 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            j += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return s[i:j], j + 1
        j += 1
    raise ParseError("subst")


def lex(s):
    """-> (tokens, subs). tokens: ('word', text) | ('sep', op) | ('open',) |
    ('close',) | ['redir', op, heredoc_body]. subs: contents of $(...) / `...`."""
    toks = []
    subs = []
    buf = []
    st = {"has": False, "quoted": False, "expect_delim": None}
    pending = []  # heredocs waiting for their body: (delim, strip_tabs, index)
    n = len(s)
    i = 0

    def flush():
        if not st["has"]:
            return
        text = "".join(buf)
        del buf[:]
        if st["expect_delim"] is not None:
            pending.append((text, st["expect_delim"], len(toks) - 1))
            st["expect_delim"] = None
        toks.append(("word", text))
        st["has"] = False
        st["quoted"] = False

    while i < n:
        c = s[i]
        if c == "\\":
            if i + 1 < n:
                if s[i + 1] == "\n":
                    i += 2
                    continue
                buf.append(s[i + 1])
                st["has"] = True
                st["quoted"] = True
                i += 2
            else:
                buf.append("\\")
                st["has"] = True
                i += 1
        elif c == "'":
            k = s.find("'", i + 1)
            if k < 0:
                raise ParseError("quote")
            buf.append(s[i + 1:k])
            st["has"] = st["quoted"] = True
            i = k + 1
        elif c == '"':
            i += 1
            st["has"] = st["quoted"] = True
            while True:
                if i >= n:
                    raise ParseError("quote")
                d = s[i]
                if d == '"':
                    i += 1
                    break
                if d == "\\" and i + 1 < n:
                    if s[i + 1] in '"\\$`\n':
                        if s[i + 1] != "\n":
                            buf.append(s[i + 1])
                    else:
                        buf.append("\\" + s[i + 1])
                    i += 2
                elif d == "$" and i + 1 < n and s[i + 1] == "(":
                    inner, i = _read_subst(s, i + 2)
                    subs.append(inner)
                    buf.append("$(...)")
                elif d == "`":
                    k = s.find("`", i + 1)
                    if k < 0:
                        raise ParseError("backtick")
                    subs.append(s[i + 1:k])
                    buf.append("`...`")
                    i = k + 1
                else:
                    buf.append(d)
                    i += 1
        elif c == "$" and i + 1 < n and s[i + 1] == "(":
            inner, i = _read_subst(s, i + 2)
            subs.append(inner)
            buf.append("$(...)")
            st["has"] = True
        elif c == "`":
            k = s.find("`", i + 1)
            if k < 0:
                raise ParseError("backtick")
            subs.append(s[i + 1:k])
            buf.append("`...`")
            st["has"] = True
            i = k + 1
        elif c in " \t":
            flush()
            i += 1
        elif c == "\n":
            flush()
            toks.append(("sep", "\n"))
            i += 1
            while pending:  # read the heredoc body
                delim, strip, idx = pending.pop(0)
                body = []
                while i < n:
                    k = s.find("\n", i)
                    line = s[i:] if k < 0 else s[i:k]
                    i = n if k < 0 else k + 1
                    cmp_line = line.lstrip("\t") if strip else line
                    if cmp_line == delim:
                        break
                    body.append(line)
                toks[idx][2] = "\n".join(body)
        elif c == "#" and not st["has"]:
            k = s.find("\n", i)
            i = n if k < 0 else k
        elif c == "(" or c == ")":
            flush()
            toks.append(("open",) if c == "(" else ("close",))
            i += 1
        elif c in "<>" and i + 1 < n and s[i + 1] == "(":
            flush()
            inner, i = _read_subst(s, i + 2)
            subs.append(inner)
            toks.append(("word", "(procsub)"))
        elif c in ";|" or (c == "&" and not s.startswith("&>", i)):
            flush()
            two = s[i:i + 2]
            if two in ("&&", "||", "|&", ";;"):
                toks.append(("sep", two))
                i += 2
            else:
                toks.append(("sep", c))
                i += 1
        elif c in "<>&":
            # redirection; "2>" may be glued to the fd number before it
            if st["has"] and not st["quoted"] and "".join(buf).isdigit():
                del buf[:]
                st["has"] = False
            else:
                flush()
            if c == "&":  # &> or &>>
                op = "&>>" if s.startswith("&>>", i) else "&>"
            elif c == ">":
                op = next(o for o in (">>", ">|", ">&", ">") if s.startswith(o, i))
            else:
                op = next(o for o in ("<<<", "<<-", "<<", "<&", "<>", "<") if s.startswith(o, i))
            i += len(op)
            toks.append(["redir", op, None])
            if op in ("<<", "<<-"):
                st["expect_delim"] = op == "<<-"
        else:
            buf.append(c)
            st["has"] = True
            i += 1
    flush()
    return toks, subs


_WRITE_REDIRS = (">", ">>", ">|", "&>", "&>>", "<>")


def build(toks):
    """-> list of ('cmd', {'words','writes','heredocs'}) | ('open',) | ('close',)."""
    items = []
    cur = {"words": [], "writes": [], "heredocs": []}
    pend = None

    def end():
        if cur["words"] or cur["writes"] or cur["heredocs"]:
            items.append(("cmd", dict(cur)))
        cur.update(words=[], writes=[], heredocs=[])

    for t in toks:
        kind = t[0]
        if kind == "word":
            if pend is not None:
                op = pend
                pend = None
                if op in _WRITE_REDIRS or (op == ">&" and not re.match(r"^(\d+|-)$", t[1])):
                    cur["writes"].append(t[1])
            else:
                cur["words"].append(t[1])
        elif kind == "redir":
            pend = t[1]
            if t[1] in ("<<", "<<-") and t[2] is not None:
                cur["heredocs"].append(t[2])
        elif kind == "sep":
            pend = None
            end()
        else:  # open / close
            pend = None
            end()
            items.append((kind,))
    end()
    return items


# ----------------------------------------------------------------------------
# Per-command analysis
# ----------------------------------------------------------------------------

ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "{", "}", "!", "coproc"}
WRAPPERS = KEYWORDS | {
    "command", "builtin", "exec", "nohup", "setsid", "caffeinate", "unbuffer",
    "time", "nice", "ionice", "stdbuf", "timeout", "env", "sudo", "doas", "xargs",
}
WRAPPER_ARG_OPTS = {
    "sudo": {"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U", "-D", "-R", "-T"},
    "doas": {"-u", "-C"},
    "env": {"-u", "-C", "-S"},
    "nice": {"-n"},
    "ionice": {"-c", "-n", "-p"},
    "stdbuf": {"-i", "-o", "-e"},
    "timeout": {"-s", "-k"},
    "xargs": {"-I", "-n", "-P", "-d", "-L", "-s", "-E", "-a", "-J", "-R", "-S"},
    "time": {"-f", "-o"},
}

REMOVERS = {"rm", "rmdir", "unlink", "shred", "srm", "trash", "trash-put"}
WRITERS = {"touch", "truncate", "tee", "mkdir", "chmod", "chown", "chgrp",
           "chflags", "setfacl", "mkfifo", "mknod", "sponge"}
RECURSIVE_ATTR = {"chmod", "chown", "chgrp", "chflags"}
DEST_ONLY = {"cp", "install", "ditto", "rsync", "scp", "ln"}
FIND_EXEC_BAD = REMOVERS | WRITERS | {"mv", "cp", "sed", "perl", "dd", "ln",
                                      "install", "rsync", "ditto"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
INTERP_FLAGS = {"python": "-c", "node": "-e", "nodejs": "-e", "ruby": "-e",
                "perl": "-e", "php": "-r", "deno": "eval", "bun": "-e"}
CODE_BAD_RE = re.compile(
    r"remove|unlink|rmtree|rmdir|rename|os\.replace|write|chmod|truncate|"
    r"shutil\.(move|copy)|\.touch|os\.system|subprocess|popen|"
    r"open\([^)]*,\s*['\"][wax+]|\bmv\b|\brm\b|\bcp\b|>\s*['\"]?projects",
    re.I)

MSG = ("BLOCKED: command '{what}' would modify or delete an original file in projects/<name>/input/ "
       "(originals are read-only). Read it, or copy it to work/ or output/ and edit the copy there.")


def _blocked(what):
    return MSG.format(what=what)


def _basename_verb(w):
    b = re.split(r"[\\/]", w)[-1].lower()
    if b.endswith(".exe"):
        b = b[:-4]
    return b


def unwrap(words):
    while words:
        if ASSIGN_RE.match(words[0]):
            words = words[1:]
            continue
        w0 = _basename_verb(words[0])
        if w0 not in WRAPPERS:
            break
        if w0 in KEYWORDS:
            words = words[1:]
            continue
        argopts = WRAPPER_ARG_OPTS.get(w0, set())
        i = 1
        while i < len(words):
            a = words[i]
            if a == "--":
                i += 1
                break
            if w0 in ("env", "sudo", "doas") and ASSIGN_RE.match(a):
                i += 1
                continue
            if a.startswith("-") and len(a) > 1:
                i += 2 if a in argopts else 1
                continue
            break
        if w0 == "timeout" and i < len(words):
            i += 1  # duration
        words = words[i:]
    return words


def split_args(args):
    opts, pos = [], []
    done = False
    for a in args:
        if not done and a == "--":
            done = True
        elif not done and a.startswith("-") and len(a) > 1:
            opts.append(a)
        else:
            pos.append(a)
    return opts, pos


def _short_opt_has(opts, letters):
    for o in opts:
        if o.startswith("--"):
            continue
        if any(ch in o[1:] for ch in letters):
            return True
    return False


def _any(words, cwd, ctx, kinds):
    return any(classify(w, cwd, ctx) in kinds for w in words)


def _dest_of(args, cwd, ctx):
    """Destination of cp/mv/install...: -t DIR / --target-directory=DIR or the last argument."""
    for idx, a in enumerate(args):
        if a == "-t" and idx + 1 < len(args):
            return args[idx + 1], args[:idx] + args[idx + 2:]
        if a.startswith("--target-directory="):
            return a.split("=", 1)[1], args[:idx] + args[idx + 1:]
    _, pos = split_args(args)
    if not pos:
        return None, []
    return pos[-1], pos[:-1]


def _code_hit(code):
    low = code.lower()
    return "projects" in low and "input" in low and bool(CODE_BAD_RE.search(code))


def check_find(args, cwd, ctx):
    roots = []
    for a in args:
        if a.startswith("-") or a in ("(", "!", ")"):
            break
        roots.append(a)
    bad = False
    what = "find"
    for idx, a in enumerate(args):
        if a == "-delete":
            bad, what = True, "find -delete"
        elif a in ("-exec", "-execdir", "-ok", "-okdir") and idx + 1 < len(args):
            if _basename_verb(args[idx + 1]) in FIND_EXEC_BAD:
                bad, what = True, "find -exec " + args[idx + 1]
        elif a in ("-fprint", "-fprint0", "-fls", "-fprintf") and idx + 1 < len(args):
            if classify(args[idx + 1], cwd, ctx) == "input":
                return _blocked("find " + a)
    if not bad:
        return None
    if not roots:
        roots = ["."]
    if _any(roots, cwd, ctx, ("input", "ancestor")):
        return _blocked(what)
    return None


def check_git(args, cwd, ctx):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            cwd = resolve(args[i + 1], cwd, ctx)
            i += 2
        elif args[i] in ("-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        else:
            i += 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    if sub not in ("checkout", "restore", "clean", "rm", "mv"):
        return None
    opts, pos = split_args(rest)
    if sub == "clean" and ("--dry-run" in opts or _short_opt_has(opts, "n")):
        return None
    if sub == "restore" and "--staged" in opts and "--worktree" not in opts:
        return None
    if _any(pos, cwd, ctx, ("input", "ancestor")):
        return _blocked("git " + sub)
    if classify(".", cwd, ctx) == "input":
        return _blocked("git " + sub)
    return None


def check_cmd(cmd, cwd, ctx, depth):
    """-> (block reason or None, new cwd)."""
    for target in cmd["writes"]:
        if classify(target, cwd, ctx) == "input":
            return _blocked("overwrite/redirect (>) into input"), cwd
    words = unwrap(list(cmd["words"]))
    if not words:
        return None, cwd
    verb = _basename_verb(words[0])
    args = words[1:]
    opts, pos = split_args(args)

    if verb in ("cd", "pushd"):
        if pos:
            if pos[0] != "-":
                return None, resolve(pos[0], cwd, ctx)
        else:
            return None, os.path.expanduser("~")
        return None, cwd

    if verb in REMOVERS:
        if _any(pos, cwd, ctx, ("input", "ancestor")):
            return _blocked(verb), cwd
    elif verb in WRITERS:
        kinds = ("input", "ancestor") if (
            verb in RECURSIVE_ATTR and (_short_opt_has(opts, "R") or "--recursive" in opts)
        ) else ("input",)
        if _any(pos, cwd, ctx, kinds):
            return _blocked(verb), cwd
    elif verb == "mv":
        dest, srcs = _dest_of(args, cwd, ctx)
        if _any(srcs, cwd, ctx, ("input", "ancestor")) or (
                dest is not None and classify(dest, cwd, ctx) == "input"):
            return _blocked("mv"), cwd
    elif verb in DEST_ONLY:
        if verb == "rsync" and "--remove-source-files" in opts and _any(pos, cwd, ctx, ("input",)):
            return _blocked("rsync --remove-source-files"), cwd
        if verb == "install" and _short_opt_has(opts, "d") and _any(pos, cwd, ctx, ("input",)):
            return _blocked("install -d"), cwd
        dest, rest = _dest_of(args, cwd, ctx)
        if verb == "ln" and dest is not None and not rest and not any(a == "-t" for a in args):
            dest = "."  # ln TARGET: creates the link in the current directory
        if dest is not None and classify(dest, cwd, ctx) == "input":
            return _blocked(verb), cwd
    elif verb in ("sed", "gsed"):
        inplace = "--in-place" in opts or any(
            re.match(r"^-[A-Za-z]*i", o) for o in opts if not o.startswith("--")
            ) or any(o.startswith("--in-place=") for o in opts)
        if inplace and _any(pos, cwd, ctx, ("input",)):
            return _blocked("sed -i"), cwd
    elif verb in ("awk", "gawk"):
        if "inplace" in args and _any(pos, cwd, ctx, ("input",)):
            return _blocked("awk -i inplace"), cwd
    elif verb == "dd":
        for a in args:
            if a.startswith("of=") and classify(a[3:], cwd, ctx) == "input":
                return _blocked("dd of="), cwd
    elif verb == "find":
        r = check_find(args, cwd, ctx)
        if r:
            return r, cwd
    elif verb == "git":
        r = check_git(args, cwd, ctx)
        if r:
            return r, cwd
    elif verb in SHELLS:
        code = None
        for idx, a in enumerate(args):
            if a.startswith("-") and not a.startswith("--") and "c" in a[1:] and idx + 1 < len(args):
                code = args[idx + 1]
                break
        codes = [code] if code is not None else (cmd["heredocs"] if not pos else [])
        for c in codes:
            r = analyze(c, cwd, ctx, depth + 1)
            if r:
                return r, cwd
    elif verb == "eval":
        r = analyze(" ".join(args), cwd, ctx, depth + 1)
        if r:
            return r, cwd

    base = re.sub(r"[0-9.]+$", "", verb)
    if base in INTERP_FLAGS:
        flag = INTERP_FLAGS[base]
        codes = []
        for idx, a in enumerate(args):
            if (a == flag or a == "--eval") and idx + 1 < len(args):
                codes.append(args[idx + 1])
        if not codes and (not pos or pos == ["-"]):
            codes = list(cmd["heredocs"])
        if base in ("perl", "ruby") and any(re.match(r"^-[A-Za-z0-9]*i", o) for o in opts if not o.startswith("--")):
            if _any(pos, cwd, ctx, ("input",)):
                return _blocked(base + " -i"), cwd
        for c in codes:
            if _code_hit(c):
                return _blocked(base + " (code writes/deletes files)"), cwd
    return None, cwd


_FALLBACK_PATH = re.compile(r"projects/[^/\s'\"]*/input|projects/\*\*?/?(\s|$|['\"])", re.I)
_FALLBACK_VERB = re.compile(
    r"\b(rm|mv|cp|dd|tee|touch|truncate|ln|chmod|chown|sed|perl|install|rsync|ditto|"
    r"find|shred|unlink|rmdir|git)\b|>")
_FALLBACK_RM_DIR = re.compile(
    r"\b(rm|mv|rmdir|shred|unlink)\b[^;&|\n]*\bprojects(/[^/\s'\"]+)?/?(\s|$|['\"])")


def fallback(command):
    """The command could not be split (e.g. a missing quote): block only when an input
    path sits next to a destructive verb."""
    if _FALLBACK_RM_DIR.search(command):
        return _blocked("command could not be parsed")
    if _FALLBACK_PATH.search(command) and _FALLBACK_VERB.search(command):
        return _blocked("command could not be parsed")
    return None


def analyze(command, cwd, ctx, depth=0):
    if depth > 4 or not command or not command.strip():
        return None
    try:
        toks, subs = lex(command)
        items = build(toks)
    except ParseError:
        return fallback(command)
    for sub in subs:
        r = analyze(sub, cwd, ctx, depth + 1)
        if r:
            return r
    stack = []
    for item in items:
        if item[0] == "open":
            stack.append(cwd)
        elif item[0] == "close":
            if stack:
                cwd = stack.pop()
        else:
            r, cwd = check_cmd(item[1], cwd, ctx, depth)
            if r:
                return r
    return None


# ----------------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------------


def project_root():
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return env
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def check(data):
    tool = data.get("tool_name")
    ti = data.get("tool_input")
    if tool not in ("Bash",) + EDIT_TOOLS or not isinstance(ti, dict):
        return None
    cwd = data.get("cwd") or os.getcwd()
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    ctx = Ctx(project_root())
    if tool == "Bash":
        cmd = ti.get("command")
        if not isinstance(cmd, str):
            return None
        return analyze(cmd, os.path.normpath(cwd), ctx)
    path = ti.get("file_path") or ti.get("notebook_path")
    if not isinstance(path, str) or not path:
        return None
    full = path if os.path.isabs(path) else os.path.join(cwd, path)
    if classify_abs(os.path.normpath(full), ctx) == "input":
        return ("BLOCKED: do not modify original files in projects/<name>/input/ "
                "(read-only). Work on the copy in work/ or output/ instead.")
    return None


def _err(msg):
    sys.stderr.buffer.write((msg + "\n").encode("utf-8"))
    sys.stderr.flush()


def main():
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        data = json.loads(raw)
    except ValueError:
        _err("guard_input: stdin is not valid JSON, ignored (allowed).")
        return 0
    if not isinstance(data, dict):
        _err("guard_input: JSON has the wrong shape, ignored (allowed).")
        return 0
    try:
        reason = check(data)
    except Exception as exc:  # never let an internal error break the session
        _err("guard_input: internal error (%s: %s), ignored (allowed)." % (type(exc).__name__, exc))
        return 0
    if reason:
        _err(reason)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
