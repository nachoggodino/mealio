"""Download a pinned Alpine distribution at build time, never at runtime."""
import io
import tarfile
from pathlib import Path
from urllib.request import urlopen

VERSION = "3.14.9"
ROOT = Path(__file__).resolve().parents[1]
with urlopen(f"https://registry.npmjs.org/alpinejs/-/alpinejs-{VERSION}.tgz",timeout=30) as response:
    archive=io.BytesIO(response.read())
with tarfile.open(fileobj=archive,mode="r:gz") as package:
    target=ROOT/"app"/"static"
    target.mkdir(parents=True,exist_ok=True)
    (target/"alpine.min.js").write_bytes(package.extractfile("package/dist/cdn.min.js").read())
    license_name=next((m.name for m in package.getmembers() if m.name.lower().startswith("package/license") and m.isfile()),None)
    if license_name:
        (target/"alpine.LICENSE").write_bytes(package.extractfile(license_name).read())
