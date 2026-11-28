"""Menüs, Tastenkürzel und Statusleiste des Hauptfensters."""

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QMenuBar,
    QPushButton,
    QSizePolicy,
    QStatusBar,
    QWidget,
)

from display.theme import ElidedLabel, plain_label


class StatusTips(QObject):
    """Tooltips des Hauptfensters in der Statuszeile zeigen statt als Einblendung.

    Beim Überfahren erscheint der Hinweis sofort unten links; beim Verlassen kehrt die letzte
    Statusmeldung zurück. Dialoge und Aufklapplisten behalten normale Tooltips.
    """

    def __init__(self, window, bar):
        super().__init__(window)
        self.window, self.bar = window, bar
        self.source = None

    @staticmethod
    def flatten(text):
        return " · ".join(line.strip() for line in str(text).splitlines() if line.strip())

    @staticmethod
    def item_tip(widget, event):
        view = widget.parent()
        if isinstance(view, QAbstractItemView) and widget is view.viewport():
            index = view.indexAt(event.pos())
            if index.isValid():
                return index.data(Qt.ItemDataRole.ToolTipRole) or ""
        return ""

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.ToolTip):
            return False
        if (
            not isinstance(watched, QWidget)
            or watched.window() is not self.window
            or watched is self.bar
            or self.bar.isAncestorOf(watched)
        ):
            return False
        if kind == QEvent.Type.Leave:
            if watched is self.source:
                self.source = None
                self.bar.clearMessage()
            return False
        text = watched.toolTip()
        if kind == QEvent.Type.ToolTip:
            text = self.item_tip(watched, event) or text
        if not text:
            # Ohne eigenen Text reicht Qt den Tooltip an das Elternelement weiter.
            return False
        self.source = watched
        self.bar.showMessage(self.flatten(text))
        return kind == QEvent.Type.ToolTip


