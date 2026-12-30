# Building AI Visual Editor 3 on Windows

Use a clean checkout and a full 64-bit CPython 3.13 installation. The portable ZIP is the simplest source for the isolated legacy runtime and the two media tools.

1. Copy the extracted release's `classico/runtime/` and `tools/` into the corresponding folders at the repository root. Keep the checked-in Python sources. The legacy runtime runs the 2.38 text formatter and includes Python 3.10, Tk, Pillow and tkinterdnd2.
2. Run the following in PowerShell at the repository root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Sviluppo\requirements-core.txt
Set-Location Sviluppo
..\.venv\Scripts\python.exe -B editor.py
```

For tests, set `$env:QT_QPA_PLATFORM='offscreen'` and run `..\.venv\Scripts\python.exe -B -m unittest -q`. Unset the variable before using the graphical application.

## Packaging

The Windows builder uses .NET Framework 4.x csc.exe. From Sviluppo, run `rc_build.py build` with the virtual environment Python. Inspect the clean staging directory under Release-private. Include LICENSE, THIRD_PARTY.md and the GPL and LGPL texts, and record the bundled FFmpeg version and build options in FFmpeg-build.txt. Run `rc_build.py pack` and `rc_smoke.py` with the same interpreter. Use a fresh staging directory for every build. Never package a working installation.

Development runs leave the official feed blank. The release builder inserts the project's public key and feed URL. Fork maintainers should replace both with their own before distributing builds. The private key is never part of the checkout. See [the signing guide](Sviluppo/SDK/UPDATES.md).
