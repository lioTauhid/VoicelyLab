"""Build VoicelyLab for the system this runs on, ready to hand on. `make package` runs it.

    python packaging/build_app.py               everything for a release, in dist/
    python packaging/build_app.py --app-only    only the app itself, in dist/
    python packaging/build_app.py --in-place    for work on the app: a tiny Mac app that runs what is in this folder

In dist/ it makes
  macOS    VoicelyLab.app and VoicelyLab-<version>-macos-arm64.dmg
  Windows  VoicelyLab-<version>-windows-x64-setup.exe (needs Inno Setup) and the same app as a .zip
  Linux    voicelylab_<version>_amd64.deb (needs dpkg-deb) and the same app as a .tar.gz

Inside are a program that starts the app, Python, the app's sources and the libraries its window needs. What the
models need is far too big for that, and the app downloads it at its first start (kontholab/runtime.py). Those
libraries are ordinary Python ones, so the app keeps a whole, ordinary Python for them. That is why it is not
compiled into a single program, as Nuitka or PyInstaller would do.

It copies the Python that runs it, with the libraries installed there. `make env` prepares one that has just those
(build/env). Nothing of one system can be built on another.
"""

import argparse
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HERE = PROJECT / "packaging"
sys.path[:0] = [str(PROJECT), str(HERE)]

import mac_signing  # noqa: E402
import notices  # noqa: E402
from kontholab import APP_NAME, HOMEPAGE, __version__  # noqa: E402

DIST, WORK = PROJECT / "dist", PROJECT / "build"
SYSTEM = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
PYTHON = f"python{sys.version_info.major}.{sys.version_info.minor}"
BUNDLE_ID = "io.github.liotauhid.voicelylab"
PUBLISHER, CONTACT = "Md Tauhid", "toolxbd.info@gmail.com"
SUMMARY = "Clone a voice and let it speak any text, on your own computer"
OLDEST_MAC = "14.0"  # Qt and NumPy run on nothing older

# Python without what is only for writing programs, and without what is only for windows made with Tk.
LEFT_OUT = ("__pycache__", "site-packages", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "config-3*")
LEFT_OUT += ("_tkinter*", "tcl86t.dll", "tk86t.dll", "_test*.pyd", "_ctypes_test.pyd")

# Of Qt, only the parts that the window uses.
MODULES = ("Core", "Gui", "Widgets", "Svg")
QT = {
    "macos": (
        "libpyside6.abi3.*.dylib",
        *(f"Qt{name}.abi3.so" for name in MODULES),
        *(f"Qt/lib/Qt{name}.framework" for name in (*MODULES, "DBus")),
        "Qt/plugins/platforms/libqcocoa.dylib",
        "Qt/plugins/styles",
    ),
    "windows": (
        "pyside6.abi3.dll",
        *(f"Qt{name}.pyd" for name in MODULES),
        *(f"Qt6{name}.dll" for name in MODULES),
        "msvcp140*.dll",
        "vcruntime140*.dll",
        "plugins/platforms/qwindows.dll",
        "plugins/styles",
    ),
    "linux": (
        "libpyside6.abi3.so.*",
        *(f"Qt{name}.abi3.so" for name in MODULES),
        *(f"Qt/lib/libQt6{name}.so.6" for name in (*MODULES, "DBus", "OpenGL", "XcbQpa", "WaylandClient")),
        "Qt/lib/libicu*.so.*",
        "Qt/plugins/platforms/libqxcb.so",
        "Qt/plugins/platforms/libqwayland.so",
        "Qt/plugins/platforms/libqoffscreen.so",  # for the app's own check, on a computer without a screen
        "Qt/plugins/platforminputcontexts/lib[ci]*.so",  # typing Bangla through IBus
        "Qt/plugins/platformthemes",  # the desktop's own window for choosing a file
        "Qt/plugins/wayland-decoration-client",
        "Qt/plugins/wayland-graphics-integration-client/libqt-plugin-wayland-egl.so",
        "Qt/plugins/wayland-shell-integration/libxdg-shell.so",
    ),
}

