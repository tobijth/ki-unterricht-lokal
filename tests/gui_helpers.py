import time


def wait_until(app, condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("GUI-Vorgang hat nicht rechtzeitig abgeschlossen")
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
