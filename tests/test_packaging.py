"""What `make app` and `make package` do, as far as it can be tried without building the whole app."""

import os
import re
import stat
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from kontholab import APP_NAME, __version__, paths
from kontholab.ui import processes

PACKAGING = paths.PROJECT_ROOT / "packaging"
sys.path.insert(0, str(PACKAGING))

import build_app  # noqa: E402
import mac_signing  # noqa: E402

on_a_mac = pytest.mark.skipif(sys.platform != "darwin", reason="signing is macOS's own")
on_unix = pytest.mark.skipif(sys.platform == "win32", reason="Linux's packages are made on Linux")


@pytest.fixture
def linux_app(tmp_path):
    """The Linux app with a stand-in for its Python, which says how it was started."""
    folder = tmp_path / "made" / APP_NAME
    python = folder / "python" / "bin" / build_app.PYTHON
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\necho "$PWD|$*|$PYTHONHOME$PYTHONPATH|$PYTHONUTF8"\n')
    python.chmod(0o700)
    (folder / "kontholab").mkdir()
    (folder / "kontholab" / "notes.txt").write_text("x" * 5000)
    for name, script in ((APP_NAME, build_app.LINUX_LAUNCHER), ("add-to-menu.sh", build_app.ADD_TO_MENU)):
        (folder / name).write_text(script)
        (folder / name).chmod(0o755)
    return folder


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((paths.PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert build_app.version() == project["version"] == __version__


def test_make_names_only_what_is_there():
    makefile = (paths.PROJECT_ROOT / "Makefile").read_text()
    scripts = set(re.findall(r"packaging/\w+\.py", makefile))
    assert len(scripts) == 4 and all((paths.PROJECT_ROOT / script).is_file() for script in scripts)
    targets = set(re.findall(r"^([a-z-]+):.*## ", makefile, re.M))
    assert targets == set(re.search(r"\.PHONY: (.+)", makefile)[1].split())


def test_git_takes_all_that_a_build_needs():
    """Some rules in .gitignore are meant for the files of other build tools."""
    files = [file for file in PACKAGING.rglob("*") if file.is_file() and "__pycache__" not in file.parts]
    asked = subprocess.run(["git", "check-ignore", *files], cwd=paths.PROJECT_ROOT, capture_output=True, text=True)
    assert [line for line in asked.stdout.splitlines() if not line.endswith(".DS_Store")] == []


def test_the_app_checks_itself():
    """From its source here; the build asks the same of every finished app."""
    done = subprocess.run(
        [sys.executable, "-m", "kontholab", "--self-check"],
        cwd=paths.PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout
    assert done.stdout.startswith(f"{APP_NAME} {__version__}\n") and done.stdout.count("  works: ") == 8


def test_a_part_that_is_missing_is_found(tmp_path, monkeypatch):
    from kontholab import selfcheck
    from kontholab.ui import theme

    answer = tmp_path / "answer.txt"
    monkeypatch.setenv("KONTHO_CHECK", str(answer))
    monkeypatch.setattr(theme, "families", lambda: ["Arial"])
    assert selfcheck.main() == 1
    assert "FAILS: window" in answer.read_text() and "the font is missing" in answer.read_text()


def test_models_get_a_python_that_can_answer_on_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(paths.PROJECT_ROOT / f"{APP_NAME}.exe"))
    assert processes.python() == str(paths.PROJECT_ROOT / "python.exe")


def test_qt_still_has_what_goes_into_the_app(tmp_path):
    import PySide6

    found = build_app.qt_files(Path(PySide6.__file__).parent)
    assert len(found) >= 4 + len(build_app.QT[build_app.SYSTEM])
    with pytest.raises(SystemExit, match="Correct the list"):
        build_app.qt_files(tmp_path)


def test_nothing_that_names_this_computer_is_handed_on(tmp_path):
    (tmp_path / "fine.py").write_text("here = 'somewhere'")
    build_app.check_private(tmp_path)
    (tmp_path / "library.so").write_bytes(b"\0\1" + str(Path.home()).encode() + b"/python\0")
    with pytest.raises(SystemExit, match="library.so"):
        build_app.check_private(tmp_path)


def test_the_python_inside_is_compiled_without_naming_this_computer(tmp_path, monkeypatch):
    """Python also compiles what it needs to start, and would write into that where it is on this computer."""
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)  # set in some shells, which hid it
    base = Path(sys.base_prefix).resolve()
    libraries = build_app.copy_python(base, build_app.python_folder(tmp_path))
    build_app.compile_all(tmp_path, libraries.parent)
    compiled = list(libraries.parent.rglob("*.pyc"))
    assert len(compiled) > 500
    assert [file.name for file in compiled if file.read_bytes()[4:8] != b"\1\0\0\0"] == []  # never compiled again
    build_app.check_private(tmp_path, base, tmp_path)


def test_the_windows_icon_has_every_size():
    data = (PACKAGING / "icon.ico").read_bytes()
    count = struct.unpack_from("<HHH", data)[2]
    sizes = [data[6 + 16 * place] or 256 for place in range(count)]
    assert sizes == [16, 20, 24, 32, 40, 48, 64, 128, 256]


# ----- Windows -----


def test_the_installer_gets_every_name_it_uses():
    script = (PACKAGING / "windows_setup.iss").read_text()
    given = {word[2:].partition("=")[0] for word in build_app.inno_command("ISCC.exe", "1.2.0") if word[:2] == "/D"}
    assert given == set(re.findall(r"\{#(\w+)\}", script))
    assert re.search(r"^AppId=\{\{[0-9A-F-]{36}\}$", script, re.M)


@pytest.mark.parametrize("version, numbers", [("1.2.0", "1,2,0,0"), ("1.2", "1,2,0,0"), ("0.1.0rc2", "0,1,0,2")])
def test_windows_gets_the_version_as_four_numbers(version, numbers):
    text = build_app.windows_resources(version)
    assert f"FILEVERSION {numbers}\n" in text and f'"FileVersion", "{version}"' in text
    for file in re.findall(r'"([^"]+\.(?:ico|xml))"', text):
        assert Path(file).is_file()


# ----- Linux -----


@on_unix
def test_linux_starts_the_python_inside_from_anywhere(linux_app, tmp_path):
    (tmp_path / "bin").mkdir()
    link = tmp_path / "bin" / "voicelylab"
    link.symlink_to(linux_app / APP_NAME)
    other = os.environ | {"PYTHONHOME": "/another", "PYTHONPATH": "/python"}
    said = subprocess.run([link, "--self-check"], env=other, cwd="/", capture_output=True, text=True).stdout
    assert said == f"{linux_app.resolve()}|-m kontholab --self-check||1\n"


@on_unix
def test_linux_menu_entry_of_an_unpacked_app(linux_app, tmp_path):
    subprocess.run([linux_app / "add-to-menu.sh"], env=os.environ | {"XDG_DATA_HOME": str(tmp_path)}, check=True)
    entry = (tmp_path / "applications" / "voicelylab.desktop").read_text()
    assert f'Exec="{linux_app.resolve()}/{APP_NAME}"\n' in entry and "$here" not in entry


@on_unix
def test_the_deb_has_the_app_a_command_a_menu_entry_and_an_icon(linux_app, tmp_path):
    stage = build_app.stage_deb(linux_app, tmp_path / "deb", "1.2.0")
    assert os.readlink(stage / "usr/bin/voicelylab") == f"/opt/voicelylab/{APP_NAME}"
    assert not (stage / "opt/voicelylab/add-to-menu.sh").exists()
    entry = (stage / "usr/share/applications/voicelylab.desktop").read_text()
    assert "\nExec=voicelylab\n" in entry and "\nIcon=voicelylab\n" in entry
    assert (stage / "usr/share/icons/hicolor/512x512/apps/voicelylab.png").is_file()
    modes = {
        stat.S_IMODE(place.stat().st_mode): place for place in (stage, *stage.rglob("*")) if not place.is_symlink()
    }
    assert set(modes) == {0o755, 0o644}
    control = dict(line.split(": ", 1) for line in (stage / "DEBIAN/control").read_text().splitlines() if line[0] > " ")
    assert control["Version"] == "1.2.0" and "libportaudio2" in control["Depends"].split(", ")
    assert int(control["Installed-Size"]) >= 5


# ----- the signature on a Mac -----


@pytest.fixture
def signing(tmp_path, monkeypatch):
    """A place of its own for the key. The real one is never read or changed."""
    monkeypatch.delenv(mac_signing.KEY_VARIABLE, raising=False)
    monkeypatch.setattr(mac_signing, "KEY_FILE", tmp_path / "keys" / "test.pem")
    monkeypatch.setattr(mac_signing, "CERTIFICATE_FILE", tmp_path / "certificate.txt")
    return mac_signing


def small_app(folder, text):
    app = folder / "Small.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "Resources").mkdir()
    (app / "Contents" / "Resources" / "text.txt").write_text(text)
    subprocess.run(["cp", "/usr/bin/true", app / "Contents" / "MacOS" / "Small"], check=True)
    plist = build_app.info_plist("1.0", "test.small") | {"CFBundleExecutable": "Small"}
    (app / "Contents" / "Info.plist").write_bytes(build_app.plistlib.dumps(plist))
    return app


@on_a_mac
def test_an_update_is_the_same_app_to_macos(signing, tmp_path):
    signing.new_key()
    assert stat.S_IMODE(signing.KEY_FILE.stat().st_mode) == 0o600
    key, before = signing.signing_key(), subprocess.run(["security", "list-keychains"], capture_output=True).stdout
    for build in ("first", "second"):
        build_app.sign(small_app(tmp_path / build, build), "test.small", key)  # it checks the requirement itself
    assert subprocess.run(["security", "list-keychains"], capture_output=True).stdout == before
    with pytest.raises(subprocess.CalledProcessError):
        other = small_app(tmp_path / "other", "other")
        build_app.sign(other, "test.small", None)
        build_app.run("codesign", "--verify", f"-R={signing.requirement('test.small')}", other)


@on_a_mac
def test_a_signing_key_is_never_replaced_and_no_other_is_taken(signing):
    assert signing.signing_key() is None
    signing.new_key()
    with pytest.raises(SystemExit, match="not replaced"):
        signing.new_key()
    signing.CERTIFICATE_FILE.write_text("0" * 40)
    with pytest.raises(SystemExit, match="is not the key"):
        signing.signing_key()
