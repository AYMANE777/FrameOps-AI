import argparse
import json
import os
from pathlib import Path
from .store import Store
from .pipeline import produce, discover
from .providers import hardware, Ollama
from . import integrations
from . import worker
from .context import MemoryContextSkill, SelfLearningSkill


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("hardware", "models", "discover", "pending", "poll", "integration-status", "youtube-check"):
        sub.add_parser(name)
    dashboard = sub.add_parser("dashboard")
    dashboard.add_argument("--port", type=int, default=8765)
    demo = sub.add_parser("demo")
    demo.add_argument("--topic", default="The lantern keeper's tiny invention")
    new = sub.add_parser("produce")
    new.add_argument("topic")
    cartoon = sub.add_parser("cartoon")
    cartoon.add_argument("idea", nargs="?", default="Mira and the Knocking Door")
    cartoon.add_argument("--renderer", choices=("classic","kit","studio","bridge","stick"), default="classic")
    cartoon.add_argument("--fps", type=int, choices=(24,30), default=24)
    cartoon.add_argument("--demo", action="store_true")
    cartoon.add_argument("--art", choices=("auto", "comfy", "illustration"), default="auto")
    cartoon.add_argument("--seconds", type=int)
    cartoon.add_argument("--script-file",type=Path)
    cartoon.add_argument("--input-mode",choices=("script","idea","research"))
    cartoon.add_argument("--style",choices=("auto","heritage","noir","sunlit"),default="auto")
    cinematic = sub.add_parser("cinematic")
    cinematic.add_argument("idea")
    cinematic.add_argument("--style", choices=("stylized-3d", "cinematic-cartoon", "photorealistic",
                           "animal-story", "mystery", "fantasy", "educational"), default="stylized-3d")
    animation = sub.add_parser("animate")
    animation.add_argument("idea")
    animation.add_argument("--profile", choices=("lighthouse", "fixed-pulley"), default="lighthouse")
    animation.add_argument("--backend", choices=("hardware", "software"), default="hardware")
    animation.add_argument("--keeper-v3", action="store_true")
    animation.add_argument("--enqueue-only", action="store_true")
    animation_revision = sub.add_parser("animation-scene")
    animation_revision.add_argument("id")
    animation_revision.add_argument("shot", type=int)
    animation_revision.add_argument("--camera", required=True)
    animation_revision.add_argument("--emotion")
    animation_revision.add_argument("--narration")
    animation_revision.add_argument("--enqueue-only", action="store_true")
    revise = sub.add_parser("cinematic-scene")
    revise.add_argument("id")
    revise.add_argument("scene_id")
    revise.add_argument("--note", required=True)
    scene = sub.add_parser("cartoon-scene")
    scene.add_argument("id")
    scene.add_argument("scene_id")
    anim_bench = sub.add_parser("cartoon-animation-benchmark")
    anim_bench.add_argument("--workflow", required=True)
    anim_bench.add_argument("--image", required=True)
    anim_bench.add_argument("--report", required=True)
    sub.add_parser("enqueue").add_argument("--limit", type=int, default=1)
    work = sub.add_parser("work")
    work.add_argument("--notify", action="store_true")
    work.add_argument("--publish-approved", action="store_true")
    recall = sub.add_parser("recall")
    recall.add_argument("query")
    retry = sub.add_parser("retry")
    retry.add_argument("id")
    retry.add_argument("--refresh-research", action="store_true")
    oauth = sub.add_parser("oauth-setup")
    oauth.add_argument("--client-secrets", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--interval", type=int, default=3600)
    serve.add_argument("--notify", action="store_true")
    serve.add_argument("--publish-approved", action="store_true")
    for name in ("resume", "show", "notify", "analytics"):
        sub.add_parser(name).add_argument("id")
    pub = sub.add_parser("publish")
    pub.add_argument("id")
    pub.add_argument("--live", action="store_true")
    a = p.parse_args()
    if a.cmd == "dashboard":
        from .dashboard import serve
        return serve(Path(a.data),a.port)
    store = Store(Path(a.data) / "runtime.sqlite")
    try:
        if a.cmd == "hardware":
            result = hardware()
        elif a.cmd == "models":
            result = Ollama().tags()
        elif a.cmd == "integration-status":
            result = integrations.readiness()
        elif a.cmd == "youtube-check":
            result = integrations.youtube_check()
        elif a.cmd == "discover":
            result = discover(store)
        elif a.cmd == "pending":
            result = store.pending()
        elif a.cmd == "recall":
            result = MemoryContextSkill(store).for_topic(a.query)
        elif a.cmd == "oauth-setup":
            integrations.oauth_setup(a.client_secrets)
            result = {"credentials_stored": True}
        elif a.cmd == "cinematic-scene":
            from .cinematic import revise_scene
            owner = store.claim("job:" + a.id)
            try:
                revise_scene(store, a.id, a.scene_id, a.note)
            finally:
                store.release("job:" + a.id, owner)
            result = produce(store, a.id, Path(a.data) / "jobs")
        elif a.cmd == "animation-scene":
            from .animation import revise_animation
            owner = store.claim("job:" + a.id)
            try:
                revise_animation(store,a.id,a.shot,a.camera,a.emotion,a.narration)
            finally:
                store.release("job:" + a.id,owner)
            result = store.get(a.id) if a.enqueue_only else produce(store,a.id,Path(a.data)/"jobs")
        elif a.cmd == "animate":
            from .animation import MODE
            if a.keeper_v3 and a.profile != "lighthouse":
                p.error("--keeper-v3 requires the lighthouse profile")
            jid = store.create(a.idea, {"mode": MODE, "profile": a.profile, "backend": a.backend,
                                       "output_name": "The-Keepers-Light-V3.mp4" if a.keeper_v3 else "animation.mp4"})
            print("Job:", jid, flush=True)
            result = store.get(jid) if a.enqueue_only else produce(store, jid, Path(a.data) / "jobs")
        elif a.cmd == "cinematic":
            from .cinematic import MODE
            jid = store.create(a.idea, {"mode": MODE, "style": a.style})
            print("Job:", jid, flush=True)
            result = produce(store, jid, Path(a.data) / "jobs")
        elif a.cmd == "cartoon":
            from .cartoon import MODE
            if a.demo and (a.input_mode or a.script_file or a.renderer=="stick"):
                raise ValueError("Use demo only for the existing fixed examples")
            if a.script_file and a.input_mode not in (None,"script"):
                raise ValueError("Script files use supplied narration")
            if a.input_mode:
                a.renderer="stick"
            if a.script_file:
                a.idea=a.script_file.read_text(encoding="utf-8-sig")
                a.renderer="stick"
            if not a.idea.strip() or (a.seconds is not None and a.seconds<=0):
                raise ValueError("A story and positive optional pacing target are required")
            if not a.demo and a.renderer in ("kit","studio") and (len(a.idea.split())>=65 or
                    (a.seconds and not 30<=a.seconds<=60)):
                a.renderer="stick"
            if a.renderer == "kit" and not a.demo:
                a.renderer = "studio"
            if a.renderer == "bridge":
                a.renderer = "kit"
            if a.renderer == "kit" and a.idea == "Mira and the Knocking Door":
                a.idea = "The Extra Footstep"
            jid = store.create(a.idea, {"mode": MODE, "renderer": a.renderer, "fps": a.fps, "cartoon_demo": a.demo, "art": a.art,
                                       "target_seconds": a.seconds or (0 if a.renderer=="stick" else 45),
                                       "input_mode":"script" if a.script_file else a.input_mode or ("script" if a.renderer=="stick" and len(a.idea.split())>=65 else "idea"),
                                       "style":a.style})
            print("Job:", jid, flush=True)
            result = produce(store, jid, Path(a.data) / "jobs")
        elif a.cmd == "cartoon-scene":
            from .cartoon import CartoonStore
            owner = store.claim("job:" + a.id)
            try:
                CartoonStore(store).invalidate(a.id, a.scene_id)
            finally:
                store.release("job:" + a.id, owner)
            result = produce(store, a.id, Path(a.data) / "jobs")
        elif a.cmd == "cartoon-animation-benchmark":
            from .cartoon import benchmark_animation
            result = benchmark_animation(a.workflow, a.image, a.report, store)
        elif a.cmd in ("demo", "produce"):
            jid = store.create(a.topic, {"demo": True} if a.cmd == "demo" else None)
            print("Job:", jid, flush=True)
            result = produce(store, jid, Path(a.data) / "jobs", demo=a.cmd == "demo")
        elif a.cmd == "resume":
            result = produce(store, a.id, Path(a.data) / "jobs")
        elif a.cmd == "retry":
            job = store.get(a.id)
            if job["state"] in ("PUBLISHING", "PUBLISHED", "APPROVED", "AWAITING_APPROVAL"):
                raise ValueError("Cannot retry approval or publication with this command")
            with store.db:
                store.db.execute("UPDATE jobs SET attempts=0 WHERE id=?", (a.id,))
                if a.refresh_research:
                    if job["state"] != "VERIFIED":
                        raise ValueError("Research refresh requires VERIFIED state")
                    data = {k: v for k, v in job["data"].items() if k in ("parent", "demo")}
                    store.db.execute("UPDATE jobs SET state='DISCOVERED',data=? WHERE id=?",
                                     (json.dumps(data), a.id))
                store.event(a.id, "RETRY_REQUESTED", "operator requested after diagnosis")
            result = produce(store, a.id, Path(a.data) / "jobs")
        elif a.cmd == "enqueue":
            result = worker.enqueue_trends(store, max(1, min(a.limit, 10)))
        elif a.cmd == "work":
            result = worker.tick(store, Path(a.data) / "jobs", a.notify, a.publish_approved)
        elif a.cmd == "serve":
            worker.serve(store, Path(a.data) / "jobs", a.interval, a.notify, a.publish_approved)
            return
        elif a.cmd == "show":
            result = store.get(a.id)
        elif a.cmd == "notify":
            integrations.notify(store, a.id)
            result = {"sent": True}
        elif a.cmd == "poll":
            integrations.poll(store)
            return
        elif a.cmd == "publish":
            result = integrations.publish(store, a.id, dry_run=not a.live)
        else:
            result = integrations.collect_analytics(store, a.id)
        print(json.dumps(result, indent=2, ensure_ascii=True))
    finally:
        store.close()


if __name__ == "__main__":
    main()
