"""Pipeline fixtures for the acceptance tests (contract: docs/CONTRACT.md).

Stages are lazy and cached per mesh, so each mesh goes through the pipeline
once and a missing/broken later stage only fails the tests that need it.
"""
from __future__ import annotations

import hashlib
import importlib
import itertools
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import common  # noqa: E402
import sample_meshes  # noqa: E402

# name -> height in mm. Small heights give multi-face nets; "house_big" is the
# default height, where the page size forces extra cuts.
CASES = {
    "cube": 40.0, "tetrahedron": 60.0, "house": 60.0, "l_shape": 60.0,
    "house_big": 150.0, "icosphere": 80.0, "torus": 40.0,
    # thin slab whose big faces sit just below / at / above what one A4 page holds
    "slab_49": 4.9, "slab_50": 5.0, "slab_51": 5.1,
    "ring": 35.0,
    # sliver faces at the poles: "uvsphere" at a height where its shortest edge is
    # 5 mm (computed below, realistic paper size), "uvsphere40" with ~2 mm pole edges
    "uvsphere": None,
    "uvsphere40": 40.0,
}
MIN_SEAM_MM = 5.0


# Slow meshes: driven through the CLI in the background while the light tests run.
STRESS = ("icosphere", "torus")


def pytest_collection_modifyitems(items):
    """Stress-mesh tests last (stable), so waiting for those meshes overlaps with the rest."""
    items.sort(key=lambda item: any(f"[{case}]" in item.nodeid for case in STRESS))


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_mesh(case: str):
    import trimesh

    if case == "icosphere":
        m = trimesh.creation.icosphere(subdivisions=2)
        return np.array(m.vertices), np.array(m.faces)
    if case == "torus":
        m = trimesh.creation.torus(major_radius=1.0, minor_radius=0.4, major_sections=16, minor_sections=8)
        return np.array(m.vertices), np.array(m.faces)
    if case.startswith("slab"):
        m = trimesh.creation.box([1.0, 0.6, 0.02])
        return np.array(m.vertices), np.array(m.faces)
    if case.startswith("ring"):
        return ring()
    if case.startswith("uvsphere"):
        m = trimesh.creation.uv_sphere(radius=1.0, count=[8, 12])
        return np.array(m.vertices), np.array(m.faces)
    return sample_meshes.FIXTURES["house" if case == "house_big" else case]()


def height_for_min_edge(case: str, min_mm: float = MIN_SEAM_MM) -> float:
    """Height (z extent in mm) at which the shortest mesh edge, hence every seam, is min_mm."""
    V, F = source_mesh(case)
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    shortest = float(np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1).min())
    return float(np.ceil(min_mm * np.ptp(V[:, 2]) / shortest * 10) / 10)


def ring():
    """Flat washer with 10 segments (outer radius 1, inner 0.8, height 0.2)."""
    import trimesh
    m = trimesh.creation.annulus(r_min=0.8, r_max=1.0, height=0.2, sections=10)
    return np.array(m.vertices), np.array(m.faces)


def finned_cube():
    """Unit cube plus one fin triangle on the top front edge 4-5: that edge has 3 faces."""
    v, f = sample_meshes.cube()
    v = np.vstack([v, [0.5, -0.4, 1.4]])
    return v, np.vstack([f, [[4, 5, 8]]])


def open_box():
    """Cube without its two top triangles: four boundary edges."""
    v, f = sample_meshes.cube()
    keep = [i for i, t in enumerate(f) if not all(v[j][2] == 1 for j in t)]
    return v, f[keep]


