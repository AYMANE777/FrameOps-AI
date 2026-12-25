"""Queue consumption never publishes. Approval remains a separate operation."""
import logging
import sqlite3
import time
from .pipeline import discover, produce


def enqueue_trends(store, limit=1):
    jobs = []
    for item in discover(store):
        if item["score"] <= 0 or item.get("source_count", 0) < 2:
            continue
        try:
            jobs.append(store.create(item["title"], {"discovery": item}))
        except sqlite3.IntegrityError:
            continue
        if len(jobs) >= limit:
            break
    return jobs


def tick(store, root, notify=False, publish_approved=False):
    from .integrations import notify as send, publish
    for job in store.pending():
        current = store.get(job["id"])
        if current["attempts"]:
            continue
        if job["state"] == "APPROVED" and publish_approved:
            try:
                publish(store, job["id"], dry_run=False)
            except Exception as e:
                store.failure(job["id"], e)
                logging.warning("Publication %s stopped with %s", job["id"], type(e).__name__)
            continue
        if job["state"] in ("AWAITING_APPROVAL", "APPROVED", "PUBLISHING"):
            continue
        # A failed stage needs diagnosis before an identical attempt is made.
        if current["attempts"]:
            continue
        try:
            result = produce(store, job["id"], root)
            if notify and result["state"] == "AWAITING_APPROVAL":
                send(store, job["id"])
        except Exception as e:
            logging.warning("Job %s failed with %s", job["id"], type(e).__name__)
    return store.pending()


def serve(store, root, interval=3600, notify=False, publish_approved=False):
    owner = store.claim("worker:serve", 120)
    try:
        with store.heartbeat("worker:serve", owner, 120):
            _loop(store,root,interval,notify,publish_approved)
    finally:
        store.release("worker:serve",owner)


def _loop(store,root,interval,notify,publish_approved):
    while True:
        try:
            enqueue_trends(store)
        except Exception as e:
            logging.warning("Discovery failed with %s", type(e).__name__)
        tick(store, root, notify, publish_approved)
        time.sleep(max(60, interval))
