"""Collect license notices from the actual build environment."""
import sys
from pathlib import Path
from shutil import copyfile

out=Path(sys.argv[1])/"licenses"
out.mkdir()
copyfile(Path(sys.base_prefix)/"LICENSE.txt", out/"Python.txt")
for pkg in ("react","react-dom","tailwindcss"):
    copyfile(Path("node_modules")/pkg/"LICENSE",out/(pkg+".txt"))
# pnpm keeps the transitive dependency next to react-dom's real location.
scheduler=(Path("node_modules/react-dom").resolve().parent/"scheduler"/"LICENSE")
copyfile(scheduler, out/"scheduler.txt")
for src in Path(__file__).with_name("portable-licenses").glob("*.txt"):
    copyfile(src,out/src.name)
vendor=Path(sys.prefix,"Lib","site-packages","setuptools","_vendor")
for src in vendor.glob("*.dist-info/**/*"):
    if src.is_file() and src.name.lower().startswith(("license","copying","notice")):
        dst=out/"setuptools-vendor"/src.relative_to(vendor)
        dst.parent.mkdir(exist_ok=True,parents=True)
        copyfile(src,dst)
for pkgdir in Path(sys.prefix,"Lib","site-packages").glob("*.dist-info"):
    for src in pkgdir.rglob("*"):
        if src.is_file() and src.name.lower().startswith(("license","copying","notice")):
            dst=out/src.relative_to(pkgdir.parent)
            dst.parent.mkdir(exist_ok=True,parents=True)
            copyfile(src,dst)
