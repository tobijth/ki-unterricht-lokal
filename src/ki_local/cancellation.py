"""Plattformunabhängiger Abbruch für Unterprozesse.

Unter Windows erreicht `QProcess.terminate()` Konsolenprozesse nicht. Die Oberfläche legt
deshalb eine Abbruchdatei an; der Unterprozess bemerkt sie und beendet sich geordnet über
`KeyboardInterrupt` (SIGINT), sodass Laufstatus und Aufräumarbeiten wie bei Strg+C ablaufen.
"""

import signal
import threading
import time
from pathlib import Path


def watch_cancel_file(path, interval=0.25):
    """Im Hintergrund auf `path` warten und dann den Hauptthread unterbrechen.

    Muss im Hauptthread aufgerufen werden. Von der GUI gestartete Prozesse erben teils ein
    ignoriertes SIGINT; dann wäre `interrupt_main()` wirkungslos.
    """
    path = Path(path)
    signal.signal(signal.SIGINT, signal.default_int_handler)

    main = threading.main_thread().ident

    def watch():
        while not path.exists():
            time.sleep(interval)
        # Ein echtes Signal weckt auch blockierende Aufrufe wie sleep() auf.
        if hasattr(signal, "pthread_kill"):
            signal.pthread_kill(main, signal.SIGINT)
        else:  # Windows: setzt zusätzlich das Ereignis, auf das sleep() wartet
            signal.raise_signal(signal.SIGINT)

    threading.Thread(target=watch, name="cancel-watch", daemon=True).start()


def install_cancel_handlers(cancel_file=None):
    def interrupted(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    if hasattr(signal, "SIGBREAK"):  # Windows: Strg+Unterbrechen in der Konsole
        signal.signal(signal.SIGBREAK, interrupted)
    if cancel_file:
        watch_cancel_file(cancel_file)
