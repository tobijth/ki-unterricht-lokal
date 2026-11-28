"""YOLO-Training als separaten Prozess starten und den Fortschritt an Qt melden."""

import codecs
import json
import re
import sys
import unicodedata
from collections import deque
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from display.python_process import start_python_module
from ki_local.paths import OUTPUT
from yolo_models.runs import validate_model_name, write_run_status


class TrainingProcess(QObject):
    progress = Signal(object)
    log = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None, output=None, model_name=""):
        super().__init__(parent)
        self.model_name = validate_model_name(model_name)
        self.output = output or OUTPUT / "training"
        self.name = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
        if self.model_name:
            slug = unicodedata.normalize("NFKD", self.model_name).encode("ascii", "ignore").decode()
            slug = re.sub(r"[^A-Za-z0-9_-]+", "-", slug).strip("-_")[:48]
            self.name = f"{slug or 'modell'}-{self.name}"
        self.run_dir = self.output / self.name
        self.cancel_file = self.output / f".{self.name}.cancel"
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.process.started.connect(self.process_started)
        self.kill_timer = QTimer(self)
        self.kill_timer.setSingleShot(True)
        self.kill_timer.timeout.connect(self.process.kill)
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.buffer = ""
        self.last_lines = deque(maxlen=12)
        self.was_cancelled = False
        self.done = False
        self.completed_model = None

    def consume_line(self, line):
        line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line).strip()
        if not line:
            return
        if line.startswith("KI_EVENT "):
            try:
                event = json.loads(line[len("KI_EVENT ") :])
                if event.get("phase") == "complete":
                    self.completed_model = Path(event["model"])
                self.progress.emit(event)
                return
            except (ValueError, KeyError, TypeError):
                pass
        self.last_lines.append(line)
        self.log.emit(line)

    def read_output(self):
        self.buffer += self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        lines = re.split(r"[\r\n]", self.buffer)
        self.buffer = lines.pop()
        for line in lines:
            self.consume_line(line)

    def cancel(self):
        if self.done:
            return
        self.was_cancelled = True
        self.log.emit("Fine-Tuning wird abgebrochen …")
        self.request_stop()
        # Letzter Ausweg, falls der Prozess nicht reagiert.
        self.kill_timer.start(10_000)

    def request_stop(self):
        try:
            self.cancel_file.parent.mkdir(parents=True, exist_ok=True)
            self.cancel_file.touch()
        except OSError:
            pass
        if sys.platform != "win32":
            self.process.terminate()

    def process_started(self):
        # Ein sofortiger Abbruch kann eintreffen, während QProcess noch startet.
        if self.was_cancelled:
            self.request_stop()

    def finished(self, exit_code, exit_status):
        if self.done:
            return
        self.read_output()
        self.buffer += self.decoder.decode(b"", final=True)
        self.consume_line(self.buffer)
        self.buffer = ""
        self.done = True
        self.kill_timer.stop()
        self.cancel_file.unlink(missing_ok=True)
        if (
            exit_code == 0
            and exit_status == QProcess.ExitStatus.NormalExit
            and self.completed_model
            and self.completed_model.is_file()
        ):
            self.succeeded.emit(self.completed_model)
        elif self.was_cancelled:
            if self.run_dir.exists():
                self.write_final_status("cancelled")
            self.cancelled.emit()
        else:
            if self.run_dir.exists():
                self.write_final_status("failed")
            tail = "\n".join(self.last_lines)
            self.failed.emit(f"Fine-Tuning fehlgeschlagen (Prozesscode {exit_code}).\n{tail}")

    def write_final_status(self, status):
        try:
            write_run_status(self.run_dir, status)
        except OSError as exc:
            message = f"Laufstatus konnte nicht gespeichert werden: {exc}"
            self.last_lines.append(message)
            self.log.emit(message)

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and not self.done:
            self.done = True
            self.failed.emit(
                f"Fine-Tuning-Prozess konnte nicht starten: {self.process.errorString()}"
            )


class WorkspaceTrainingProcess(TrainingProcess):
    """Import und Training in einem gemeinsam abbrechbaren Unterprozess ausführen."""

    def start(self, request, dataset_output):
        self.request = request
        start_python_module(
            self.process,
            "yolo_models.finetune",
            [
                "--name",
                self.name,
                "--output",
                str(self.output),
                "--dataset-output",
                str(dataset_output),
                "--cancel-file",
                str(self.cancel_file),
            ],
        )

    def process_started(self):
        super().process_started()
        if not self.was_cancelled:
            self.process.write(json.dumps(self.request, ensure_ascii=False).encode("utf-8"))
            self.process.closeWriteChannel()
