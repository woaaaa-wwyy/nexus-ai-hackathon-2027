"""Check the frozen worker and write build metadata, notices and checksums."""
import hashlib
import json
import platform
import re
import sqlite3
import ssl
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

root=Path(sys.argv[1])
version=sys.argv[2]
archive=CArchiveReader(str(root/"desktop/worker/deal-worker.exe"))
name=next(n for n in archive.toc if n.startswith("PYZ"))
modules=sorted(archive.open_embedded_archive(name).toc)
own=[m for m in modules if re.match(r"(agent|core|scripts|deal_|config|main|xianyu|qq|wecom|session|monitor)",m)]
allowed={"agent","agent.deal_authority","agent.deal_lab","agent.deal_port","agent.guard","agent.pricing",
         "core","core.authority_gate","deal_routes"}
if extra:=set(own)-allowed:
    raise SystemExit(f"Unexpected project modules in the offline worker: {sorted(extra)}")
if missing:=allowed-{"agent","core"}-set(own):
    raise SystemExit(f"Missing project modules: {sorted(missing)}")

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()
if git("status","--porcelain"):
    raise SystemExit("Commit the source first so the package can name its exact commit")
def npm(pkg,base=Path("node_modules")):
    return json.loads((base/pkg/"package.json").read_text(encoding="utf-8"))["version"]
openssl=ssl.OPENSSL_VERSION
if "3.5.8" not in openssl or platform.python_version()!="3.12.14":
    raise SystemExit("Review the bundled OpenSSL and libffi notices for this Python build")
info={
    "version":version,
    "source_commit":git("rev-parse","HEAD"),
    "status":"Unsigned local demo with synthetic data. Not production audited.",
    "language_model":"not included",
    "entry":"Start.cmd -> runtime/electron.exe -> desktop/scripts/offline.cjs -> desktop/worker/deal-worker.exe",
    "runtime":{
        "CPython":platform.python_version(),"sqlite":sqlite3.sqlite_version,"ssl":openssl,
        "electron":npm("electron"),"react":npm("react"),"react-dom":npm("react-dom"),
        "scheduler":npm("scheduler",Path("node_modules/react-dom").resolve().parent),
        "tailwindcss":npm("tailwindcss"),"vite":npm("vite"),
    },
    "python_build_environment":dict(sorted((d.metadata["Name"],d.version) for d in distributions())),
    "project_modules":own,
    "frozen_modules":modules,
}
(root/"BUILD.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf-8",newline="\n")
(root/"THIRD-PARTY.txt").write_text(f"""{version} | unsigned, local synthetic data only.
Electron: runtime/LICENSE and runtime/LICENSES.chromium.html (Chromium and bundled components).
React, React DOM, Scheduler, Tailwind CSS: licenses/*.txt.
CPython and Python build dependency notices: licenses/ including setuptools-vendor.
Build-time notices may include components not loaded at runtime. See BUILD.json.
OpenSSL 3.5.8: https://github.com/openssl/openssl/blob/openssl-3.5.8/LICENSE.txt
libffi notice per CPython 3.12.14 Windows build recipe: https://github.com/libffi/libffi/blob/v3.4.4/LICENSE
SQLite is public domain. Windows runtime DLLs remain subject to applicable Microsoft redistribution terms.
The bundled certifi cacert.pem is a public CA bundle, not a private key.
No production or legal clearance is claimed. Use only fictitious messages.
""",encoding="utf-8",newline="\n")
lines=[f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}"
       for p in sorted(root.rglob("*")) if p.is_file()]
(root/"SHA256SUMS.txt").write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
print(f"{version}: {len(lines)} files, {len(own)} project modules")
