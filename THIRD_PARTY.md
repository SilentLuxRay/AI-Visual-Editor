# Included software

AI Visual Editor source is MIT licensed. Bundled dependencies retain their own licenses. The portable ZIP includes the Python runtime licenses and package notices in the runtime directories.

* CPython 3.13 and 3.10, Python Software Foundation. [Source releases](https://www.python.org/downloads/source/)
* PySide6 Essentials, Shiboken and Qt 6.12.1, The Qt Company and contributors. Qt libraries are loaded dynamically. See the included LGPL and GPL texts. [Qt for Python sources](https://download.qt.io/official_releases/QtForPython/) and [Qt sources](https://download.qt.io/official_releases/qt/6.12/6.12.1/). You may replace the shared libraries with compatible builds and debug those modifications.
* [Pillow](https://github.com/python-pillow/Pillow), [cryptography](https://github.com/pyca/cryptography), [cffi](https://github.com/python-cffi/cffi), [pycparser](https://github.com/eliben/pycparser), [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2).
* FFmpeg and FFprobe are separate unmodified executables from [Gyan Windows builds](https://www.gyan.dev/ffmpeg/builds/), essentials build 2026-06-15. Copyright the FFmpeg developers. GPL v3 or later. [Source at the build revision](https://github.com/FFmpeg/FFmpeg/archive/44d082edc87381d978e8588b148116b99fefdb43.tar.gz). Build configuration is included in FFmpeg-build.txt.