# What a Debian or Ubuntu system has to have: every library that the files above link to (packaging/check_deb.sh
# tests that), and PortAudio, which the sound library brings along on the other systems only.
DEB_DEPENDS = (
    "libc6 (>= 2.34)", "libstdc++6", "libgcc-s1", "zlib1g", "libzstd1", "libportaudio2", "libegl1", "libgl1",
    "libfontconfig1", "libfreetype6", "libdbus-1-3", "libglib2.0-0t64 | libglib2.0-0", "libx11-6", "libx11-xcb1",
    "libxkbcommon0", "libxkbcommon-x11-0", "libxcb1", "libxcb-cursor0", "libxcb-icccm4", "libxcb-image0",
    "libxcb-keysyms1", "libxcb-randr0", "libxcb-render0", "libxcb-render-util0", "libxcb-shape0", "libxcb-shm0",
    "libxcb-sync1", "libxcb-util1", "libxcb-xfixes0", "libxcb-xkb1", "libwayland-client0", "libwayland-cursor0",
    "libwayland-egl1",
)  # fmt: skip

LINUX_LAUNCHER = f"""#!/bin/sh
# Starts {APP_NAME} with the Python beside this file.
here=$(dirname "$(readlink -f "$0")")
unset PYTHONHOME PYTHONPATH
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
cd "$here" && exec "$here/python/bin/{PYTHON}" -m kontholab "$@"
"""

DESKTOP_ENTRY = f"""[Desktop Entry]
Type=Application
Name={APP_NAME}
Comment={SUMMARY}
Exec={{program}}
Icon={{icon}}
Terminal=false
Categories=AudioVideo;Audio;
StartupWMClass={APP_NAME}
"""

ADD_TO_MENU = f"""#!/bin/sh
# Puts {APP_NAME} in your applications menu. Run it again after moving this folder.
# To take it out: rm ~/.local/share/applications/{APP_NAME.lower()}.desktop
set -e
here=$(dirname "$(readlink -f "$0")")
menu="${{XDG_DATA_HOME:-$HOME/.local/share}}/applications"
mkdir -p "$menu"
cat > "$menu/{APP_NAME.lower()}.desktop" <<EOF
{DESKTOP_ENTRY.format(program=f'"$here/{APP_NAME}"', icon="$here/kontholab/ui/icon.png")}EOF
echo "{APP_NAME} is in the applications menu now."
"""


def run(*command, **options) -> subprocess.CompletedProcess:
    return subprocess.run([str(part) for part in command], check=True, **options)


def version() -> str:
    """The version is written in two places, for the app and for uv. They have to agree."""
    project = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if project != __version__:
        sys.exit(f"pyproject.toml says version {project}, but kontholab/__init__.py says {__version__}.")
    return __version__


def tool(name: str, why: str) -> str:
    found = shutil.which(name)
    if not found:
        sys.exit(f"{name} is missing. {why}")
    return found


# ----- what is the same in every app -----


def copy_python(base: Path, target: Path) -> Path:
    """Python itself. Returns the folder for its libraries."""
    skip = shutil.ignore_patterns(*LEFT_OUT)
    if SYSTEM == "windows":
        target.mkdir(parents=True, exist_ok=True)
        for file in ("python.exe", *(file.name for file in base.glob("*.dll"))):
            shutil.copy2(base / file, target)
        shutil.copytree(base / "DLLs", target / "DLLs", ignore=skip)
        shutil.copytree(base / "Lib", target / "Lib", ignore=skip)
        return target / "Lib" / "site-packages"
    (target / "bin").mkdir(parents=True)
    shutil.copy2(base / "bin" / PYTHON, target / "bin")
    shutil.copytree(base / "lib" / PYTHON, target / "lib" / PYTHON, ignore=skip)
    if SYSTEM == "macos":  # the program that starts the app loads it
        library = target / "lib" / f"lib{PYTHON}.dylib"
        shutil.copy2(base / "lib" / library.name, library)
        run("install_name_tool", "-id", f"@rpath/{library.name}", library, stderr=subprocess.DEVNULL)
        run("codesign", "--force", "--sign", "-", library, stderr=subprocess.DEVNULL)
    for file in (target / "lib" / PYTHON).glob("_sysconfigdata_*.py"):  # it names the folder it was installed in
        file.write_text(file.read_text(encoding="utf-8").replace(str(base), "/python"), encoding="utf-8")
    return target / "lib" / PYTHON / "site-packages"


