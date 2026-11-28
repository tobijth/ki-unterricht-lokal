"""Projektmedien des Hauptfensters: Bilder übernehmen und Ordner verknüpfen."""

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt

from display.media_roots import MissingMediaRootsDialog
from ki_local.media import import_images


class MediaMixin:
    def media_error(self, message):
        error = self.workspace.image_workspace.media_error
        error.setText(message)
        error.show()
        self.status.setText(message.splitlines()[0])

    def import_media(self, paths):
        if not self.project or self.busy():
            return
        project = self.project
        self.workspace.image_workspace.media_error.hide()
        files = []
        for path in paths:
            if Path(path).is_dir():
                self.link_media_folder(path)
            else:
                files.append(path)
        if not files:
            return

        def done(result):
            self.media.request_scan()
            summary = (
                f"{result['copied']} Bilder übernommen · {result['duplicates']} bereits vorhanden"
            )
            self.status.setText(summary)
            if result["problems"]:
                self.media_error(summary + "\n" + "\n".join(result["problems"][:12]))

        self.start_job(
            "Bilder werden ins Projekt übernommen …",
            lambda: import_images(project.folder, files),
            done,
            on_error=self.media_error,
        )

    def link_media_folder(self, path):
        if not self.project or self.busy():
            return False
        path = Path(path).expanduser().resolve()
        if not path.is_dir():
            self.media_error(f"Ordner nicht gefunden: {path}")
            return False
        roots = self.project.data.get("media_roots", [])
        for root in roots:
            if path == self.project.resolve(root["path"]).resolve():
                self.media.request_scan()
                self.status.setText("Dieser Ordner ist bereits verknüpft.")
                return True
        existing = [
            self.project.folder,
            *(self.project.resolve(root["path"]).resolve() for root in roots),
        ]
        if any(path.is_relative_to(other) or other.is_relative_to(path) for other in existing):
            self.media_error("Der Ordner überschneidet sich mit einem bereits angezeigten Bereich.")
            return False
        previous = deepcopy(self.project.data)
        root = {"id": uuid4().hex, "path": str(path), "name": path.name}
        self.project.data.setdefault("media_roots", []).append(root)
        self.mark_dirty()
        if not self.save_project():
            self.project.data = previous
            return False
        tree = self.workspace.image_workspace.media_list
        tree.restore_expanded([*tree.expanded_keys(), f"{root['id']}:."])
        self.media.request_scan()
        self.status.setText(f"Ordner verknüpft: {path}")
        return True

    def show_missing_media_roots(self, roots):
        if self.setup_wizard or self.model_dialog:
            return
        missing = {root["id"] for root in roots}
        self.notified_missing_roots.intersection_update(missing)
        if self.missing_media_dialog:
            dialog_ids = {
                self.missing_media_dialog.roots.item(index).data(Qt.ItemDataRole.UserRole)
                for index in range(self.missing_media_dialog.roots.count())
            }
            if not dialog_ids & missing:
                self.missing_media_dialog.reject()
        unseen = [root for root in roots if root["id"] not in self.notified_missing_roots]
        if not unseen or not self.project or not self.isVisible() or self.missing_media_dialog:
            return
        project = self.project
        self.notified_missing_roots.update(root["id"] for root in unseen)
        dialog = MissingMediaRootsDialog(
            self,
            unseen,
            lambda ids: self.project is project and self.remove_media_roots(ids),
        )
        self.missing_media_dialog = dialog

        def finished(*_):
            if self.missing_media_dialog is dialog:
                self.missing_media_dialog = None
            dialog.deleteLater()
            self.media.request_scan()

        dialog.finished.connect(finished)
        dialog.open()

    def remove_media_roots(self, identifiers):
        if not self.project:
            return False
        removed = set(identifiers)
        project = self.project
        previous = deepcopy(project.data)
        images = self.workspace.image_workspace
        old_gallery, old_selected = list(images.gallery_ids), images.selected_image
        old_areas = images.areas
        available = set(images.available_ids)
        project.data["media_roots"] = [
            root for root in project.data.get("media_roots", []) if root["id"] not in removed
        ]
        removed_media = {
            record["id"]
            for record in project.data.get("media", [])
            if record.get("root_id") in removed
        }
        project.data["media"] = [
            record for record in project.data.get("media", []) if record["id"] not in removed_media
        ]
        images.gallery_ids = [
            identifier for identifier in images.gallery_ids if identifier not in removed_media
        ]
        if images.selected_image not in images.gallery_ids:
            images.selected_image = images.gallery_ids[0] if images.gallery_ids else None
        images.areas = [area for area in images.areas if area["id"] not in removed]
        images.set_media([record for record in project.data["media"] if record["id"] in available])
        self.mark_dirty()
        if not self.save_project():
            project.data = previous
            images.gallery_ids, images.selected_image, images.areas = (
                old_gallery,
                old_selected,
                old_areas,
            )
            images.set_media(
                [record for record in project.data.get("media", []) if record["id"] in available]
            )
            return False
        self.notified_missing_roots.difference_update(removed)
        self.media.request_scan()
        self.status.setText("Ordnerbezüge entfernt · Dateien bleiben erhalten")
        return True