class ChromeMixin:
    def build_chrome(self):
        self.app_menus = QMenuBar()
        self.app_menus.setNativeMenuBar(False)
        self.app_menus.setObjectName("appMenuBar")
        self.app_menus.setFixedHeight(max(26, self.fontMetrics().height() + 8))
        self.setMenuBar(self.app_menus)
        self.project_menu_actions = []
        self.idle_menu_actions = []

        def command(menu, text, callback, *, shortcut=None, project=False, idle=False):
            action = QAction(text, self)
            action.triggered.connect(lambda checked=False: callback())
            if shortcut:
                action.setShortcut(shortcut)
            menu.addAction(action)
            if project:
                self.project_menu_actions.append(action)
            if idle:
                self.idle_menu_actions.append(action)
            return action

        self.file_menu = self.app_menus.addMenu("&Datei")
        command(self.file_menu, "Neues Projekt …", self.new_project, shortcut="Ctrl+N", idle=True)
        command(self.file_menu, "Projekt öffnen …", self.open_project, shortcut="Ctrl+O", idle=True)
        self.recent_menu = self.file_menu.addMenu("Zuletzt geöffnet")
        self.recent_menu.aboutToShow.connect(self.populate_recent_menu)
        self.save_action = command(
            self.file_menu, "Projekt speichern", self.save_project, shortcut="Ctrl+S", project=True
        )
        command(self.file_menu, "Projekt schließen", self.close_project, project=True, idle=True)
        command(
            self.file_menu,
            "Projektordner öffnen",
            lambda: self.reveal(self.project.folder),
            project=True,
        )
        self.file_menu.addSeparator()
        self.open_images_action = command(
            self.file_menu, "Bild öffnen …", self.open_current_image, shortcut="Ctrl+I"
        )
        self.training_folder_action = command(
            self.file_menu, "Letzten Trainingsordner öffnen", self.open_training_folder
        )
        self.save_log_action = command(
            self.file_menu,
            "Terminalprotokoll speichern …",
            self.save_terminal_log,
            shortcut="Ctrl+Shift+S",
        )
        self.file_menu.addSeparator()
        command(self.file_menu, "Beenden", self.close, shortcut="Ctrl+Q")

        self.models_menu = self.app_menus.addMenu("&Modelle")
        self.models_menu.setObjectName("modelsMenu")
        command(self.models_menu, "Modelle verwalten …", self.open_model_library)
        command(self.models_menu, "Modelle hinzufügen …", self.open_setup_wizard, idle=True)

        self.view_menu = self.app_menus.addMenu("&Ansicht")
        self.fit_image_action = command(
            self.view_menu,
            "Bild einpassen",
            lambda: self.image_view_action("fit"),
            shortcut="Ctrl+0",
        )
        self.zoom_in_action = command(
            self.view_menu, "Vergrößern", lambda: self.image_view_action("in"), shortcut="Ctrl++"
        )
        self.zoom_out_action = command(
            self.view_menu, "Verkleinern", lambda: self.image_view_action("out"), shortcut="Ctrl+-"
        )
        self.view_menu.addSeparator()
        command(self.view_menu, "Anordnung zurücksetzen", self.workspace.reset_layout)

        self.help_menu = self.app_menus.addMenu("&Hilfe")
        command(
            self.help_menu, "Hilfe zum aktuellen Bereich", self.show_workspace_help, shortcut="F1"
        )
        command(self.help_menu, "Erste Schritte", self.show_first_steps)
        command(self.help_menu, "Tastenkürzel", self.show_shortcuts)
        command(self.help_menu, "Lizenzen und Quellcode …", self.show_licenses)
        command(self.help_menu, "Über die Anwendung", self.show_about)
        self.view_shortcuts = []
        for position, index in enumerate(self.workspace.VIEW_ORDER, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{position}"), self)
            shortcut.activated.connect(
                lambda target=index: (
                    self.project_visible() and self.workspace.view_stack.setCurrentIndex(target)
                )
            )
            self.view_shortcuts.append(shortcut)

        self.footer = QStatusBar()
        self.footer.setObjectName("appStatusBar")
        self.footer.setSizeGripEnabled(False)
        self.footer.setFixedHeight(max(24, self.fontMetrics().height() + 6))
        self.setStatusBar(self.footer)
        self.status = ElidedLabel("Kein Projekt geöffnet")
        self.status.setObjectName("appStatusText")
        self.status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.footer.addWidget(self.status, 1)
        self.overview = plain_label("", "muted")
        self.overview.setObjectName("statusOverview")
        self.overview.setWordWrap(False)
        self.overview.setToolTip("Projektübersicht: Beschriftungsstand, Klassen und Modelle")
        self.footer.addPermanentWidget(self.overview)
        self.saved_label = plain_label("Gespeichert", "saved")
        self.saved_label.setWordWrap(False)
        self.footer.addPermanentWidget(self.saved_label)
        self.save_now = QPushButton("Speichern")
        self.save_now.setObjectName("statusSave")
        self.save_now.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.save_now.clicked.connect(self.save_project)
        self.footer.addPermanentWidget(self.save_now)
        self.save_now.hide()
        self.footer.messageChanged.connect(
            lambda message: self.status.setVisible(not bool(message))
        )
        self.status_tips = StatusTips(self, self.footer)
        QApplication.instance().installEventFilter(self.status_tips)

    def update_navigation(self, *_):
        if not hasattr(self, "app_menus"):
            return
        active = self.project_visible()
        busy = self.busy()
        for action in self.project_menu_actions:
            action.setEnabled(active)
        for action in self.idle_menu_actions:
            action.setEnabled(not busy and (action not in self.project_menu_actions or active))
        self.recent_menu.setEnabled(not busy)
        self.models_menu.setEnabled(active)
        self.open_images_action.setEnabled(active and not busy)
        self.saved_label.setVisible(active)
        self.save_now.setVisible(active and self.dirty)
        self.update_workspace_actions()

    def update_workspace_actions(self):
        if not hasattr(self, "fit_image_action"):
            return
        busy = self.busy()
        viewport = self.workspace.active_image_view()
        self.workspace.image_workspace.set_import_enabled(bool(self.project and not busy))
        has_image = bool(viewport and not viewport.preview.original.isNull())
        for action in (self.fit_image_action, self.zoom_in_action, self.zoom_out_action):
            action.setEnabled(has_image)
        view = self.workspace.training_view
        base_models = self.training_models()
        if view.model_path and self.is_training_result(view.model_path):
            view.model_path = next((path for path, _ in base_models if path.is_file()), None)
            with QSignalBlocker(view.model_input):
                view.model_input.set_paths([view.model_path] if view.model_path else [])
        if self.project:
            selected = self.project.selected("training")
            if selected and self.is_training_result(self.project.resolve(selected["path"])):
                replacement = self.model_record(view.model_path) if view.model_path else None
                self.project.data["selection"]["training"] = (
                    replacement["id"] if replacement else None
                )
        view.model_input.set_models(base_models)
        models = self.workspace_models()
        for panel in self.workspace.viewports:
            panel.set_models(models)
            panel.set_busy(busy)
            has_source = bool(panel.image_path and panel.image_path.is_file())
            has_model = bool(
                panel.model_path and panel.model_path.is_file() and panel.model_path.stat().st_size
            )
            panel.run_button.setEnabled(not busy)
            panel.run_button.setToolTip(
                "Bitte die laufende Berechnung abwarten"
                if busy
                else "Ausführen · zuerst ein Bild über das Bildsymbol auswählen"
                if not has_source
                else "Ausführen · zuerst ein Modell über das Settings-Symbol auswählen"
                if not has_model
                else f"Erkennen mit {panel.model_path.name}"
            )
        last_run = view.last_run_dir if view.last_run_dir and view.last_run_dir.is_dir() else None
        self.training_folder_action.setEnabled(bool(last_run))
        view.run_folder_button.set_path(last_run)
        self.update_log_action()
        if self.model_dialog:
            self.model_dialog.refresh()

    def update_log_action(self):
        self.save_log_action.setEnabled(
            not self.workspace.training_view.terminal.document().isEmpty()
        )
