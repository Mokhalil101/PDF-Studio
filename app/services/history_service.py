"""Operation history: names and paths only, never document content or passwords."""


class HistoryService:
    def __init__(self, db, settings):
        self.db, self.settings = db, settings

    def record(self, operation, sources, outputs, status, duration, error=""):
        if not self.settings.get("keep_history"):
            return
        self.db.execute("INSERT INTO history(operation,source,output,status,duration,error) VALUES(?,?,?,?,?,?)",
                        (operation, "\n".join(sources), "\n".join(outputs), status, round(duration, 2), error))

    def recent(self, limit=200):
        return self.db.query("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,))

    def activity(self, days=7):
        rows = self.db.query("SELECT date(created) d, COUNT(*) n FROM history WHERE created >= "
                             "date('now','localtime',?) GROUP BY d", (f"-{days - 1} day",))
        counts = {r["d"]: r["n"] for r in rows}
        import datetime as dt
        today = dt.date.today()
        return [(str(d), counts.get(str(d), 0)) for d in (today - dt.timedelta(i) for i in range(days - 1, -1, -1))]

    def clear(self):
        self.db.execute("DELETE FROM history")
