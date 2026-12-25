"""Loopback dashboard. Read-only snapshots and Telegram-bound review requests."""
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import integrations, media, submissions, connections
from concurrent.futures import ThreadPoolExecutor
from .store import Store, process_alive, digest
from .telemetry import AGENTS

WEB = Path(__file__).with_name("web")
FILES = {"index.html":"text/html","dashboard.js":"text/javascript","theme.css":"text/css"}


def databases(root):
    for path in [root/"runtime.sqlite", *sorted(root.glob("*/runtime.sqlite"))]:
        if path.is_file() and path.resolve().is_relative_to(root):
            yield path


def connect(path):
    db = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    return db


def artifact(path, row):
    p = Path(row["artifact"] or "").resolve()
    folder = (path.parent/"jobs"/row["id"]).resolve()
    if (folder.is_relative_to(path.parent) and p.is_relative_to(folder)
            and p.suffix.lower()==".mp4" and p.is_file()):
        return p


def history(db, path, jid):
    events = []
    for e in db.execute("SELECT state,detail,at FROM events WHERE job=? ORDER BY id",(jid,)):
        state = e["state"]
        item = dict(state=state,at=e["at"])
        if state.startswith("AGENT_") or state in ("ERROR","BENCHMARK","STORY_TRACE"):
            try:
                extra = json.loads(e["detail"])
                if state == "STORY_TRACE":
                    extra = {k:extra[k] for k in ("task","error") if k in extra}
                item.update({k:extra[k] for k in ("agent","task","seconds","error","type","stage") if k in extra})
            except (ValueError,TypeError):
                pass
        events.append(item)
    log = path.parent/"jobs"/jid/"render.jsonl"
    if log.is_file() and log.resolve().is_relative_to(path.parent):
        for line in log.read_text(encoding="utf8").splitlines():
            try:
                shot = json.loads(line)
                events.append({k:shot[k] for k in ("state","at","index","total","count")})
            except (KeyError,ValueError,TypeError):
                continue
    return sorted(events,key=lambda e:e["at"])


def character_image(path,cid):
    if isinstance(cid,str) and re.fullmatch("[0-9a-f]{32}",cid):
        image=(path.parent/"characters"/cid/"reference.png").resolve()
        if image.is_relative_to(path.parent) and image.is_file():
            return image


def is_failed(job):
    return job["state"]=="FAILED" or (job["attempts"]>0 and job["state"] in
                ("DISCOVERED","VERIFIED","SCRIPTED","STORYBOARDED","ASSETS_READY","RENDERED"))


def delete_version(job,video):
    if video:
        return job["hash"]
    if is_failed(job):
        return f"failed-{job['state']}-{job['attempts']}-{job['updated']}"
    return None


def project(db,path,row,running):
    data = json.loads(row["data"])
    story = data.get("story") or {}
    events = history(db,path,row["id"])
    video = artifact(path,row)
    manifest = data.get("kit_manifest") or {}
    scenes = story.get("scenes") or []
    cast = story.get("characters") or []
    return dict(id=row["id"],source=path.parent.name,title=story.get("title") or row["topic"],
                state=row["state"],created=events[0]["at"] if events else None,updated=row["updated"],
                research=data.get("input_mode")=="research",
                plan_review=bool(data.get("preview_ready") and not data.get("plan_approved") and row["state"]=="STORYBOARDED"),
                preview=bool(data.get("preview_ready") or manifest.get("version")==4),
                qc_detail={k:v for k,v in (data.get("qc") or {}).items() if k in ("drift_seconds","phrase_count","frames","captions","visual")},
                backend=data.get("renderer") or data.get("backend") or data.get("resolved_art") or data.get("mode") or "Standard",
                model=data.get("text_model"),voice=data.get("voice_name"),target=data.get("target_seconds"),
                mode=data.get("mode"),active="job:"+row["id"] in running,events=events,
                failed=is_failed(row),delete_version=delete_version(row,video),
                path=str(video or ""),version=row["hash"],script=story.get("narration") or story.get("script") or "",
                refs=[c for c in data.get("character_ids",[]) if character_image(path,c)],
                cast=[{k:c[k] for k in ("name","appearance","species","clothing","color","shape","accent") if k in c}
                      for c in cast if isinstance(c,dict)],
                scenes=[{k:s[k] for k in ("location","action","visual","narration","camera","light","duration","chapter","start","end","emotion","sound") if k in s}
                        for s in scenes if isinstance(s,dict)],
                shots=manifest.get("shots",[]),frames=manifest.get("count"),fps=manifest.get("fps"),
                gpu=manifest.get("gpu"),qc=(data.get("qc") or {}).get("passed"))


