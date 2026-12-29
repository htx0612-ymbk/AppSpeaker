"""Build the portable x64 archive from CPython 3.12 and Windows wheels."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
SHA = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def package(runtime):
    (runtime / "python312._pth").write_text("python312.zip\n.\n..\npackages\nimport site\n", encoding="ascii")
    with zipfile.ZipFile("AppSpeaker-Win11-x64.zip", "w", zipfile.ZIP_DEFLATED) as out:
        for file in runtime.rglob("*"):
            relative = file.relative_to(runtime)
            if not file.is_file() or "__pycache__" in relative.parts or relative.parts[:2] == ("packages", "bin"):
                continue
            out.write(file, "AppSpeaker/runtime/" + relative.as_posix())
        for name in ("Start.cmd", "Diagnose.cmd", "StopStartup.cmd", "speaker.py",
                     "bridge.py", "test_bridge.py", "Guide.txt", "windows.lock", "README.md"):
            out.write(name, "AppSpeaker/" + name)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        archive = path / "embed.zip"
        urllib.request.urlretrieve(URL, archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
            raise ValueError("Unexpected Python archive")
        runtime = path / "runtime"
        with zipfile.ZipFile(archive) as src:
            src.extractall(runtime)
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-compile", "--target",
                        str(runtime / "packages"), "--platform", "win_amd64", "--python-version",
                        "3.12", "--only-binary=:all:", "--no-deps", "-r", "windows.lock"], check=True)
        package(runtime)