def qt_files(folder: Path, system: str = SYSTEM) -> list[Path]:
    """What goes into the app of PySide6, which holds all of Qt."""
    found = []
    for pattern in ("__init__.py", "_config.py", "_git_pyside_version.py", "support", *QT[system]):
        matching = sorted(folder.glob(pattern))
        if not matching:
            sys.exit(f"PySide6 has no {pattern} any more. Correct the list QT in {Path(__file__).name}.")
        found += matching
    return found


def copy_libraries(installed: Path, target: Path) -> None:
    """The libraries of the window."""
    unwanted = ("__pycache__", "PySide6", "_virtualenv*", "bin", "*.pyi", "*.lib")
    shutil.copytree(installed, target, symlinks=True, ignore=shutil.ignore_patterns(*unwanted))
    for source in qt_files(installed / "PySide6"):
        place = target / "PySide6" / source.relative_to(installed / "PySide6")
        place.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, place, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "Headers"))
        else:
            shutil.copy2(source, place)
    if SYSTEM == "macos":
        for name in ("PySide6", "shiboken6"):
            drop_intel(target / name)


def drop_intel(folder: Path) -> None:
    """Take out of each file what is for Intel Macs."""
    for file in folder.rglob("*"):
        if file.is_file() and not file.is_symlink() and file.stat().st_size > 16_384:
            kinds = subprocess.run(["lipo", "-archs", file], capture_output=True, text=True).stdout.split()
            if len(kinds) > 1:
                run("lipo", file, "-thin", "arm64", "-output", file)


def python_folder(inside: Path) -> Path:
    """Windows looks for libraries beside the program that runs, so there Python is not in a folder of its own."""
    return inside if SYSTEM == "windows" else inside / "python"


def python_license(base: Path) -> Path:
    return base / "LICENSE.txt" if SYSTEM == "windows" else base / "lib" / PYTHON / "LICENSE.txt"


def python_program(inside: Path) -> Path:
    return inside / "python.exe" if SYSTEM == "windows" else inside / "python" / "bin" / PYTHON


def fill(inside: Path, ver: str) -> None:
    """Everything but the program that starts the app."""
    base, installed = Path(sys.base_prefix).resolve(), Path(sysconfig.get_path("platlib"))
    if Path(sys.prefix).resolve() == base or (installed / "torch").exists():
        sys.exit("This Python is not the one for building, which has only what the window needs. Use: make app")
    libraries = copy_python(base, python_folder(inside))
    copy_libraries(installed, libraries)
    unwanted = shutil.ignore_patterns("__pycache__", ".DS_Store")
    shutil.copytree(PROJECT / "kontholab", inside / "kontholab", ignore=unwanted)
    shutil.copy2(PROJECT / "LICENSE", inside / "LICENSE.txt")
    (inside / notices.NAME).write_text(notices.text(libraries, python_license(base), ver), encoding="utf-8")
    compile_all(inside, libraries.parent, inside / "kontholab")
    check_private(inside, base)


def compile_all(inside: Path, *folders: Path) -> None:
    """Compile every file now: the app may not change itself later, or macOS would call it damaged."""
    # -B: else Python itself first compiles what compileall needs, which compileall then leaves as it is, with the
    # names of this computer's folders in it.
    compiling = ("-B", "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", "-s", inside)
    run(python_program(inside), *compiling, *folders)


def check_private(inside: Path, *more: Path) -> None:
    """Nothing that is handed on may name this computer's user."""
    names = [str(folder).encode() for folder in (Path.home(), *more)]
    for file in inside.rglob("*"):
        if file.is_file() and not file.is_symlink():
            data = file.read_bytes()
            if any(name in data for name in names):
                sys.exit(f"{file.relative_to(inside)} names a folder of this computer.")


def try_out(program: Path) -> str:
    """Let the finished app check itself (kontholab/selfcheck.py). What fails here would fail for every user."""
    with tempfile.TemporaryDirectory() as folder:
        answer = Path(folder) / "answer.txt"
        environment = os.environ | {"KONTHO_CHECK": str(answer)}
        if SYSTEM == "linux" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            environment["QT_QPA_PLATFORM"] = "offscreen"
        ended = subprocess.run([program, "--self-check"], env=environment, capture_output=True, text=True, timeout=300)
        said = answer.read_text(encoding="utf-8") if answer.exists() else ""
    if ended.returncode or not said.startswith(f"{APP_NAME} {version()}"):
        sys.exit(f"The app was built, but it does not work:\n{said or ended.stderr[-2000:]}")
    return said.strip()