class Project:
    """One project folder plus cached pipeline stages driven through run()."""

    def __init__(self, name: str):
        self.name = name
        self.paths = common.get_paths(name)
        self.root = self.paths.root
        self._cache: dict = {}
        self.background: dict = {}  # stage -> future, see start_background

    def _stage(self, key, fn):
        if key not in self._cache:
            try:
                job = self.background.get(key)
                self._cache[key] = (True, job.result() if job else fn())
            except Exception as exc:  # re-raised for every dependent test
                self._cache[key] = (False, (exc, exc.__traceback__))
        ok, value = self._cache[key]
        if not ok:
            raise value[0].with_traceback(value[1])  # do not let the traceback grow
        return value

    def run(self, module: str, *args, **kw) -> dict:
        return importlib.import_module(module).run(self.name, *args, **kw)

    def start_background(self, pool) -> None:
        """Run all stages through the CLI in one worker thread; each stage waits for its own result."""
        stages = [("prep", "mesh_prep"), ("unfold", "unfold"), ("pack", "pack_layout"),
                  ("render", "render_preview"), ("export", "export_print")]
        self.background = {key: Future() for key, _ in stages}

        def work():
            for key, script in stages:
                try:
                    proc = subprocess.run([sys.executable, str(SCRIPTS / f"{script}.py"), self.name],
                                          capture_output=True, timeout=600, env=dict(os.environ))
                    out = proc.stdout.decode("utf-8")
                    if proc.returncode != 0:
                        raise RuntimeError(f"{script} {self.name}: exit {proc.returncode}\n{out[:800]}\n"
                                           + proc.stderr.decode("utf-8", "replace")[-1500:])
                    self.background[key].set_result(json.loads(out))
                except Exception as exc:  # later stages cannot run either
                    for job in self.background.values():
                        if not job.done():
                            job.set_exception(exc)
                    return

        pool.submit(work)

    # -- stages ---------------------------------------------------------
    def prep(self) -> dict:
        return self._stage("prep", lambda: self.run("mesh_prep"))

    def unfold(self) -> dict:
        self.prep()
        return self._stage("unfold", lambda: self.run("unfold"))

    def pack(self) -> dict:
        self.unfold()
        return self._stage("pack", lambda: self.run("pack_layout"))

    def render(self) -> dict:
        self.pack()
        return self._stage("render", lambda: self.run("render_preview"))

    def export(self) -> dict:
        self.pack()
        return self._stage("export", lambda: self.run("export_print"))

    # -- data -----------------------------------------------------------
    def mesh(self):
        self.prep()
        return common.load_normalized(self.paths)

    def read_unfold(self) -> dict:
        return json.loads(self.paths.unfold.read_text(encoding="utf-8"))

    def read_layout(self) -> dict:
        return json.loads(self.paths.layout.read_text(encoding="utf-8"))

    def unfold_json(self) -> dict:
        self.unfold()
        return self.read_unfold()

    def layout_json(self) -> dict:
        self.pack()
        return self.read_layout()

    def state(self) -> dict:
        return json.loads(self.paths.state.read_text(encoding="utf-8"))

    def write_state(self, state: dict) -> None:
        self.paths.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


@pytest.fixture(scope="session")
def projects_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("unfold_projects")
    old = os.environ.get("UNFOLD_PROJECTS_DIR")
    os.environ["UNFOLD_PROJECTS_DIR"] = str(root)
    yield root
    if old is None:
        os.environ.pop("UNFOLD_PROJECTS_DIR", None)
    else:
        os.environ["UNFOLD_PROJECTS_DIR"] = old


@pytest.fixture(scope="session")
def new_project(projects_root):
    """Factory building a project by hand, so it does not depend on project.py."""

    def make(name: str, source: Path | tuple, height: float) -> Project:
        root = projects_root / name
        for sub in ("input", "work", "output"):
            (root / sub).mkdir(parents=True)
        if isinstance(source, tuple):
            dst = root / "input" / "model.obj"
            dst.write_text(sample_meshes.to_obj_text(*source), encoding="utf-8")
        else:
            dst = root / "input" / source.name
            shutil.copyfile(source, dst)
        state = common.default_state(name, f"input/{dst.name}")
        state["settings"]["height_mm"] = height
        project = Project(name)
        project.write_state(state)
        project.input_file = dst
        project.input_hash = sha(dst)
        return project

    return make


@pytest.fixture(scope="session")
def get_case(new_project, request):
    """get_case("cube") -> the shared, read-only Project of that mesh."""
    built: dict[str, Project] = {}
    pool = ThreadPoolExecutor(len(STRESS))
    for case in STRESS:
        if any(f"[{case}]" in item.nodeid for item in request.session.items):
            built[case] = new_project(case, source_mesh(case), CASES[case])
            built[case].start_background(pool)

    def get(case: str) -> Project:
        if case not in built:
            built[case] = new_project(case, source_mesh(case), CASES[case])
        return built[case]

    yield get
    pool.shutdown(wait=True)  # children must be gone before the projects folder is


@pytest.fixture(scope="session")
def clone(projects_root, get_case):
    """Copy a processed case into a fresh project that a test may modify."""
    counter = itertools.count(1)

    def make(case: str, stage: str = "unfold") -> Project:
        src = get_case(case)
        src.unfold()
        if stage == "pack":
            src.pack()
        name = f"{case}_c{next(counter)}"
        shutil.copytree(src.root, projects_root / name)
        project = Project(name)
        if stage == "unfold":  # the shared project may already be further along
            for path in [project.paths.layout, *project.paths.output.glob("*"), *project.paths.work.glob("page_*")]:
                path.unlink(missing_ok=True)
        state = project.state()
        state["name"] = name
        project.write_state(state)
        return project

    return make


@pytest.fixture(scope="session")
def cli(projects_root, tmp_path_factory):
    """cli("unfold", name, "--reset") -> (exit code, parsed stdout). Runs from a foreign cwd."""
    cwd = tmp_path_factory.mktemp("elsewhere")

    def call(script: str, *args):
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / f"{script}.py"), *map(str, args)],
            capture_output=True, cwd=cwd, timeout=120, env=dict(os.environ),
        )
        out = proc.stdout.decode("utf-8")
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            pytest.fail(f"{script} {args}: stdout is not exactly one JSON object (exit {proc.returncode})\n"
                        f"stdout: {out[:500]!r}\nstderr: {proc.stderr.decode('utf-8', 'replace')[-1500:]}")
        return proc.returncode, data

    return call


CASES["uvsphere"] = height_for_min_edge("uvsphere")
