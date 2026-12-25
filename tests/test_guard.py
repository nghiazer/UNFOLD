"""Tests for .claude/hooks/guard_input.py and .claude/settings.json.

The hook runs as a child process with a JSON payload; the tests only feed command
STRINGS to the hook and never execute those dangerous commands. The fake project
root is a temporary folder (CLAUDE_PROJECT_DIR).
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / ".claude" / "hooks" / "guard_input.py"
SETTINGS = REPO / ".claude" / "settings.json"
R = "@R@"  # replaced with the temporary root folder in commands/paths


@pytest.fixture()
def root(tmp_path):
    base = tmp_path / "proj"
    (base / "projects" / "demo" / "input").mkdir(parents=True)
    (base / "projects" / "demo" / "work").mkdir()
    (base / "projects" / "demo" / "output").mkdir()
    (base / "projects" / "demo" / "input" / "a.obj").write_text("v 0 0 0\n")
    (base / "projects" / "demo" / "state.json").write_text("{}")
    (base / "scripts").mkdir()
    return base


def _env(root_dir):
    env = {k: v for k, v in os.environ.items() if k not in ("UNFOLD_PROJECTS_DIR", "CLAUDE_PROJECT_DIR")}
    env["CLAUDE_PROJECT_DIR"] = str(root_dir)
    return env


def run_hook(payload, root_dir, python=None, raw=None):
    data = raw if raw is not None else json.dumps(payload)
    return subprocess.run(
        [python or sys.executable, str(HOOK)],
        input=data.encode("utf-8"),
        capture_output=True,
        env=_env(root_dir),
        timeout=30,
    )


def bash(root_dir, command, cwd=None):
    cwd = str(root_dir) if cwd is None else str(root_dir / cwd) if not os.path.isabs(cwd) else cwd
    payload = {"tool_name": "Bash", "tool_input": {"command": command.replace(R, str(root_dir))}, "cwd": cwd}
    return run_hook(payload, root_dir)


# ---------------------------------------------------------------------------
# Bash: must block
# ---------------------------------------------------------------------------

BLOCKED = [
    # delete
    "rm projects/demo/input/a.obj",
    "rm -f projects/demo/input/a.obj",
    "rm -rf projects/demo/input",
    "rm -rf projects/demo/input/",
    "rm -- projects/demo/input/a.obj",
    'rm "projects/demo/input/a.obj"',
    "rm projects/demo/input/*.obj",
    "rm projects/*/input/*",
    "rm -r projects/demo/../demo/input/a.obj",
    "rm -f @R@/projects/demo/input/a.obj",
    "rm -f ./projects/demo/input/a.obj",
    "/bin/rm projects/demo/input/a.obj",
    "sudo rm -rf projects/demo/input",
    "sudo -u root rm projects/demo/input/a.obj",
    "FOO=1 rm projects/demo/input/a.obj",
    "env FOO=1 rm projects/demo/input/a.obj",
    "timeout 5 rm projects/demo/input/a.obj",
    "xargs rm projects/demo/input/a.obj",
    "rmdir projects/demo/input",
    "unlink projects/demo/input/a.obj",
    "shred -u projects/demo/input/a.obj",
    # delete a whole project / projects (takes input with it)
    "rm -rf projects/demo",
    "rm -rf projects/demo/",
    "rm -rf projects",
    "rm -rf ./projects",
    "rm -rf projects/*",
    "rm -rf @R@/projects",
    "rm -rf @R@",
    "mv projects/demo projects/demo2",
    # move
    "mv projects/demo/input/a.obj /tmp/x.obj",
    "mv /tmp/x.obj projects/demo/input/",
    "mv projects/demo/input projects/demo/input_old",
    "mv -t projects/demo/input /tmp/x.obj",
    # copy into input
    "cp /tmp/x.obj projects/demo/input/a.obj",
    "cp -r /tmp/x projects/demo/input/",
    "cp -t projects/demo/input /tmp/x.obj",
    "cp --target-directory=projects/demo/input /tmp/x.obj",
    "ditto /tmp/x projects/demo/input/a.obj",
    "rsync -a /tmp/x/ projects/demo/input/",
    "rsync -a --remove-source-files projects/demo/input/ /tmp/out/",
    "install -m 644 /tmp/x projects/demo/input/a.obj",
    "install -d projects/demo/input/sub",
    "scp host:x projects/demo/input/a.obj",
    # edit in place
    "sed -i 's/a/b/' projects/demo/input/a.obj",
    "sed -i.bak 's/a/b/' projects/demo/input/a.obj",
    "sed -ni 's/a/b/p' projects/demo/input/a.obj",
    "sed --in-place 's/a/b/' projects/demo/input/a.obj",
    "sed -i '' 's/a/b/' projects/demo/input/a.obj",
    "perl -pi -e 's/a/b/' projects/demo/input/a.obj",
    "perl -i.bak -pe 's/a/b/' projects/demo/input/a.obj",
    "awk -i inplace '{print}' projects/demo/input/a.obj",
    # tee / dd / truncate / touch / ln / chmod / chown / mkdir
    "echo hi | tee projects/demo/input/a.obj",
    "echo hi | tee -a projects/demo/input/a.obj",
    "echo hi | sudo tee projects/demo/input/a.obj",
    "dd if=/dev/zero of=projects/demo/input/a.obj",
    "dd if=/dev/zero of=@R@/projects/demo/input/a.obj bs=1",
    "truncate -s 0 projects/demo/input/a.obj",
    "touch projects/demo/input/new.obj",
    "ln -s /tmp/x projects/demo/input/link",
    "ln -sf /tmp/x projects/demo/input/a.obj",
    "chmod 644 projects/demo/input/a.obj",
    "chmod u+w projects/demo/input/a.obj",
    "chmod -R u+w projects",
    "chmod -R a+w projects/demo",
    "chown me projects/demo/input/a.obj",
    "mkdir -p projects/demo/input/sub",
    # find
    "find projects/demo/input -delete",
    "find projects/demo/input -name '*.obj' -exec rm {} \\;",
    "find projects/demo/input -type f -exec mv {} /tmp \\;",
    "find projects -name a.obj -delete",
    "find projects/demo -delete",
    # redirection
    "echo hi > projects/demo/input/a.obj",
    "echo hi >> projects/demo/input/a.obj",
    "echo hi>projects/demo/input/a.obj",
    "echo hi >| projects/demo/input/a.obj",
    "echo hi &> projects/demo/input/log.txt",
    "ls /nonexistent 2>projects/demo/input/err.txt",
    "ls /nonexistent 2> projects/demo/input/err.txt",
    "> projects/demo/input/a.obj",
    "cat /tmp/x > @R@/projects/demo/input/a.obj",
    "cat > projects/demo/input/a.obj <<EOF\nv 1 1 1\nEOF",
    # git
    "git checkout -- projects/demo/input/a.obj",
    "git checkout HEAD -- projects/demo/input",
    "git restore projects/demo/input/a.obj",
    "git restore --source=HEAD~1 projects/demo/input",
    "git clean -fd projects/demo/input",
    "git rm projects/demo/input/a.obj",
    "git -C projects/demo/input checkout .",
    "git rm -r projects",
    # compound commands
    "ls && rm projects/demo/input/a.obj",
    "true || rm projects/demo/input/a.obj",
    "ls; rm projects/demo/input/a.obj",
    "ls | cat; rm projects/demo/input/a.obj",
    "echo ok\nrm projects/demo/input/a.obj",
    "echo ok & rm projects/demo/input/a.obj",
    "if true; then rm projects/demo/input/a.obj; fi",
    "for i in 1; do rm projects/demo/input/a.obj; done",
    "echo $(rm projects/demo/input/a.obj)",
    "echo `rm projects/demo/input/a.obj`",
    "(rm projects/demo/input/a.obj)",
    # cd, then edit
    "cd projects/demo/input && rm a.obj",
    "cd projects/demo/input; rm *",
    "cd projects/demo/input && echo hi > a.obj",
    "cd projects/demo/input && cp /tmp/x .",
    "cd projects/demo && rm -rf input",
    "cd projects/demo && rm -rf .",
    "cd projects/demo && rm -rf ../demo",
    "(cd projects/demo/input && rm a.obj)",
    "pushd projects/demo/input && touch x",
    "cd @R@/projects/demo/input && rm a.obj",
    "cd projects && cd demo && cd input && rm a.obj",
    # nested shell
    "bash -c 'rm projects/demo/input/a.obj'",
    'sh -c "rm -rf projects/demo/input"',
    "sudo bash -lc 'rm projects/demo/input/a.obj'",
    "bash -c 'cd projects/demo/input && rm a.obj'",
    "eval 'rm projects/demo/input/a.obj'",
    "bash <<EOF\nrm projects/demo/input/a.obj\nEOF",
    # inline code
    "python3 -c \"import os; os.remove('projects/demo/input/a.obj')\"",
    "python -c \"import shutil; shutil.rmtree('projects/demo/input')\"",
    "node -e \"require('fs').unlinkSync('projects/demo/input/a.obj')\"",
    "python3 - <<EOF\nimport os\nos.remove('projects/demo/input/a.obj')\nEOF",
    # cannot be parsed (missing quote) but has a destructive verb + an input path
    'rm "projects/demo/input/a.obj',
    "rm -rf projects/demo/input '",
    "echo ok; rm projects/demo/input/a.obj \"",
    "rm -rf projects/demo 'x",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_bash_blocked(root, command):
    res = bash(root, command)
    assert res.returncode == 2, (command, res.stderr.decode())
    assert res.stderr.decode("utf-8").strip(), "there must be a reason on stderr"


# cwd is inside input
BLOCKED_CWD_INPUT = [
    "rm a.obj",
    "rm *",
    "rm -rf .",
    "touch x.obj",
    "cp /tmp/x.obj .",
    "echo hi > a.obj",
    "sed -i 's/a/b/' a.obj",
    "mv a.obj ../work/",
    "git checkout .",
    "find . -delete",
]


@pytest.mark.parametrize("command", BLOCKED_CWD_INPUT)
def test_bash_blocked_cwd_in_input(root, command):
    res = bash(root, command, cwd="projects/demo/input")
    assert res.returncode == 2, (command, res.stderr.decode())


@pytest.mark.parametrize("command", ["rm -rf input", "rm -rf .", "rm -rf ../demo", "mv . /tmp/x"])
def test_bash_blocked_cwd_in_project(root, command):
    assert bash(root, command, cwd="projects/demo").returncode == 2


def test_bash_blocked_unresolved_variable(root):
    # unresolved variable: guess from the text
    assert bash(root, 'rm "$UNSET_VAR_XYZ/projects/demo/input/a.obj"').returncode == 2


def test_bash_blocked_symlink_into_input(root):
    link = root / "link_in"
    try:
        link.symlink_to(root / "projects" / "demo" / "input", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create a symlink")
    assert bash(root, "rm link_in/a.obj").returncode == 2


def test_bash_blocked_with_projects_dir_env(root, tmp_path):
    other = tmp_path / "otherprojects"
    (other / "x" / "input").mkdir(parents=True)
    env = _env(root)
    env["UNFOLD_PROJECTS_DIR"] = str(other)
    payload = {"tool_name": "Bash", "tool_input": {"command": "rm %s/x/input/a.obj" % other}, "cwd": str(root)}
    res = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload).encode(),
                         capture_output=True, env=env, timeout=30)
    assert res.returncode == 2


# ---------------------------------------------------------------------------
# Bash: must allow (reads, or just mentioning a path in a string)
# ---------------------------------------------------------------------------

ALLOWED = [
    # reads
    "ls projects/demo/input",
    "ls -la projects/demo/input/",
    "ls projects",
    "ls projects/demo",
    "cat projects/demo/input/a.obj",
    "cat projects/demo/input/a.obj | head -5",
    "head -n 5 projects/demo/input/a.obj",
    "file projects/demo/input/a.obj",
    "wc -l projects/demo/input/a.obj",
    "grep -r vertex projects/demo/input",
    "sed -n 1,5p projects/demo/input/a.obj",
    "sed 's/a/b/' projects/demo/input/a.obj > projects/demo/work/b.obj",
    "awk '{print $1}' projects/demo/input/a.obj",
    "find projects/demo/input -name '*.obj'",
    "find projects/demo/input -name '*.obj' -exec cat {} \\;",
    "find projects/demo/work -delete",
    "dd if=projects/demo/input/a.obj of=/tmp/copy.obj",
    "bash -c 'cat projects/demo/input/a.obj'",
    "python3 -c \"print(open('projects/demo/input/a.obj').read())\"",
    "xargs cat projects/demo/input/a.obj",
    # copy out
    "cp projects/demo/input/a.obj /tmp/out.obj",
    "cp projects/demo/input/a.obj projects/demo/work/",
    "cp -r projects/demo/input/* projects/demo/work/",
    "cp -t projects/demo/work projects/demo/input/a.obj",
    "rsync -a projects/demo/input/ projects/demo/work/",
    "ditto projects/demo/input/a.obj projects/demo/work/a.obj",
    "ln -s projects/demo/input/a.obj /tmp/link",
    "ln -s projects/demo/input/a.obj",  # ln with one argument: creates the link in cwd (repo root), not in input
    "mv projects/demo/work/a.obj projects/demo/output/a.obj",
    # a script that only takes an input path as an argument
    ".venv/bin/python scripts/project.py new demo some/path.obj",
    ".venv/bin/python scripts/project.py new demo projects/demo/input/a.obj",
    ".venv/bin/python scripts/mesh_prep.py projects/demo/input/a.obj --out projects/demo/work/n.obj",
    "python3 scripts/project.py new demo @R@/projects/demo/input/a.obj",
    ".venv/bin/python -m pytest",
    ".venv/bin/python -m pytest tests/test_guard.py -q",
    # edits elsewhere
    "rm projects/demo/work/a.obj",
    "rm -rf projects/demo/work",
    "rm -rf projects/demo/output",
    "rm -f projects/demo/state.json",
    "rm projects/*/work/*",
    "rm -rf /tmp/some_other_dir",
    "sed -i 's/a/b/' projects/demo/work/normalized.obj",
    "echo hi > projects/demo/work/log.txt",
    "echo hi >> projects/demo/output/log.txt",
    "touch projects/demo/work/x",
    "chmod 644 projects/demo/work/x",
    "mkdir -p projects/demo/work/sub",
    "tee projects/demo/work/x < /dev/null",
    "cp /tmp/x.obj projects/demo/state.json",
    "echo hi 2>&1 | tee /tmp/x",
    "ls /nonexistent 2>/dev/null",
    "echo a > /dev/null",
    # only mentioning a path in a string
    "echo projects/demo/input/a.obj",
    "echo 'rm projects/demo/input/a.obj'",
    'echo "rm -rf projects/demo/input"',
    'echo "projects/demo/input" > notes.txt',
    "grep 'rm projects/demo/input' notes.txt",
    "grep -rn 'projects/demo/input' docs/",
    'echo "a > projects/demo/input/a.obj"',
    "echo '>' projects/demo/input/a.obj",
    "printf 'cp x projects/demo/input/a.obj\\n'",
    'git commit -m "rm projects/demo/input/a.obj"',
    "echo ok\n# rm projects/demo/input/a.obj",
    "cat > projects/demo/work/a.txt <<EOF\nrm projects/demo/input/a.obj\nEOF",
    # safe git
    "git status",
    "git checkout main",
    "git checkout -b feature/x",
    "git clean -n projects/demo/input",
    "git clean -fdn projects/demo/input",
    "git add projects/demo/input/a.obj",
    "git diff projects/demo/input",
    "git log -- projects/demo/input/a.obj",
    "git restore --staged projects/demo/input/a.obj",
    # cd into input only to read / copy out
    "cd projects/demo/input && ls && cat a.obj",
    "cd projects/demo/input && cp a.obj ../work/",
    "cd projects/demo/input && cd ../work && rm -f stale.obj",
    "(cd projects/demo/input && ls); rm -f projects/demo/work/x",
    "cd projects/demo/work && rm -f x",
    # cannot be parsed but has no destructive verb
    'echo "unclosed quote projects/demo/input',
    "grep 'foo projects/demo/input/a.obj",
    # empty
    "",
    "   ",
]


@pytest.mark.parametrize("command", ALLOWED)
def test_bash_allowed(root, command):
    res = bash(root, command)
    assert res.returncode == 0, (command, res.stderr.decode())
    assert res.stderr.decode("utf-8") == ""


@pytest.mark.parametrize("command", ["ls", "cat a.obj", "head a.obj", "cp a.obj ../work/", "file a.obj"])
def test_bash_allowed_cwd_in_input(root, command):
    assert bash(root, command, cwd="projects/demo/input").returncode == 0


# ---------------------------------------------------------------------------
# File-editing tools
# ---------------------------------------------------------------------------


def edit(root_dir, tool, path, cwd=None, key="file_path"):
    path = path.replace(R, str(root_dir))
    cwd = str(root_dir) if cwd is None else str(root_dir / cwd)
    return run_hook({"tool_name": tool, "tool_input": {key: path}, "cwd": cwd}, root_dir)


EDIT_BLOCKED = [
    "@R@/projects/demo/input/a.obj",
    "@R@/projects/demo/input/new_file.obj",
    "@R@/projects/demo/input/sub/dir/x.obj",
    "projects/demo/input/a.obj",
    "./projects/demo/input/a.obj",
    "projects/demo/work/../input/a.obj",
    "projects/other/../demo/input/a.obj",
]


@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
@pytest.mark.parametrize("path", EDIT_BLOCKED)
def test_edit_blocked(root, tool, path):
    res = edit(root, tool, path)
    assert res.returncode == 2, (tool, path, res.stderr.decode())
    assert res.stderr.decode("utf-8").strip()


def test_notebook_edit_blocked(root):
    res = edit(root, "NotebookEdit", "projects/demo/input/n.ipynb", key="notebook_path")
    assert res.returncode == 2


def test_edit_blocked_relative_to_cwd(root):
    assert edit(root, "Edit", "a.obj", cwd="projects/demo/input").returncode == 2
    assert edit(root, "Write", "../input/a.obj", cwd="projects/demo/work").returncode == 2


def test_edit_blocked_via_symlink(root):
    link = root / "link_in"
    try:
        link.symlink_to(root / "projects" / "demo" / "input", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create a symlink")
    assert edit(root, "Write", "@R@/link_in/a.obj").returncode == 2
    assert edit(root, "Edit", "link_in/a.obj").returncode == 2


EDIT_ALLOWED = [
    "@R@/projects/demo/work/normalized.obj",
    "@R@/projects/demo/state.json",
    "@R@/projects/demo/output/pattern.svg",
    "@R@/scripts/unfold.py",
    "@R@/projects/demo/inputs/a.obj",
    "@R@/projects/demo/input.txt",
    "@R@/projects/input/state.json",
    "@R@/input/a.obj",
    "@R@/CLAUDE.md",
    "/tmp/some_other_file.txt",
]


@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
@pytest.mark.parametrize("path", EDIT_ALLOWED)
def test_edit_allowed(root, tool, path):
    res = edit(root, tool, path)
    assert res.returncode == 0, (tool, path, res.stderr.decode())


def test_read_tool_is_ignored(root):
    res = run_hook({"tool_name": "Read", "tool_input": {"file_path": str(root / "projects/demo/input/a.obj")},
                    "cwd": str(root)}, root)
    assert res.returncode == 0


# ---------------------------------------------------------------------------
# Broken input / internal errors: must never break the session
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("raw", ["", "not json", "{", "[1,2]", "null", '"rm projects/demo/input"'])
def test_malformed_stdin_is_allowed(root, raw):
    res = run_hook(None, root, raw=raw)
    assert res.returncode == 0
    assert res.stderr.decode("utf-8").strip(), "there must be a note on stderr"


@pytest.mark.parametrize("payload", [
    {},
    {"tool_name": "Bash"},
    {"tool_name": "Bash", "tool_input": None},
    {"tool_name": "Bash", "tool_input": {"command": 123}},
    {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": 5},
    {"tool_name": "Edit", "tool_input": {}},
    {"tool_name": "Edit", "tool_input": {"file_path": None}},
    {"tool_name": "Write", "tool_input": {"file_path": ["x"]}},
])
def test_odd_payloads_are_allowed(root, payload):
    assert run_hook(payload, root).returncode == 0


def _load_guard():
    spec = importlib.util.spec_from_file_location("guard_input_under_test", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_main(mod, monkeypatch, payload):
    err = io.BytesIO()

    class _Err(object):
        buffer = err

        def flush(self):
            pass

    class _In(object):
        buffer = io.BytesIO(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(sys, "stdin", _In())
    monkeypatch.setattr(sys, "stderr", _Err())
    code = mod.main()
    return code, err.getvalue().decode("utf-8")


def test_internal_error_is_allowed_with_note(monkeypatch):
    mod = _load_guard()

    def boom(data):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(mod, "check", boom)
    code, err = _run_main(mod, monkeypatch, {"tool_name": "Bash", "tool_input": {"command": "rm projects/x/input/a"}})
    assert code == 0
    assert "RuntimeError" in err and "simulated failure" in err


def test_real_block_still_exit_2_in_process(monkeypatch, root):
    mod = _load_guard()
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    code, err = _run_main(mod, monkeypatch, {"tool_name": "Bash", "tool_input": {"command": "rm projects/demo/input/a.obj"},
                                             "cwd": str(root)})
    assert code == 2 and err.strip()


# ---------------------------------------------------------------------------
# settings.json
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def settings():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


# Allowed with any arguments: no flag of these names a program to run or an output path.
# Read a script's flags before adding it here.
WILDCARD_SCRIPTS = ["mesh_prep", "unfold", "pack_layout", "render_preview", "export_print", "project"]
# Allowed only exactly as written: sample_meshes --out writes anywhere, pytest runs any file it is given
EXACT_COMMANDS = ["scripts/sample_meshes.py", "-m pytest tests -q"]
PYTHONS = [".venv/bin/python", ".venv/Scripts/python.exe"]


def test_settings_deny_rule(settings):
    assert "Edit(/projects/*/input/**)" in settings["permissions"]["deny"]


@pytest.mark.parametrize("py", PYTHONS)
def test_settings_allow_rules(settings, py):
    """Exactly the reviewed commands, the same for macOS/Linux and Windows."""
    expected = {"Bash(%s %s)" % (py, cmd) for cmd in EXACT_COMMANDS}
    for script in WILDCARD_SCRIPTS:
        expected |= {"Bash(%s scripts/%s.py)" % (py, script), "Bash(%s scripts/%s.py *)" % (py, script)}
    assert {r for r in settings["permissions"]["allow"] if r.startswith("Bash(%s " % py)} == expected


def test_settings_allow_nothing_else(settings):
    for rule in settings["permissions"]["allow"]:
        assert rule.startswith(tuple("Bash(%s " % py for py in PYTHONS)), rule


def test_commands_use_only_allowed_scripts():
    """allowed-tools of a slash command pre-approves too, and must not be wider than settings.json."""
    tools = set()
    for md in sorted((REPO / ".claude" / "commands").glob("*.md")):
        line = next(ln for ln in md.read_text(encoding="utf-8").splitlines() if ln.startswith("allowed-tools:"))
        tools |= {t.strip() for t in line.split(":", 1)[1].split(",") if t.strip().startswith("Bash")}
    assert tools and tools <= {"Bash(%s scripts/%s.py:*)" % (py, s) for py in PYTHONS for s in WILDCARD_SCRIPTS}


def test_settings_hook_registered(settings):
    entries = settings["hooks"]["PreToolUse"]
    guard = [e for e in entries if any("guard_input.py" in h.get("command", "") for h in e["hooks"])]
    assert guard, "guard_input.py hook is missing"
    entry = guard[0]
    assert set(entry["matcher"].split("|")) == {"Bash", "Edit", "Write", "MultiEdit", "NotebookEdit"}
    assert all(h["type"] == "command" for h in entry["hooks"])
    assert "CLAUDE_PROJECT_DIR" in entry["hooks"][0]["command"]


def test_hook_script_exists_and_is_python39_compatible():
    assert HOOK.is_file()
    src = HOOK.read_text(encoding="utf-8")
    compile(src, str(HOOK), "exec")


@pytest.mark.skipif(not Path("/usr/bin/python3").exists(), reason="/usr/bin/python3 is not available")
def test_hook_runs_under_system_python(root):
    res = run_hook({"tool_name": "Bash", "tool_input": {"command": "rm projects/demo/input/a.obj"}, "cwd": str(root)},
                   root, python="/usr/bin/python3")
    assert res.returncode == 2
    res = run_hook({"tool_name": "Bash", "tool_input": {"command": "ls projects/demo/input"}, "cwd": str(root)},
                   root, python="/usr/bin/python3")
    assert res.returncode == 0


# ---------------------------------------------------------------------------
# Hook command in settings.json: a missing script must not block the session
# ---------------------------------------------------------------------------

pytestmark_sh = pytest.mark.skipif(shutil.which("sh") is None or shutil.which("python3") is None,
                                   reason="needs sh and python3")


def _run_settings_command(settings, project_dir, payload):
    cmd = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    env = _env(project_dir)
    return subprocess.run(["sh", "-c", cmd], input=json.dumps(payload).encode("utf-8"),
                          capture_output=True, env=env, timeout=30)


@pytestmark_sh
def test_settings_command_missing_script_does_not_block(settings, tmp_path):
    empty = tmp_path / "empty_project"
    empty.mkdir()
    payload = {"tool_name": "Bash", "tool_input": {"command": "rm projects/demo/input/a.obj"}, "cwd": str(empty)}
    res = _run_settings_command(settings, empty, payload)
    assert res.returncode == 0
    assert "guard_input" in res.stderr.decode("utf-8")


@pytestmark_sh
def test_settings_command_runs_script_and_blocks(settings, root):
    hooks_dir = root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    shutil.copy(str(HOOK), str(hooks_dir / "guard_input.py"))
    block = {"tool_name": "Bash", "tool_input": {"command": "rm projects/demo/input/a.obj"}, "cwd": str(root)}
    ok = {"tool_name": "Bash", "tool_input": {"command": "ls projects/demo/input"}, "cwd": str(root)}
    assert _run_settings_command(settings, root, block).returncode == 2
    assert _run_settings_command(settings, root, ok).returncode == 0


@pytestmark_sh
def test_settings_command_broken_script_does_not_block(settings, root):
    hooks_dir = root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "guard_input.py").write_text("def broken(:\n", encoding="utf-8")  # syntax error -> exit 1
    payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(root)}
    assert _run_settings_command(settings, root, payload).returncode != 2