# ----- macOS -----


def info_plist(ver: str, bundle_id: str) -> dict:
    return {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": bundle_id,
        "CFBundleExecutable": APP_NAME,
        "CFBundleIconFile": "icon",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": ver,
        "CFBundleVersion": ver,
        "LSMinimumSystemVersion": OLDEST_MAC,
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "To record the voice you want to clone. Recordings stay on this Mac.",
    }


def mac_shell(app: Path, plist: dict) -> Path:
    """An app with nothing in it but the program that starts it. Returns the folder for the rest."""
    tool("clang", "Install Apple's command line tools: xcode-select --install")
    shutil.rmtree(app, ignore_errors=True)
    resources = app / "Contents" / "Resources"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    resources.mkdir()
    options = ("-O2", "-Wall", "-Wextra", "-arch", "arm64", f"-mmacosx-version-min={OLDEST_MAC}")
    run("clang", *options, HERE / "mac_launcher.c", "-o", app / "Contents" / "MacOS" / APP_NAME)
    shutil.copy2(HERE / "icon.icns", resources)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist, sort_keys=False))
    return resources


def sign(app: Path, bundle_id: str, key: str | None) -> None:
    says, meets = [], []
    if key:
        same = mac_signing.requirement(bundle_id)
        says, meets = ["--requirements", f"=designated => {same}"], [f"-R={same}"]
    with mac_signing.identity(key) as signer:
        run("codesign", "--force", *signer, *says, app)
    run("codesign", "--verify", "--deep", "--strict", *meets, app)


def build_mac(ver: str, bundle_id: str, key: str | None) -> Path:
    app = DIST / f"{APP_NAME}.app"
    fill(mac_shell(app, info_plist(ver, bundle_id)), ver)
    sign(app, bundle_id, key)
    return app


def build_in_place(ver: str) -> Path:
    """For work on the app: it runs what is in the project folder. Its own identifier keeps the microphone
    permission of this one and of the real app apart."""
    app, plist = PROJECT / f"{APP_NAME}.app", info_plist(ver, "local.kontholab.app")
    for folder in ("Documents", "Desktop", "Downloads"):
        plist[f"NS{folder}FolderUsageDescription"] = "The app's own files are in this folder."
    mac_shell(app, plist)
    sign(app, "local.kontholab.app", None)
    return app


def make_dmg(app: Path, ver: str, release: bool) -> Path:
    """A disk image with the app and a link to Applications, to drag it onto."""
    dmg = DIST / f"{APP_NAME}-{ver}-macos-{platform.machine()}{'' if release else '-test'}.dmg"
    dmg.unlink(missing_ok=True)
    stage = WORK / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    run("cp", "-cR", app, stage)  # -c: a copy that takes no space
    (stage / "Applications").symlink_to("/Applications")
    image = ("diskutil", "image", "create", "from")
    if subprocess.run([*image, "-h"], capture_output=True).returncode == 0:
        made = (*image, "--format", "UDZO", "--volumeName", f"{APP_NAME} {ver}", stage, dmg)
        done = subprocess.run([str(part) for part in made], capture_output=True, text=True)  # it prints every percent
        if done.returncode:
            sys.exit(f"The disk image could not be made: {done.stderr[-1000:]}")
    else:  # before macOS 26
        run("hdiutil", "create", "-volname", f"{APP_NAME} {ver}", "-srcfolder", stage, "-format", "UDZO", dmg)
    shutil.rmtree(stage)
    return dmg


# ----- Windows -----


def windows_resources(ver: str) -> str:
    """The program's icon, what its Properties say, and which Windows it knows."""
    numbers = (re.findall(r"\d+", ver) + ["0"] * 4)[:4]
    texts = {
        "CompanyName": PUBLISHER,
        "FileDescription": APP_NAME,
        "FileVersion": ver,
        "LegalCopyright": f"Copyright (C) 2026 {PUBLISHER}",
        "ProductName": APP_NAME,
        "ProductVersion": ver,
    }
    strings = "\n".join(f'      VALUE "{name}", "{text}"' for name, text in texts.items())
    return f"""#include <windows.h>
LANGUAGE LANG_ENGLISH, SUBLANG_ENGLISH_US
1 ICON "{(HERE / "icon.ico").as_posix()}"
1 RT_MANIFEST "{(HERE / "windows_manifest.xml").as_posix()}"
1 VERSIONINFO
FILEVERSION {",".join(numbers)}
PRODUCTVERSION {",".join(numbers)}
FILEOS VOS_NT_WINDOWS32
FILETYPE VFT_APP
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904B0"
    BEGIN
{strings}
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
"""


