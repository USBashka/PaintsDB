"""Package the built standalone EXE, synthetic data, docs and dependency notices."""
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED
import tomllib

root = Path(__file__).resolve().parents[1]
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
executable = root / "dist/PaintsDB.exe"
if not executable.is_file():
    raise SystemExit("Сначала выполните scripts/build.ps1")

payload = [(executable, "PaintsDB.exe")]
for name in ("README.md", "THIRD_PARTY_NOTICES.md"):
    payload.append((root / name, name))
for folder in ("docs", "skills", "licenses/Microsoft.Web.WebView2", "licenses/proxy_tools"):
    payload.extend((path, path.relative_to(root).as_posix())
                   for path in sorted((root / folder).rglob("*"))
                   if path.is_file() and path.suffix not in {".pyc", ".pyo"})
payload.append((root / "demo/Демонстрация.paintsdb", "demo/Демонстрация.paintsdb"))
payload.append((Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python/LICENSE.txt"))
for name in ("pywebview", "pythonnet", "clr_loader", "cffi", "pycparser", "bottle", "typing_extensions",
             "openpyxl", "et_xmlfile", "pyinstaller"):
    dist = distribution(name)
    notices = [p for p in dist.files if p.parts[0].endswith(".dist-info")
               and p.name.lower().startswith(("licen", "copying", "authors"))]
    if not notices:
        raise SystemExit(f"Отсутствует лицензия {name}")
    payload.extend((dist.locate_file(p), f"licenses/{name}/{p.name}") for p in notices)

archive = root / f"dist/PaintsDB-{version}-win-x64.zip"
with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
    for path, name in payload:
        bundle.write(path, name)
with ZipFile(archive) as bundle:
    broken = bundle.testzip()
    if broken:
        raise SystemExit(f"Неверная контрольная сумма в архиве: {broken}")

lines = [f"{sha256(path.read_bytes()).hexdigest()}  {path.name}"
         for path in (executable, archive)]
(root / "dist/SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="ascii")
print(archive)
print("\n".join(lines))
