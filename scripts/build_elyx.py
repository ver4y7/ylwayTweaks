#!/usr/bin/env python3
"""
Build script for the SLIM ylwayTweaks Store Loader (v0.1):
1. Compiles java/com/ylway/tweaks/*.java -> classes.dex
2. Syntax-checks loader Python sources (config, i18n, github_sync, ui_m3, main)
3. Bundles ONLY the loader (ZERO baked-in local tweaks!) into build/ylwayTweaks.elyx
   All tweaks are downloaded from github.com/ver4y7/ylwayTweaks Catalog!
"""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
CLASSES = BUILD / "classes"
DEX_DIR = BUILD / "dex"
OUT_ELYX = BUILD / "ylwayTweaks.elyx"

DEFAULT_SDK = Path("/home/ver4y/plugins/_sdk")
DEFAULT_JAVAC = Path("/home/ver4y/.local/share/mise/installs/java/17/bin/javac")

LOADER_FILES = ["__init__.py", "config.py", "github_sync.py", "i18n.py", "ui_m3.py", "main.py"]


def run(cmd):
    print(">>", " ".join(str(c) for c in cmd))
    subprocess.check_call([str(c) for c in cmd])


def main():
    android_jar = Path(os.environ.get("ANDROID_JAR", str(DEFAULT_SDK / "android.jar")))
    d8_bin = Path(os.environ.get("D8_BIN", str(DEFAULT_SDK / "d8")))
    javac_bin = Path(os.environ.get("JAVAC_BIN", str(DEFAULT_JAVAC if DEFAULT_JAVAC.exists() else "javac")))

    if not android_jar.exists():
        print(f"ERROR: android.jar not found at {android_jar}")
        sys.exit(1)

    if BUILD.exists():
        shutil.rmtree(BUILD)
    CLASSES.mkdir(parents=True)
    DEX_DIR.mkdir(parents=True)

    java_files = sorted((ROOT / "java").rglob("*.java"))
    run([javac_bin, "--release", "11", "-encoding", "UTF-8", "-cp", android_jar, "-d", CLASSES, *java_files])

    class_files = sorted(CLASSES.rglob("*.class"))
    run([d8_bin, "--min-api", "26", "--lib", android_jar, "--output", DEX_DIR, *class_files])

    dex_path = DEX_DIR / "classes.dex"
    if not dex_path.exists():
        raise RuntimeError("d8 did not produce classes.dex")

    for name in LOADER_FILES:
        pyf = ROOT / "python" / name
        run([sys.executable, "-m", "py_compile", pyf])

    if OUT_ELYX.exists():
        OUT_ELYX.unlink()

    entry_stub = (
        "# -*- coding: utf-8 -*-\n"
        "from .ylway_pkg.main import (\n"
        "    YiwayTweaksPlugin, plugin,\n"
        "    __id__, __name__, __description__, __author__, __version__,\n"
        "    __app_version__, __sdk_version__,\n"
        ")\n"
    )

    with zipfile.ZipFile(OUT_ELYX, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for d in (
            "ylwayTweaks/",
            "ylwayTweaks/res/",
            "ylwayTweaks/src/",
            "ylwayTweaks/src/ylway_pkg/",
            "ylwayTweaks/strings/",
        ):
            zi = zipfile.ZipInfo(d)
            zi.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(zi, b"")

        zf.write(ROOT / "refmap.yml", "refmap.yml")
        zf.write(ROOT / "metainfo.yml", "ylwayTweaks/meta.yml")
        zf.write(dex_path, "ylwayTweaks/res/classes.dex")

        for yml in sorted((ROOT / "assets").glob("strings_*.yml")):
            zf.write(yml, f"ylwayTweaks/strings/{yml.name}")

        zf.writestr("ylwayTweaks/src/main.py", entry_stub.encode("utf-8"))
        for name in LOADER_FILES:
            zf.write(ROOT / "python" / name, f"ylwayTweaks/src/ylway_pkg/{name}")

    print(f"BUILD SUCCESS (SLIM LOADER v0.1): {OUT_ELYX} ({OUT_ELYX.stat().st_size / 1024.0:.1f} KB)")


if __name__ == "__main__":
    main()