def build_windows(ver: str) -> Path:
    why = "Run make in MSYS2's UCRT64 shell, after: pacman -S --needed make mingw-w64-ucrt-x86_64-gcc"
    compiler, resources = tool("gcc", why), tool("windres", why)
    folder, work = DIST / APP_NAME, WORK / "launcher"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    (work / "app.rc").write_text(windows_resources(ver), encoding="ascii")
    run(resources, work / "app.rc", "-O", "coff", "-o", work / "app.o")
    fill(folder, ver)
    options = ("-O2", "-Wall", "-Wextra", "-municode", "-mwindows", "-static")
    run(compiler, *options, HERE / "windows_launcher.c", work / "app.o", "-o", folder / f"{APP_NAME}.exe")
    return folder


def find_inno() -> str | None:
    """Inno Setup's compiler: on PATH, or the newest where its installer puts it."""
    bases = [os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)")]
    bases += [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
        r"C:\Program Files",
        r"C:\Program Files (x86)",
    ]
    found = [file for base in filter(None, bases) for file in Path(base).glob("Inno Setup */ISCC.exe")]
    newest = max(found, key=lambda file: int(re.sub(r"\D", "", file.parent.name) or 0), default=None)
    return shutil.which("ISCC") or (str(newest) if newest else None)


def inno_command(inno: str, ver: str) -> list[str]:
    values = {
        "AppName": APP_NAME,
        "AppVersion": ver,
        "AppNumericVersion": re.match(r"\d+(\.\d+){0,3}", ver)[0],
        "AppPublisher": PUBLISHER,
        "AppContact": CONTACT,
        "AppURL": HOMEPAGE,
        "AppDir": DIST / APP_NAME,
        "OutputDir": DIST,
        "OutputName": f"{APP_NAME}-{ver}-windows-x64-setup",
    }
    return [inno, "/Qp", *(f"/D{name}={value}" for name, value in values.items()), str(HERE / "windows_setup.iss")]


def make_setup(inno: str, ver: str) -> Path:
    run(*inno_command(inno, ver))
    return DIST / f"{APP_NAME}-{ver}-windows-x64-setup.exe"


# ----- Linux -----


def build_linux(ver: str) -> Path:
    folder = DIST / APP_NAME
    shutil.rmtree(folder, ignore_errors=True)
    fill(folder, ver)
    for name, script in ((APP_NAME, LINUX_LAUNCHER), ("add-to-menu.sh", ADD_TO_MENU)):
        (folder / name).write_text(script, encoding="utf-8")
        (folder / name).chmod(0o755)
    return folder


def stage_deb(folder: Path, stage: Path, ver: str) -> Path:
    """The files of the .deb where they will be installed, and what it says about itself."""
    name = APP_NAME.lower()
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(folder, stage / "opt" / name, symlinks=True, ignore=shutil.ignore_patterns("add-to-menu.sh"))
    (stage / "usr/bin").mkdir(parents=True)
    (stage / "usr/bin" / name).symlink_to(f"/opt/{name}/{APP_NAME}")
    menu, icons = stage / "usr/share/applications", stage / "usr/share/icons/hicolor/512x512/apps"
    about = stage / "usr/share/doc" / name
    for place in (menu, icons, about, stage / "DEBIAN"):
        place.mkdir(parents=True)
    (menu / f"{name}.desktop").write_text(DESKTOP_ENTRY.format(program=name, icon=name), encoding="utf-8")
    shutil.copyfile(PROJECT / "kontholab/ui/icon.png", icons / f"{name}.png")
    licences = f"LGPL-2.1: /opt/{name}/LICENSE.txt\nWhat others made, with its licenses: /opt/{name}/{notices.NAME}\n"
    (about / "copyright").write_text(f"Copyright (C) 2026 {PUBLISHER}\n{licences}", encoding="utf-8")
    size = 0
    for place in (stage, *stage.rglob("*")):  # as a package installs them, whatever this user's settings are
        if not place.is_symlink():
            place.chmod(0o755 if place.is_dir() or place.stat().st_mode & 0o100 else 0o644)
            size += place.stat().st_size if place.is_file() else 0
    (stage / "DEBIAN/control").write_text(
        f"Package: {name}\nVersion: {ver}\nArchitecture: amd64\nMaintainer: {PUBLISHER} <{CONTACT}>\n"
        f"Installed-Size: {size // 1024 + 1}\nDepends: {', '.join(DEB_DEPENDS)}\nSection: sound\nPriority: optional\n"
        f"Homepage: {HOMEPAGE}\nDescription: {SUMMARY}\n"
        f" {APP_NAME} downloads the voice models you choose at its first start.\n"
        " After that, everything runs on the CPU of this computer.\n",
        encoding="utf-8",
    )
    return stage


