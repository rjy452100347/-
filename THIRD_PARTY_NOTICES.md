# Third-party notices

## Adapted Maple capture and preview patterns

`monitor/capture.py` and the capacity-one mailbox in `monitor/core.py` were adapted from the user-provided Maple project:

- `maple/src/input/GameWindowCapturor.py`
- `maple/src/visualization.py`
- `maple/docs/GAME_WINDOW_CAPTURE_AND_MONITORING.md`

Original license:

MIT License

Copyright (c) 2025 Ken Yu

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Runtime components

The portable build bundles Python, NumPy, OpenCV, PySide6 Essentials/Qt,
shiboken6, windows-capture and pywin32. Their licenses remain applicable.
Qt libraries are dynamically loaded from `_internal/PySide6`.
Dependency license files are copied to `licenses` by the build script.
The standalone executable embeds the same notices and dynamically loaded
libraries; PyInstaller extracts them to its temporary runtime directory.
The folder distribution and build scripts are provided alongside it.
PyInstaller's bootloader is distributed under its stated distribution exception.

- Python: https://docs.python.org/3/license.html
- NumPy: https://github.com/numpy/numpy
- OpenCV: https://github.com/opencv/opencv
- PySide/Qt: https://doc.qt.io/qtforpython-6/licenses.html
- windows-capture: https://github.com/NiiightmareXD/windows-capture
- pywin32: https://github.com/mhammond/pywin32
- PyInstaller: https://pyinstaller.org/en/stable/license.html

## Reference assets

Image templates were cropped from the user's local reference videos solely to
recognize their fixed UI. Source hashes and timestamps are recorded in
`assets/templates.json`. These UI images remain the property of their respective
owners. The notification WAV is generated mathematically by `tools/build_assets.py`.
System fonts are loaded from Windows and are not redistributed in this package.
