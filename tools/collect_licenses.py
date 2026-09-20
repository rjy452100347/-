"""Copy installed runtime notices into the portable directory."""
import importlib.metadata as metadata
import json
from pathlib import Path
import shutil
import sys


def main():
    destination = Path(sys.argv[1]) / "licenses"
    destination.mkdir(parents=True, exist_ok=True)
    packages = ("numpy", "opencv-python", "PySide6-Essentials", "shiboken6",
                "windows-capture", "pywin32", "pyinstaller")
    manifest = []
    for name in packages:
        dist = metadata.distribution(name)
        files = []
        for relative in dist.files or []:
            basename = relative.name.lower()
            if basename.startswith(("license", "licence", "copying", "notice")):
                source = Path(dist.locate_file(relative))
                if not source.is_file(): continue
                safe_parts = [part for part in relative.parts if part not in ("..", ".")]
                target = destination / name / Path(*safe_parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                files.append(str(target.relative_to(destination)))
        manifest.append({"name":name,"version":dist.version,"files":files})
    for path in (Path(sys.base_prefix)/"LICENSE.txt",Path(sys.base_prefix)/"LICENSE"):
        if path.is_file(): shutil.copyfile(path, destination/"Python-LICENSE.txt");break
    (destination/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")


if __name__ == "__main__": main()