def snapshot(root):
    jobs, errors, connected, workers = [], [], 0, []
    for path in databases(root):
        try:
            with closing(connect(path)) as db:
                db.execute("BEGIN")
                running = {r["name"] for r in db.execute("SELECT * FROM locks WHERE until>?",(time.time(),))
                           if r["pid"] and process_alive(r["pid"])}
                if "worker:serve" in running:
                    workers.append(path.parent.name)
                for row in db.execute("SELECT * FROM jobs WHERE state!='DELETED'"):
                    try:
                        jobs.append(project(db,path,row,running))
                    except (OSError,ValueError,TypeError,AttributeError,KeyError) as e:
                        errors.append(path.parent.name+" / "+row["id"]+" / "+type(e).__name__)
                connected += 1
        except (sqlite3.Error,OSError,IndexError) as e:
            errors.append(path.parent.name+" / "+type(e).__name__)
    return dict(jobs=sorted(jobs,key=lambda j:j["updated"],reverse=True),agents=AGENTS,
                databases=connected,errors=errors,workers=workers,
                telegram=all(integrations.telegram_config()))


@lru_cache(maxsize=1)
def runtimes():
    try:
        node = subprocess.check_output(["node","--version"],timeout=3,text=True).strip()
    except (OSError,subprocess.SubprocessError):
        node = None
    try:
        ffmpeg = media.executable("ffmpeg")
    except RuntimeError:
        ffmpeg = None
    return dict(node=node,python=platform.python_version(),ffmpeg=bool(ffmpeg and shutil.which(ffmpeg)))


def health():
    result = dict(runtimes())
    try:
        import psutil
        result.update(cpu=psutil.cpu_percent(.1),ram=psutil.virtual_memory().percent)
    except ImportError:
        pass
    try:
        out=subprocess.check_output(["nvidia-smi","--query-gpu=name,utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader,nounits"],text=True,timeout=3,stderr=subprocess.DEVNULL)
        name,gpu,used,total=out.splitlines()[0].split(", ")
        result.update(name=name,gpu=int(gpu),used=int(used),total=int(total),vram=round(int(used)*100/int(total)))
    except (ValueError,IndexError,OSError,subprocess.SubprocessError):
        pass
    return result


@lru_cache(maxsize=48)
def poster(path,stamp):
    return subprocess.check_output([media.executable("ffmpeg"),"-v","error","-ss","0.5","-i",str(path),
        "-frames:v","1","-vf","scale=220:-2","-f","image2pipe","-vcodec","mjpeg","-"],
        stderr=subprocess.DEVNULL,timeout=10)


def lookup(root,jid):
    if re.fullmatch("[0-9a-f]{32}",jid):
        for path in databases(root):
            with closing(connect(path)) as db:
                row=db.execute("SELECT id,artifact,hash FROM jobs WHERE id=?",(jid,)).fetchone()
                if row:
                    return path,row
    raise LookupError()


def delete_video(root,jid,version):
    """Detach a reviewed output, retain history, and keep the file recoverable."""
    path,_=lookup(root,jid)
    with closing(Store(path)) as store:
        owner=store.claim("job:"+jid)
        try:
            moved=False
            try:
                with store.db:
                    store.db.execute("BEGIN IMMEDIATE")
                    job=store.get(jid)
                    video=artifact(path,job)
                    if not version or version!=delete_version(job,video):
                        raise ValueError("Project changed")
                    if video:
                        if (job["state"] not in {"AWAITING_APPROVAL","REJECTED","APPROVED","QC_PASSED","RENDERED","FAILED","REGENERATION_REQUESTED"}
                                or not video or version!=job["hash"] or digest(video)!=version):
                            raise ValueError("Unavailable or changed video")
                        trash=path.parent/".video-trash"
                        trash.mkdir(exist_ok=True)
                        if trash.resolve().parent!=path.parent:
                            raise ValueError("Invalid trash directory")
                        dest=trash/(jid+"-"+version+".mp4")
                        if dest.exists():
                            raise FileExistsError()
                        video.rename(dest)
                        moved=True
                    elif not is_failed(job):
                        raise ValueError("Project has not failed")
                    store.db.execute("DELETE FROM approval_tokens WHERE job=?",(jid,))
                    store.db.execute("""UPDATE jobs SET state='DELETED',artifact=NULL,hash=NULL,
                        approved_hash=NULL,expires=NULL,approver=NULL,updated=?,topic_key=? WHERE id=?""",
                        (time.time(),"deleted:"+jid,jid))
                    store.event(jid,"DELETED","Moved local output to trash" if moved else "Removed failed project without output")
            except Exception:
                if moved:
                    dest.rename(video)
                raise
        finally:
            store.release("job:"+jid,owner)


