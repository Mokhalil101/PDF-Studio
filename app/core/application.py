"""Application context: services, settings and the background job controller."""
from PySide6.QtCore import QObject, QTimer, Signal

from app.ai.chat_service import ChatStore
from app.automation.workflow_models import WorkflowStore
from app.core.language_manager import tr, tr_error
from app.core.settings_manager import SettingsManager
from app.database.database import Database
from app.services.history_service import HistoryService
from app.services.library_service import LibraryService


class JobController(QObject):
    """Polls worker processes, records history and raises notifications. Outlives UI rebuilds."""
    notified = Signal()

    def __init__(self, history):
        super().__init__()
        self.history = history
        self.active = []      # [job, title, sources, listener, on_done]
        self.notifications = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(80)

    def track(self, job, title, sources, listener=None, on_done=None):
        self.active.append([job, title, list(sources), listener, on_done])
        self.notified.emit()

    def poll(self):
        for entry in list(self.active):
            job, title, sources, listener, on_done = entry
            for event in job.events():
                kind = event[0]
                if kind == "progress":
                    self._call(listener, *event)
                    continue
                self.active.remove(entry)
                if kind == "error":
                    self.history.record(title, sources, [], "failed", job.duration, event[1])
                    self.notify(f"{tr(title)}: {tr_error(event[1])}")
                    self._call(listener, *event)
                else:
                    _, value, notes, text = event
                    outputs = [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
                    status, error = "success", ""
                    if isinstance(value, list) and value and isinstance(value[0], dict) and "source" in value[0]:
                        outputs = [r["output"] for r in value if r["output"]]
                        errors = [r["error"] for r in value if r["error"]]
                        if errors:
                            status, error = ("partial" if outputs else "failed"), "; ".join(errors)
                    self.history.record(title, sources, outputs, status, job.duration, error)
                    self.notify(f"{tr(title)}: {tr('Completed')}")
                    self._call(listener, "done", value, notes, text)
                    self._call(on_done, value, notes, text)
                break

    @staticmethod
    def _call(fn, *args):
        if fn:
            try:
                fn(*args)
            except RuntimeError:
                pass  # the widget was rebuilt while the job was running

    def cancel(self, job):
        for entry in list(self.active):
            if entry[0] is job:
                self.active.remove(entry)
                job.cancel()
                self.history.record(entry[1], entry[2], [], "cancelled", job.duration)
                self._call(entry[3], "cancelled")
                self.notified.emit()

    def cancel_all(self):
        for entry in list(self.active):
            self.cancel(entry[0])

    def notify(self, text):
        self.notifications = [text, *self.notifications][:20]
        self.notified.emit()


class AppContext:
    def __init__(self):
        self.settings = SettingsManager()
        self.db = Database()
        self.history = HistoryService(self.db, self.settings)
        self.library = LibraryService(self.db)
        self.workflows = WorkflowStore(self.db)
        self.chats = ChatStore(self.db)
        self.jobs = JobController(self.history)
        self.state = {}       # survives language switches

    def ai_config(self):
        return dict(self.settings.values)

    def ai_offline(self):
        from app.ai.ai_provider import make_provider
        provider = make_provider(self.settings.values)
        return None if provider is None else provider.offline

    def engine_params(self, params):
        return {**params, "tesseract_path": self.settings.get("tesseract_path"),
                "libreoffice_path": self.settings.get("libreoffice_path")}
