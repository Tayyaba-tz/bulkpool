"""Run background jobs: `python -m app.worker` (keeps running) or `--once`."""
import sys
import threading

from .core.logs import setup_logging
from .jobs.runner import drain, run_forever, schedule_due

if __name__ == "__main__":
    setup_logging()
    if "--once" in sys.argv:
        schedule_due()
        print(drain(budget_seconds=240))
    else:
        try:
            run_forever(threading.Event())
        except KeyboardInterrupt:
            pass