def sync_decisions(root):
    """One explicit Telegram poll across the workspaces shown on this dashboard."""
    _,chat,user=integrations.telegram_config()
    if not chat or not user:
        raise ValueError()
    updates=integrations.telegram("getUpdates",{"timeout":0,"allowed_updates":["callback_query"]})
    applied=0
    for update in updates:
        query=update.get("callback_query",{})
        try:
            _,jid,_=query.get("data","").split(":")
            path,_=lookup(root,jid)
            with closing(Store(path)) as store:
                integrations.callback(store,update,user,chat)
            applied+=1
        except (ValueError,LookupError,PermissionError):
            continue
        if query.get("id"):
            try:
                integrations.telegram("answerCallbackQuery",{"callback_query_id":query["id"]})
            except RuntimeError:
                pass
    if updates:
        integrations.telegram("getUpdates",{"offset":updates[-1]["update_id"]+1,"timeout":0,"limit":1})
    return {"applied":applied}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def allowed(self):
        return self.headers.get("Host")==self.server.host and self.headers.get("Sec-Fetch-Site","none") in ("none","same-origin")

    def send(self,body,mime="application/json",code=200):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        name=urlsplit(self.path).path[1:] or "index.html"
        try:
            if name in FILES:
                return self.send((WEB/name).read_bytes(),FILES[name])
            if name=="api/connections":
                return self.send(json.dumps(connections.status()).encode())
            if name=="api/options":
                try:
                    return self.send(json.dumps(submissions.options()).encode())
                except Exception:
                    return self.send(b'{"error":"Check local Ollama and Windows SAPI availability."}',code=503)
            if name=="api/status":
                return self.send(json.dumps(snapshot(self.server.root)).encode())
            if name=="api/health":
                return self.send(json.dumps(health()).encode())
            if name.startswith("still/"):
                _,jid,num=name.split("/")
                db,_=lookup(self.server.root,jid)
                with closing(connect(db)) as conn:
                    state=conn.execute("SELECT state FROM jobs WHERE id=?",(jid,)).fetchone()[0]
                if state=="DELETED" or not re.fullmatch("[0-9]+",num):
                    raise LookupError()
                path=db.parent/"jobs"/jid/("still-"+num+".jpg")
                if path.is_file() and path.resolve().is_relative_to(db.parent):
                    return self.send(path.read_bytes(),"image/jpeg")
                raise LookupError()
            if name.startswith("character/"):
                _,jid,cid=name.split("/")
                db,_=lookup(self.server.root,jid)
                with closing(connect(db)) as conn:
                    record=conn.execute("SELECT data FROM jobs WHERE id=?",(jid,)).fetchone()
                    if cid in json.loads(record[0]).get("character_ids",[]):
                        image=character_image(db,cid)
                        if image:
                            return self.send(image.read_bytes(),"image/png")
                raise LookupError()
            kind,jid=name.split("/")
            db,row=lookup(self.server.root,jid)
            path=artifact(db,row)
            if not path:
                raise LookupError()
            if kind=="poster":
                return self.send(poster(path,path.stat().st_mtime_ns),"image/jpeg")
            if kind=="video":
                return self.stream(path)
            raise LookupError()
        except (ConnectionError,BrokenPipeError):
            pass
        except (ValueError,LookupError,OSError,sqlite3.Error,subprocess.SubprocessError):
            self.send_error(404)

    def stream(self,path):
        size=path.stat().st_size
        header=self.headers.get("Range")
        start,end=0,size-1
        if header:
            match=re.fullmatch(r"bytes=(\d+)-(\d*)",header)
            if not match:
                return self.send_error(416)
            start=int(match[1])
            end=min(end,int(match[2] or end))
            if start>end:
                return self.send_error(416)
        self.send_response(206 if header else 200)
        self.send_header("Accept-Ranges","bytes")
        self.send_header("Content-Type","video/mp4")
        self.send_header("Cache-Control","no-store")
        if header:
            self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        remaining=end-start+1
        self.send_header("Content-Length",str(remaining))
        self.end_headers()
        with path.open("rb") as video:
            video.seek(start)
            while remaining:
                chunk=video.read(min(remaining,65536))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining-=len(chunk)

    def do_POST(self):
        if self.path.startswith("/api/plan/"):
            if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
                    or self.headers.get("X-Studio")!="plan"):
                return self.send_error(403)
            try:
                _,_,_,jid,choice=self.path.split("/")
                db,_=lookup(self.server.root,jid)
                with closing(Store(db)) as store, store.db:
                    store.db.execute("BEGIN IMMEDIATE")
                    job=store.get(jid)
                    data=job["data"]
                    if (choice not in ("continue","reject") or job["state"]!="STORYBOARDED"
                            or data.get("renderer")!="stick" or not data.get("preview_ready")
                            or data.get("plan_approved") or store.db.execute("SELECT 1 FROM locks WHERE name=?",("job:"+jid,)).fetchone()):
                        return self.send_error(409)
                    if choice=="reject":
                        store.db.execute("UPDATE jobs SET state='REJECTED',updated=? WHERE id=?",(time.time(),jid))
                        store.event(jid,"REJECTED","Storyboard rejected")
                    else:
                        store.db.execute("UPDATE jobs SET data=json_set(data,'$.plan_approved',1) WHERE id=?",(jid,))
                        store.event(jid,"PLAN_ACCEPTED","Storyboard only")
                if choice=="continue":
                    self.server.production.submit(continue_plan,db,jid)
                return self.send(b'{"ok":true}')
            except (LookupError,ValueError):
                return self.send_error(409)
        if self.path.startswith("/api/delete/"):
            if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
                    or self.headers.get("X-Studio")!="delete"):
                return self.send_error(403)
            try:
                _,_,_,jid,version=self.path.split("/")
                delete_video(self.server.root,jid,version)
                return self.send(b'{"deleted":true}')
            except Exception:
                return self.send_error(409)
        if self.path.startswith("/api/connections/"):
            if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
                    or self.headers.get("X-Studio")!="connect" or self.headers.get_content_type()!="application/json"):
                return self.send_error(403)
            try:
                size=int(self.headers.get("Content-Length",0))
                if not 1<=size<=16384:
                    return self.send_error(413)
                _,_,_,service,action=self.path.split("/")
                body=json.loads(self.rfile.read(size))
                if service=="telegram" and action=="sync":
                    return self.send(json.dumps(sync_decisions(self.server.root)).encode())
                result=connections.perform(service,action,body)
                return self.send(json.dumps(result).encode(),code=400 if "error" in result else 200)
            except Exception:
                return self.send_error(400)
        if self.path=="/api/produce":
            if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
                    or self.headers.get("X-Studio")!="produce" or self.headers.get_content_type()!="application/json"):
                return self.send_error(403)
            try:
                size=int(self.headers.get("Content-Length",0))
                if size<1:
                    return self.send_error(413)
                self.connection.settimeout(60)
                raw=bytearray()
                while len(raw)<size:
                    part=self.rfile.read(min(size-len(raw),65536))
                    if not part:
                        raise ValueError("Incomplete submission")
                    raw.extend(part)
                fields=json.loads(raw)
                jid=submissions.submit(self.server.root,fields,self.server.production)
                return self.send(json.dumps({"id":jid}).encode(),code=202)
            except sqlite3.IntegrityError:
                return self.send(b'{"error":"This idea already exists. Find it in Projects or change the idea."}',code=409)
            except ValueError as exc:
                return self.send(json.dumps({"error":str(exc) if type(exc) is ValueError else "Invalid request."}).encode(),code=400)
            except Exception:
                return self.send(b'{"error":"Local service unavailable. Check Ollama, voice and renderer configuration."}',code=503)
        if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
                or self.headers.get("X-Studio")!="review"):
            return self.send_error(403)
        try:
            _,route,jid,decision,version=self.path.split("/")
            if route!="review" or decision not in ("send","approve","reject","regenerate"):
                return self.send_error(400)
            path,row=lookup(self.server.root,jid)
            if not all(integrations.telegram_config()):
                return self.send_error(503)
            if version!=row["hash"] or digest(artifact(path,row))!=version:
                return self.send_error(409)
            with closing(Store(path)) as store:
                integrations.notify(store,jid,None if decision=="send" else decision)
                with store.db:
                    store.event(jid,"REVIEW_SENT","Telegram")
            self.send(b'{"sent":true}')
        except Exception:
            self.send_error(409)


def continue_plan(db,jid):
    from .pipeline import produce
    with closing(Store(db)) as store:
        produce(store,jid,db.parent/"jobs")


def server(root,port):
    http=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    http.production=ThreadPoolExecutor(max_workers=1,thread_name_prefix="production")
    http.root=root.resolve()
    http.host=f"127.0.0.1:{http.server_port}"
    return http


def serve(root,port):
    with server(root,port) as http:
        print("http://"+http.host,flush=True)
        http.serve_forever()
