"""Create a source archive without environments, user settings or build caches."""
from pathlib import Path
import hashlib
import zipfile


def main():
    root = Path(__file__).resolve().parents[1]
    output = root/"dist"
    output.mkdir(exist_ok=True)
    selected = []
    for folder in ("monitor", "tools", "tests", "assets"):
        for path in (root/folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".log", ".pyc"):
                selected.append(path)
    for name in ("main.py", "README.md", "THIRD_PARTY_NOTICES.md", "requirements.txt",
                 "requirements-build.txt", "requirements-lock.txt", "build.ps1",
                 "LieDetectorMonitor.spec", ".gitignore"):
        selected.append(root/name)
    selected += [root/"reports"/"RELEASE_VALIDATION.md", root/"reports"/"ui_v1_1.png"]
    target = output/"LieDetectorMonitor-source.zip"
    with zipfile.ZipFile(target,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for path in sorted(selected):
            archive.write(path,"LieDetectorMonitor-source/"+path.relative_to(root).as_posix())
    checksums=[]
    for path in (target, output/"LieDetectorMonitor-portable.zip",
                 output/"LieDetectorMonitor-standalone.exe",
                 output/"LieDetectorMonitor"/"LieDetectorMonitor.exe"):
        checksums.append(hashlib.sha256(path.read_bytes()).hexdigest()+"  "+path.relative_to(output).as_posix())
    (output/"SHA256SUMS.txt").write_text("\n".join(checksums)+"\n",encoding="utf-8")
    print(f"Source archive: {target} ({len(selected)} files)")


if __name__ == "__main__":main()
