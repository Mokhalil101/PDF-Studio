"""PDF Studio entry point."""
import multiprocessing
import sys


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from app.core import theme_manager
    from app.core.application import AppContext
    from app.core.logger import get_logger
    from app.ui.main_window import MainWindow
    from config.settings import APP_NAME, APP_VERSION, RESOURCES

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(RESOURCES / "images" / "app.png")))
    theme_manager.load_fonts()
    log = get_logger()
    sys.excepthook = lambda t, v, tb: log.error("unhandled %s", t.__name__, exc_info=(t, v, tb))
    try:
        ctx = AppContext()
    except Exception as exc:
        log.error("startup failed: %s", type(exc).__name__)
        QMessageBox.critical(None, APP_NAME, f"PDF Studio could not start: {exc}")
        return 1
    window = MainWindow(ctx)
    window.show()
    if "--smoke-test" in sys.argv:          # used by the build script
        return smoke_test(app, window, ctx)
    for arg in sys.argv[1:]:
        if arg.lower().endswith(".pdf"):
            QTimer.singleShot(0, lambda p=arg: window.open_in_editor(p))
    return app.exec()


def smoke_test(app, window, ctx):
    """Open every page and run one real job in a worker process; exit code 0 means success."""
    import tempfile
    import time
    from pathlib import Path

    import pymupdf

    from app.ui.sidebar import PAGES
    from app.utils.workers import operation_job

    for key, _, _ in PAGES:
        window.show_page(key)
        app.processEvents()
    with tempfile.TemporaryDirectory() as tmp:
        source = str(Path(tmp) / "smoke.pdf")
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "smoke test")
        doc.save(source)
        doc.close()
        job = operation_job("watermark", [source], {"text": "اختبار OK"}, tmp)
        deadline = time.time() + 90
        while time.time() < deadline:
            for event in job.events():
                if event[0] == "done":
                    print("SMOKE OK", flush=True)
                    return 0
                if event[0] == "error":
                    print("SMOKE FAILED", event[1], flush=True)
                    return 1
            time.sleep(0.05)
    print("SMOKE TIMEOUT", flush=True)
    return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
