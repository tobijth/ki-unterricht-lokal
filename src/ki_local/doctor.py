"""Lokale Umgebung und verfügbare Rechengeräte anzeigen."""

import json
import platform
import sys

from ki_local.paths import DEFAULT_MODEL, ROOT, import_yolo


def main() -> None:
    import_yolo()
    import torch
    import ultralytics

    print(
        json.dumps(
            {
                "project": str(ROOT),
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "torch": torch.__version__,
                "ultralytics": ultralytics.__version__,
                "cuda": torch.cuda.is_available(),
                "mps": torch.backends.mps.is_available(),
                "start_model_exists": DEFAULT_MODEL.is_file(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
