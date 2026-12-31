"""The libraries that are fetched at the first start: which ones, unpacking them, and keeping them up to date."""

import errno
import importlib.util
import json
import os
import shutil
import subprocess
import sys

import pytest

from kontholab import paths, runtime


@pytest.fixture
def needs(monkeypatch):
    """Say which libraries this version of the app needs. Python has none of them itself."""

    def needs(*libraries):
        monkeypatch.setattr(runtime, "libraries", lambda: libraries)

    monkeypatch.setattr(runtime, "_pythons_own", frozenset)
    monkeypatch.setattr(runtime, "_try_out", lambda report: report(0.5))
    return needs


def install() -> list[tuple[str, float]]:
    seen = []
    runtime.install(lambda step, share: seen.append((step, round(share, 3))))
    return seen


def there() -> set[str]:
    files = (file for file in runtime.folder().rglob("*") if file.is_file() and ".dist-info" not in str(file))
    return {str(file.relative_to(runtime.folder())) for file in files}


# ----- which ones -----


@pytest.mark.parametrize("system", ["darwin", "win32", "linux"])
def test_the_pins_are_those_of_the_lock_file(system):
    """After a change to the libraries, packaging/pin_runtime.py must run again."""
    place = paths.PROJECT_ROOT / "packaging" / "pin_runtime.py"
    spec = importlib.util.spec_from_file_location("pin_runtime", place)
    pin_runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pin_runtime)
    pins = json.loads(pin_runtime.TARGET.read_text(encoding="utf-8"))[system]
    assert [(name, version, url, sha256) for name, version, url, _, sha256, _ in pins] == pin_runtime.locked(system)
    assert all(size > 0 and unpacked > 0 for *_, size, _, unpacked in pins)


def test_a_library_is_downloaded_from_where_the_lock_file_says():
    torch = next(one for one in runtime.libraries() if one.name == "torch")
    assert torch.wheel.url == torch.url and (torch.wheel.size, torch.wheel.sha256) == (torch.size, torch.sha256)
    assert torch.wheel.local(paths.runtime_dir()).parent == paths.runtime_dir() / "wheels"


def test_nothing_is_fetched_when_python_has_everything(needs, monkeypatch):
    here = tuple(runtime.Library(name, version, "", 0, "", 0) for name, version in (("a", "1"), ("b", "2")))
    needs(*here)
    monkeypatch.setattr(runtime, "_pythons_own", lambda: frozenset(here))
    assert not runtime.used() and not runtime.missing() and runtime.ready()
    monkeypatch.setattr(runtime, "_pythons_own", lambda: frozenset(here[:1]))
    assert runtime.used() and runtime.missing() == [here[1]] and not runtime.ready()


def test_only_the_exact_version_counts():
    from importlib.metadata import version

    ours = runtime.Library("numpy", version("numpy"), "", 0, "", 0)
    assert runtime._is_in(sys.path, ours)
    assert not runtime._is_in(sys.path, runtime.Library("numpy", "0.0.1", "", 0, "", 0))
    assert not runtime._is_in(sys.path, runtime.Library("no-such-library", "1", "", 0, "", 0))


# ----- unpacking -----


@pytest.mark.parametrize(
    "name, place",
    [
        ("torch/nn/functional.py", "torch/nn/functional.py"),
        ("torch/nn/functional.pyi", "torch/nn/functional.pyi"),  # some libraries read these when they start
        ("torch/lib/c10.dll", "torch/lib/c10.dll"),
        ("torch/lib/c10.lib", None),
        ("torch/include/c10/cuda.h", None),
        ("torch/", None),
        ("scipy-1.0.data/platlib/scipy/one.so", "scipy/one.so"),
        ("tqdm-4.0.data/scripts/tqdm", None),
        ("tqdm-4.0.data/data/share/man/tqdm.1", None),
    ],
)
def test_where_a_file_of_a_library_goes(name, place):
    assert runtime.place_of(name) == place


def test_unpacking_and_trying_out(needs, wheel):
    alpha = wheel("alpha", "1.0", {"alpha/__init__.py": "x = 1", "alpha/bin/tool": "run", "alpha/include/a.h": "int"})
    beta = wheel("beta", "2.0", {"beta.py": "y = 2" * 50})
    needs(alpha, beta)
    assert runtime.missing() == [alpha, beta] and not runtime.ready()
    seen = install()
    assert there() == {"alpha/__init__.py", "alpha/bin/tool", "beta.py"}
    assert os.access(runtime.folder() / "alpha/bin/tool", os.X_OK) or sys.platform == "win32"
    assert not runtime.missing() and runtime.ready()
    assert not (paths.runtime_dir() / "wheels").exists()  # they would only take up room
    assert [step for step, _ in seen] == sorted((step for step, _ in seen), reverse=True)  # unpacking, then trying
    shares = [share for _, share in seen]
    assert shares == sorted(shares) and shares[-1] == pytest.approx((1 + runtime.UNPACKING) / 2)


