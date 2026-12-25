"""Production events scoped to the current job. Never persist model inputs or exceptions."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
import time

settings = ContextVar("settings", default={})
current = ContextVar("production", default=None)
AGENTS = ("CartoonStoryWriter","CharacterDesigner","StoryboardAgent","CartoonImageAgent",
          "AnimationAgent","VoiceAudioAgent","ShortsEditingAgent","CreativeDirector",
          "CinematicStoryboard","ImageGenerationAgent","VisualQualityCritic","ProfessionalEditor",
          "stick.write","stick.design_missing","stick_render.voice","stick_render.render","studio.write","kit.render","verify_story")


@contextmanager
def observe(store, jid):
    config = settings.set(store.get(jid)["data"])
    token = current.set((store,jid))
    try:
        yield
    finally:
        current.reset(token)
        settings.reset(config)


def tracked(fn):
    name = fn.__qualname__.split(".")[0]
    if name not in AGENTS:
        name = fn.__module__.split(".")[-1]+"."+name

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current.get():
            return fn(*args, **kwargs)
        store, jid = current.get()
        start = time.monotonic()
        def log(state, error=None):
            with store.db:
                store.event(jid, state, json.dumps(dict(agent=name, task=fn.__name__,
                            seconds=round(time.monotonic()-start,3), error=error)))
        log("AGENT_STARTED")
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            log("AGENT_FAILED",type(exc).__name__)
            raise
        log("AGENT_COMPLETED")
        return result
    return wrapper
