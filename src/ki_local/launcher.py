"""Gemeinsamer Programmeinstieg für Starter, Terminal und Paketinstallation."""

import argparse
import multiprocessing
from pathlib import Path

from ki_local.paths import configure_runtime


def main():
    parser = argparse.ArgumentParser(description="KI-Werkstatt starten")
    parser.add_argument(
        "--smoke-test", action="store_true", help="Oberfläche kurz öffnen und prüfen"
    )
    parser.add_argument("--licenses", action="store_true", help="Lizenzübersicht ohne GUI anzeigen")
    parser.add_argument(
        "--export-licenses", type=Path, metavar="ORDNER", help="Lizenznachweise offline exportieren"
    )
    args = parser.parse_args()
    if args.licenses or args.export_licenses:
        from ki_local.licensing import environment_summary, export_licenses

        if args.export_licenses:
            try:
                print(f"Lizenznachweise: {export_licenses(args.export_licenses)}")
            except OSError as exc:
                parser.exit(1, f"Lizenzexport fehlgeschlagen: {exc}\n")
        else:
            print(environment_summary())
        return
    multiprocessing.freeze_support()
    configure_runtime()
    from display.app import main as run_gui

    run_gui(smoke_test=args.smoke_test)
