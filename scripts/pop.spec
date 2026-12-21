# Windows x64 only. Same frozen tree for the setup program and portable archive.
from pathlib import Path
import sys, re
from PyInstaller.utils.win32 import versioninfo as vi

root = Path.cwd()
version = re.search(r'TARGET = "([0-9.]+)"', (root / "pop/__init__.py").read_text(encoding="utf8"))[
    1
]
parts = tuple(map(int, version.split("."))) + (0,)
fields = dict(
    CompanyName="BigHeadGDev",
    OriginalFilename="POP.exe",
    InternalName="POP",
    FileDescription="Personal Offline Planner",
    ProductName="Personal Offline Planner",
    FileVersion=version,
    ProductVersion=version,
    LegalCopyright="Copyright (c) 2026 BigHeadGDev",
)
metadata = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=parts, prodvers=parts, fileType=1),
    kids=[
        vi.StringFileInfo(
            [vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in fields.items()])]
        ),
        vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])]),
    ],
)
a = Analysis(
    [str(root / "desktop.py")],
    pathex=[str(root)],
    excludes=["setuptools", "playwright", "pytest", "psutil"],
    hiddenimports=[
        "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.lifespan.off",
    ],
    runtime_hooks=[str(root / "scripts/release_hook.py")],
    datas=[(str(root / "assets/pop.ico"), "assets"), (str(root / "ui/dist"), "ui/dist")],
)


def allowed(entry):
    dest, src, kind = entry
    path = Path(dest.lower())
    if (
        path.name.startswith(
            ("api-ms-win-", "ucrtbase.", "vcruntime", "msvcp", "webbrowserinterop.")
        )
        or path.suffix == ".jar"
        or "x86" in path.parts
        or path.name in {"polyfill.js", "python.runtime.xml"}
    ):
        return False
    if path.suffix in {".dll", ".pyd"} or kind in {"BINARY", "EXTENSION"}:
        if not any(
            Path(src).resolve().is_relative_to(Path(p).resolve())
            for p in (sys.prefix, sys.base_prefix)
        ):
            raise SystemExit("Unexpected binary origin: " + dest)
    return True


a.binaries = list(filter(allowed, a.binaries))
a.datas = list(filter(allowed, a.datas))
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="POP",
    console=False,
    version=metadata,
    upx=False,
    icon=[str(root / "assets/pop.ico")],
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="POP")
