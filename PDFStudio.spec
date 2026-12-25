# PyInstaller configuration (one-folder build: faster start, no unpacking to temp)
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

hidden = collect_submodules("app") + collect_submodules("config") + collect_submodules("keyring.backends")
hidden += collect_submodules("pyhanko.sign") + collect_submodules("pyhanko.pdf_utils")
datas = [("resources", "resources")] + copy_metadata("keyring")
datas += collect_data_files("docx") + collect_data_files("pptx") + collect_data_files("tzdata")
datas += collect_data_files("pyhanko") + collect_data_files("pyhanko_certvalidator")

a = Analysis(["main.py"], pathex=["."], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "pytest", "PyInstaller", "matplotlib", "IPython",
                       "PySide6.QtQml", "PySide6.QtQuick", "onnxruntime", "pymupdf4llm"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PDFStudio", console=False,
          icon="resources/images/app.ico", upx=False)

# Parts of the libraries that the app never loads
DROP = ("opencv_videoio_ffmpeg", "opengl32sw", "PySide6/translations", "_avif", "Qt6Pdf", "Qt6Quick", "Qt6Qml")
keep = lambda entry: not any(d in entry[0].replace("\\", "/") for d in DROP)
coll_binaries = [b for b in a.binaries if keep(b)]
coll_datas = [d for d in a.datas if keep(d)]
coll = COLLECT(exe, coll_binaries, coll_datas, name="PDFStudio")
