import signal
import sys
import time
import traceback

from config import QUEUE_DB_PATH, TIMEZONE, USER_HANDLE, USER_PASSWORD, WEB_PATH
from scheduler.history import HistoryRefresher
from scheduler.planner import ensure_slots
from scheduler.publisher import Bluesky, Publisher
from scheduler.store import Store


def main() -> None:
    # Docker stops the container with SIGTERM, which Python ignores as process 1.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    store = Store(QUEUE_DB_PATH)

    def connect() -> Bluesky:
        return Bluesky(USER_HANDLE, USER_PASSWORD)

    publisher = Publisher(store, WEB_PATH, connect)
    refresher = HistoryRefresher(store, connect)
    print("Scheduler started")
    while True:
        try:
            now = int(time.time())
            refresher.tick(now)
            ensure_slots(store, now, TIMEZONE)
            publisher.tick(now)
        except Exception:
            traceback.print_exc()
        time.sleep(60 - time.time() % 60)


if __name__ == "__main__":
    main()