def test_what_does_not_work_is_not_ready(needs, wheel, monkeypatch):
    needs(wheel("alpha", "1.0", {"alpha.py": ""}))

    def broken(report):
        raise ImportError("DLL load failed while importing _C")

    works = runtime._try_out
    monkeypatch.setattr(runtime, "_try_out", broken)
    with pytest.raises(ImportError):
        install()
    assert not runtime.missing() and not runtime.ready()  # nothing to download, but it is to be tried again
    monkeypatch.setattr(runtime, "_try_out", works)
    assert {step for step, _ in install()} == {"trying"}
    assert runtime.ready()


def test_an_update_replaces_only_what_has_changed(needs, wheel):
    alpha, old = wheel("alpha", "1.0", {"alpha.py": ""}), {"beta/a.py": "", "beta/gone.py": "", "beta/old/b.py": ""}
    needs(alpha, wheel("beta", "1.0", old), wheel("gamma", "1.0", {"gamma.py": ""}))
    install()
    compiled = runtime.folder() / "beta/__pycache__/gone.cpython-312.pyc"
    compiled.parent.mkdir()
    compiled.touch()
    newer = wheel("beta", "1.1", {"beta/a.py": "new"})
    needs(alpha, newer)  # and without gamma
    assert runtime.missing() == [newer] and not runtime.ready()
    install()
    assert there() == {"alpha.py", "beta/a.py"} and (runtime.folder() / "beta/a.py").read_text() == "new"
    assert not (runtime.folder() / "beta/old").exists()
    assert sorted(path.name for path in runtime.folder().glob("*.dist-info")) == [
        "alpha-1.0.dist-info",
        "beta-1.1.dist-info",
    ]
    assert runtime.ready()


def test_it_goes_on_where_it_was_interrupted(needs, wheel, monkeypatch):
    alpha, beta = wheel("alpha", "1.0", {"alpha.py": ""}), wheel("beta", "1.0", {"beta/a.py": "1", "beta/b.py": "2"})
    needs(alpha, beta)
    unpack = runtime._unpack

    def cut_short(file):
        steps = unpack(file)
        yield next(steps)
        if file.name.startswith("beta"):
            raise KeyboardInterrupt
        yield from steps

    monkeypatch.setattr(runtime, "_unpack", cut_short)
    with pytest.raises(KeyboardInterrupt):
        install()
    assert runtime.missing() == [beta] and beta.wheel.present(paths.runtime_dir())  # it is not downloaded again
    assert not alpha.wheel.present(paths.runtime_dir())  # what is done makes room for the rest at once
    monkeypatch.setattr(runtime, "_unpack", unpack)
    install()
    assert there() == {"alpha.py", "beta/a.py", "beta/b.py"} and runtime.ready()


def test_libraries_that_were_deleted_by_hand_are_missing(needs, wheel):
    alpha = wheel("alpha", "1.0", {"alpha.py": ""})
    needs(alpha)
    install()
    shutil.rmtree(runtime.folder())
    assert runtime.missing() == [alpha] and not runtime.ready()


# ----- as a program -----


@pytest.mark.parametrize(
    "error, words, link",
    [
        (OSError(errno.ENOSPC, "No space left on device"), "The disk is full", False),
        (ImportError("DLL load failed while importing _C: The specified module"), "Visual C++ Redistributable", True),
        (ModuleNotFoundError("No module named 'torch'"), "No module named 'torch'", False),
        (AssertionError(), "AssertionError", False),
    ],
)
def test_what_went_wrong_in_plain_words(error, words, link):
    message, remedy = runtime._why(error)
    assert words in message and bool(remedy) == link


def test_every_model_finds_its_libraries(home):
    """The program itself, for real: it loads what the models need and says how far it is."""
    environment = os.environ | {"PYTHONPATH": str(paths.PROJECT_ROOT), "KONTHO_HOME": str(home)}
    run = [sys.executable, "-m", "kontholab.runtime"]
    answer = subprocess.run(run, env=environment, capture_output=True, text=True, encoding="utf-8", timeout=120)
    *progress, last = map(json.loads, answer.stdout.splitlines())
    assert last == {"event": "done"}, answer.stderr[-2000:]
    assert {(one["event"], one["step"]) for one in progress} == {("progress", "trying")} and len(progress) > 2
