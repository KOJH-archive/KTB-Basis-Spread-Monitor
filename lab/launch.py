"""Double-click entry point. Open only a fully written local demonstration."""
from datetime import datetime
import os
from pathlib import Path
from uuid import uuid4

from lab.monitor import preview


def main():
    folder = Path("data") / ("preview-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6])
    print("KTB Lab | SYNTHETIC PREVIEW | Ctrl+C to stop", flush=True)
    print((folder/"monitor.html").resolve(),flush=True)
    try:
        preview(folder, on_ready=lambda path: os.startfile(str(path.resolve())))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
