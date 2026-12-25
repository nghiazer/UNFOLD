# Security policy

## Supported versions

UNFOLD has no releases. Only the latest commit on `main` is supported.

## Reporting a vulnerability

Please do not open a public issue, pull request or discussion for a security problem.

Report it privately through GitHub: open the **Security** tab of this repository and choose **Report a vulnerability**, or go to <https://github.com/nghiazer/UNFOLD/security/advisories/new>.

Include:

- what an attacker could do, and what they need for it;
- the steps to reproduce, with the command run and its JSON output;
- the commit, operating system and Python version;
- a small file that triggers the problem, if one is needed and you have the right to share it.

Reports are handled on a best-effort basis; no response time is promised.

## Scope

UNFOLD runs on your own computer: Python scripts that read model files, driven by Claude Code. Problems of these kinds are in scope:

- a crafted model, material, texture or buffer file that makes the scripts run code, use up memory or disk, or read or copy files outside the folder of the model;
- a model file or project name that makes the scripts write outside the project folder;
- text from a model file (such as material or file names) that reaches Claude through script output or generated files and is taken as an instruction;
- a way past the permission rules or the `input/` guard hook in [`.claude/`](.claude/) that lets something run or change without the user being asked.

The guard hook ([`.claude/hooks/guard_input.py`](.claude/hooks/guard_input.py)) protects the original files against accidents. It is not a sandbox, and the limits described at the top of that file are already known.

Problems in Claude Code itself or in third-party Python packages should go to their own projects, unless the way UNFOLD uses them causes the problem.