def make_deb(folder: Path, ver: str) -> Path:
    deb = DIST / f"{APP_NAME.lower()}_{ver}_amd64.deb"
    stage = stage_deb(folder, WORK / "deb", ver)
    run("dpkg-deb", "--root-owner-group", "--build", stage, deb)
    shutil.rmtree(stage)
    return deb


# ----- all of it -----


def packed(folder: Path, name: str, kind: str) -> Path:
    return Path(shutil.make_archive(str(DIST / name), kind, root_dir=folder.parent, base_dir=folder.name))


def size_of(made: Path) -> str:
    files = [made] if made.is_file() else [file for file in made.rglob("*") if file.is_file() and not file.is_symlink()]
    return f"{sum(file.stat().st_size for file in files) / 1e6:.0f} MB"


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)  # in order with what the other programs say
    parser = argparse.ArgumentParser(description=f"Build {APP_NAME} for this system.")
    parser.add_argument("--app-only", action="store_true", help="stop after the app itself")
    parser.add_argument("--in-place", action="store_true", help="a tiny Mac app that runs what is in this folder")
    parser.add_argument("--bundle-id", default=BUNDLE_ID, help="what macOS knows the app by")
    wanted = parser.parse_args()
    ver, unsigned = version(), ""
    if wanted.in_place:
        print(f"Built {build_in_place(ver).relative_to(PROJECT)}")
        return

    # What is missing is said now, not after the long part.
    inno = find_inno() if SYSTEM == "windows" and not wanted.app_only else None
    if SYSTEM == "windows" and not wanted.app_only and not inno:
        sys.exit("The installer needs Inno Setup: winget install JRSoftware.InnoSetup.7 (make app does without it).")
    DIST.mkdir(exist_ok=True)
    if SYSTEM == "macos":
        key = mac_signing.signing_key()
        if key is None:
            unsigned = (
                f"Note: signed only for trying out, because {mac_signing.KEY_FILE} is not there. To macOS every such "
                "build is another app, so each update asks for the microphone again. Make the key once: make signing-key"
            )
        app = build_mac(ver, wanted.bundle_id, key)
        print(try_out(app / "Contents" / "MacOS" / APP_NAME))
        made = [app] if wanted.app_only else [app, make_dmg(app, ver, release=key is not None)]
    elif SYSTEM == "windows":
        app = build_windows(ver)
        print(try_out(app / f"{APP_NAME}.exe"))
        made = [app]
        if not wanted.app_only:
            made += [make_setup(inno, ver), packed(app, f"{APP_NAME}-{ver}-windows-x64", "zip")]
    else:
        app = build_linux(ver)
        print(try_out(app / APP_NAME))
        made = [app]
        if not wanted.app_only:
            if shutil.which("dpkg-deb"):
                made.append(make_deb(app, ver))
            else:
                print("No .deb: dpkg-deb is missing. Debian and Ubuntu have it.", file=sys.stderr)
            made.append(packed(app, f"{APP_NAME}-{ver}-linux-{platform.machine()}", "gztar"))
    print("Built:", *(f"  {one.relative_to(PROJECT)} ({size_of(one)})" for one in made), sep="\n")
    if unsigned:
        print(unsigned, file=sys.stderr)


if __name__ == "__main__":
    main()
