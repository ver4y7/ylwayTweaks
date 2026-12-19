#!/usr/bin/env python3
"""
Build script for ylwayTweaks.elyx:
1. Compiles java/com/ylway/tweaks/*.java with javac --release 11
2. Converts .class files to classes.dex with d8 --min-api 26
3. Bundles classes.dex + msl.dex + pillstack.dex + Python package + Elyx strings
   into build/ylwayTweaks.elyx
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
    if not java_files:
        print("ERROR: No Java sources found!")
        sys.exit(1)

    run([
        javac_bin, "--release", "11", "-encoding", "UTF-8",
        "-cp", android_jar,
        "-d", CLASSES,
        *java_files,
    ])

    class_files = sorted(CLASSES.rglob("*.class"))
    run([
        d8_bin, "--min-api", "26",
        "--lib", android_jar,
        "--output", DEX_DIR,
        *class_files,
    ])

    dex_path = DEX_DIR / "classes.dex"
    if not dex_path.exists():
        raise RuntimeError("d8 did not produce classes.dex")

    # Quick Python syntax check across all sources
    for pyf in sorted((ROOT / "python").rglob("*.py")):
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
            "ylwayTweaks/src/ylway_pkg/modules/",
            "ylwayTweaks/strings/",
        ):
            zi = zipfile.ZipInfo(d)
            zi.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(zi, b"")

        zf.write(ROOT / "refmap.yml", "refmap.yml")
        zf.write(ROOT / "metainfo.yml", "ylwayTweaks/meta.yml")
        zf.write(dex_path, "ylwayTweaks/res/classes.dex")

        # Bundled lazy sub-DEXes
        for sub_dex in sorted((ROOT / "assets" / "dex").glob("*.dex")):
            zf.write(sub_dex, f"ylwayTweaks/res/{sub_dex.name}")

        # Bundled Google Photo Picker assets (so standalone plugin can be deleted safely!)
        gpp_root = ROOT / "assets" / "gpp"
        if gpp_root.is_dir():
            for gf in sorted(gpp_root.rglob("*")):
                if gf.is_file() and "__pycache__" not in gf.parts:
                    rel = gf.relative_to(gpp_root).as_posix()
                    zf.write(gf, f"ylwayTweaks/res/gpp/{rel}")

        # Elyx built-in localization files
        for yml in sorted((ROOT / "assets").glob("strings_*.yml")):
            zf.write(yml, f"ylwayTweaks/strings/{yml.name}")

        # Top-level Elyx entrypoint stub importing unique package ylway_pkg
        zf.writestr("ylwayTweaks/src/main.py", entry_stub.encode("utf-8"))

        # Python modules under unique package ylway_pkg (zero relative-import issues!)
        for pyf in sorted((ROOT / "python").rglob("*.py")):
            rel = pyf.relative_to(ROOT / "python").as_posix()
            zf.write(pyf, f"ylwayTweaks/src/ylway_pkg/{rel}")

    size_kb = OUT_ELYX.stat().st_size / 1024.0
    print(f"BUILD SUCCESS: {OUT_ELYX} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
