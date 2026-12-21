"""Create fresh candidates, verify an existing one or promote it locally without rebuilding."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
V = re.search(r'TARGET = "([0-9.]+)"', (ROOT / "pop/__init__.py").read_text(encoding="utf8"))[1]
SETUP = f"POP-Setup-v{V}.exe"
ZIP = f"POP-Portable-v{V}.zip"
SUMS = "SHA256SUMS.txt"


def need(ok, msg):
    if not ok:
        raise SystemExit(msg)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def files(folder):
    items = {}
    for f in sorted(folder.rglob("*")):
        need(not f.is_symlink() and not f.is_junction(), "Unexpected link")
        if f.is_file():
            items[f.relative_to(folder).as_posix()] = digest(f)
    return items


def checks(folder):
    return "".join(f"{digest(folder / name)}  {name}\n" for name in (SETUP, ZIP))


def verify(folder):
    need(
        not folder.is_symlink() and not folder.is_junction() and folder.parent == RELEASE,
        "Invalid directory",
    )
    need(
        {p.name for p in folder.iterdir()}
        == {SETUP, ZIP, SUMS, "BUILD.json", "POP", "owned.sha256"},
        "Unexpected candidate contents",
    )
    data = json.loads((folder / "BUILD.json").read_bytes())
    need(data["version"] == V, "Version mismatch")
    need(
        (folder / SUMS).read_bytes() == checks(folder).encode("ascii")
        and data["sums"] == digest(folder / SUMS),
        "Bad SHA-256",
    )
    payload = files(folder / "POP")
    need(
        data["files"] == payload and data["owned"] == digest(folder / "owned.sha256"),
        "Modified candidate",
    )
    with ZipFile(folder / ZIP) as z:
        need(len(z.namelist()) == len(payload) and not z.testzip(), "Bad ZIP")
        for name, h in payload.items():
            need(hashlib.sha256(z.read("POP/" + name)).hexdigest() == h, "ZIP mismatch " + name)
    print("Verified", folder.name, len(payload), "files\n" + checks(folder))


def build():
    need(sys.version_info[:3] == (3, 12, 16) and sys.maxsize > 2**32, "Use Python 3.12.16 x64")
    for row in (ROOT / "requirements-build.txt").read_text().splitlines():
        name, v = row.split("==")
        need(version(name) == v, "Dependency mismatch: " + name)
    ui = ROOT / "ui"
    npm = json.loads((ui / "package-lock.json").read_bytes())["packages"]
    for name in ("react", "react-dom", "scheduler", "lucide-react", "typescript", "vite"):
        dep = "node_modules/" + name
        need(
            json.loads((ui / dep / "package.json").read_bytes())["version"] == npm[dep]["version"],
            name,
        )
    compiler = os.getenv("ISCC") or shutil.which("ISCC.exe")
    need(compiler, "Set ISCC to Inno Setup 6.7+'s ISCC.exe")
    subprocess.run(["node", "node_modules/typescript/bin/tsc", "--noEmit"], cwd=ui, check=True)
    subprocess.run(["node", "node_modules/vite/bin/vite.js", "build"], cwd=ui, check=True)
    folder = RELEASE / ("Candidate-" + V + "-" + uuid4().hex)
    folder.mkdir()
    print("Building", folder.name, flush=True)
    env = dict(
        os.environ,
        PATH=os.pathsep.join([os.environ["SystemRoot"] + "\\System32", os.environ["SystemRoot"]]),
        PYINSTALLER_CONFIG_DIR=str(ROOT / "build/pyi"),
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "PyInstaller",
            "--clean",
            "--distpath",
            str(folder),
            "--workpath",
            str(ROOT / "build/release"),
            "--log-level",
            "WARN",
            "scripts/pop.spec",
        ],
        env=env,
        check=True,
    )
    app = folder / "POP"
    need(files(ui / "dist") == files(app / "_internal/ui/dist"), "UI mismatch")
    for n in ("LICENSE", "THIRD_PARTY_NOTICES.md", "CHANGELOG.md"):
        shutil.copyfile(ROOT / n, app / n)
    shutil.copytree(ROOT / "licenses", app / "licenses")
    shutil.copyfile(ROOT / "docs/USER_GUIDE.md", app / "사용안내.md")
    payload = files(app)
    names = [
        re.sub(r"(/assets/index-)[a-zA-Z0-9_-]+(\.(?:js|css))$", r"\1HASH\2", k) for k in payload
    ]
    expected = ROOT / "scripts/distribution.txt"
    (folder / "inventory.txt").write_text(
        "\n".join(sorted(names)) + "\n", encoding="utf8", newline="\n"
    )
    need(
        expected.exists() and sorted(names) == expected.read_text(encoding="utf8").splitlines(),
        "Review distribution.txt against inventory.txt",
    )
    (folder / "inventory.txt").unlink()
    for name in payload:
        need(
            not re.search(
                r"(?i)\.(sqlite.*|db|log|popbak|pyc|tmp|pdb|map|env|pem|key|pfx|bak)$|^WebView2/|(^|/)(\.dev|\.test|node_modules|backups|exports)(/|$)",
                name,
            ),
            name,
        )
        if Path(name).suffix in (
            ".dll",
            ".pyd",
            ".exe",
            ".js",
            ".json",
            ".md",
            ".txt",
            ".css",
            ".html",
        ):
            content = (app / name).read_bytes().lower()
            for private in (str(ROOT), str(Path.home())):
                need(
                    all(
                        private.lower().encode(enc) not in content for enc in ("utf-8", "utf-16le")
                    ),
                    "Local path in " + name,
                )
    with ZipFile(folder / ZIP, "x", ZIP_DEFLATED) as z:
        for name in payload:
            z.write(app / name, "POP/" + name)
    manifest = folder / "owned.sha256"
    manifest.write_text(
        "".join(
            h + "  " + str(Path(k)) + "\n"
            for k, h in payload.items()
            if k.startswith(("_internal/", "licenses/"))
        ),
        encoding="utf8",
        newline="\n",
    )
    subprocess.run(
        [
            compiler,
            "/Q",
            "/DVersion=" + V,
            "/DCandidate=" + str(folder),
            "/DPayload=" + str(app),
            "/DManifest=" + str(manifest),
            "scripts/installer.iss",
        ],
        check=True,
    )
    (folder / SUMS).write_bytes(checks(folder).encode("ascii"))
    data = dict(
        version=V,
        files=payload,
        sums=digest(folder / SUMS),
        owned=digest(manifest),
        inputs={
            k: digest(ROOT / k)
            for k in [
                "ui/package-lock.json",
                "requirements-build.txt",
                "scripts/pop.spec",
                "scripts/installer.iss",
                "scripts/release.py",
            ]
        },
    )
    (folder / "BUILD.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    verify(folder)


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--build", action="store_true")
    g.add_argument("--verify")
    g.add_argument("--promote")
    args = parser.parse_args()
    RELEASE.mkdir(exist_ok=True)
    need(RELEASE.resolve() == RELEASE and not RELEASE.is_junction(), "Unexpected release folder")
    if args.build:
        build()
        return
    name = args.verify or args.promote
    need(
        re.fullmatch("Candidate-" + re.escape(V) + "-[0-9a-f]{32}", name)
        or args.verify == "Current",
        "Invalid candidate",
    )
    folder = RELEASE / name
    verify(folder)
    if args.promote:
        current = RELEASE / "Current"
        archive = RELEASE / "Archive"
        archive.mkdir(exist_ok=True)
        need(archive.resolve() == archive and not archive.is_junction(), "Invalid archive")
        previous = archive / uuid4().hex
        if current.exists():
            need(
                not current.is_symlink()
                and not current.is_junction()
                and (current / "BUILD.json").is_file(),
                "Unknown Current",
            )
            current.rename(previous)
        try:
            folder.rename(current)
        except Exception:
            if previous.exists():
                previous.rename(current)
            raise
        print("Promoted locally", current)


if __name__ == "__main__":
    main()
