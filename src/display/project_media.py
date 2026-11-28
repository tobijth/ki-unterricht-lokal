"""Projektmedien im Hintergrund laden; Dateisystemänderungen gebündelt übernehmen."""

from copy import deepcopy
from uuid import uuid4

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from display.worker import Worker
from ki_local.annotations import annotation_status
from ki_local.media import scan_project_media
from ki_local.project import now


class ProjectMedia(QObject):
    updated = Signal(object)
    changed = Signal()
    failed = Signal(str)
    areas_changed = Signal(object)
    missing_roots = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = None
        self.worker = None
        self.pending_scan = False
        self.watcher = QFileSystemWatcher(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.watcher.directoryChanged.connect(self.request_scan)
        self.watcher.fileChanged.connect(self.request_scan)
        self.timer.timeout.connect(self.start_next)

    def set_project(self, project):
        self.timer.stop()
        self.project = project
        self.pending_scan = bool(project)
        if paths := self.watcher.directories() + self.watcher.files():
            self.watcher.removePaths(paths)
        if self.worker:
            self.worker.requestInterruption()
        if project:
            self.timer.start(0)

    def request_scan(self, *_):
        self.pending_scan = bool(self.project)
        self.timer.start()

    def start_next(self):
        if self.worker or not self.project:
            return
        if not self.pending_scan:
            return
        self.pending_scan = False
        project = self.project
        roots = deepcopy(project.data.get("media_roots", []))

        def work():
            return scan_project_media(project.folder, roots, worker.isInterruptionRequested)

        worker = Worker(work, self)
        self.worker = worker
        worker.succeeded.connect(lambda result: self.apply_result(project, roots, result))
        worker.failed.connect(
            lambda message: (
                self.failed.emit(message)
                if self.project is project and not worker.isInterruptionRequested()
                else None
            )
        )
        worker.finished.connect(self.finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def apply_result(self, project, roots, result):
        if self.project is not project:
            return
        if roots != project.data.get("media_roots", []):
            self.request_scan()
            return
        previous = deepcopy(project.data.get("media", []))
        project.data.setdefault("media", [])
        by_path = {
            (record.get("root_id"), record["path"]): record for record in project.data["media"]
        }
        records = []
        for entry in result["entries"]:
            reference = entry["path"]
            key = (entry["root_id"], reference)
            record = by_path.get(key)
            if record is None:
                record = {"id": uuid4().hex, "path": reference, "added_at": now()}
                project.data["media"].append(record)
                by_path[key] = record
            record.update(entry)
            document = project.data.get("annotations", {}).get(record["id"])
            if document is not None:
                record["annotation"] = annotation_status(document)
            records.append(record)
        if previous != project.data["media"]:
            self.changed.emit()
        paths = {str(path) for path in result["directories"]}
        watched = set(self.watcher.directories())
        if removed := watched - paths:
            self.watcher.removePaths(sorted(removed))
        if added := paths - watched:
            self.watcher.addPaths(sorted(added))
        files = {str(path) for path in result["watched_files"]}
        watched_files = set(self.watcher.files())
        if removed := watched_files - files:
            self.watcher.removePaths(sorted(removed))
        if added := files - watched_files:
            self.watcher.addPaths(sorted(added))
        self.areas_changed.emit(result["areas"])
        self.updated.emit(records)
        self.missing_roots.emit(result["missing_roots"])

    def finished(self):
        self.worker = None
        if self.pending_scan:
            self.timer.start(0)

    def shutdown(self):
        self.timer.stop()
        self.pending_scan = False
        if self.worker:
            self.worker.requestInterruption()
            return self.worker.wait(5000)
        return True
