# -*- coding: utf-8 -*-
"""
Wildlife Camera Trap Sorter — AI helper server (SpeciesNet + MegaDetector)

© 2026 Arnon Rokprai. Developed by Arnon Rokprai.

Runs on your own computer. The sorter app (CameraTrap_Sorter.html) talks to it at
http://127.0.0.1:8765 . Nothing is uploaded anywhere; photos stay on this machine.

Usage (Windows):
    venv\\Scripts\\python ct_ai_server.py --export-md  # one time: MegaDetector -> md_v5a.onnx (step 1)
    venv\\Scripts\\python ct_ai_server.py              # run the server (step 2 = SpeciesNet)
    venv\\Scripts\\python ct_ai_server.py --mock       # fake results, for testing the app

Then open  http://127.0.0.1:8765  in Chrome/Edge (the app is served from this folder).
"""
import argparse
import json
import os
import random
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
APP_FILE = "CameraTrap_Sorter.html"
OLD_APP_FILE = APP_FILE
TRIAL_LIMIT = 200  # Trial version: max files per run
IMG_EXT = (".jpg", ".jpeg", ".png")
VID_EXT = (".mov", ".mp4", ".avi", ".m4v")
CACHE_NAME = "_ct_ai_results.json"
MD_ONNX = "md_v5a.onnx"
BATCH = 16

ARGS = None
lock = threading.Lock()
model = {"state": "loading", "error": None, "obj": None, "name": None}
job = {"state": "idle", "done": 0, "total": 0, "current": "", "error": None,
       "stop": False, "started": None, "skipped": 0}
results = []          # list of summaries, in the order they finished (for ?since=)
cache = {}            # (root -> {rel: summary}) persisted next to the photos


# ----------------------------------------------------------------------------- model
def load_model():
    if ARGS.mock:
        model.update(state="ready", name="MOCK (fake results)")
        return
    try:
        from speciesnet import DEFAULT_MODEL, SpeciesNet
        print("Loading SpeciesNet (first run downloads ~200 MB, please wait)...", flush=True)
        model["obj"] = SpeciesNet(DEFAULT_MODEL, geofence=True, force_model_download=ARGS.redownload)
        model.update(state="ready", name=DEFAULT_MODEL)
        print("SpeciesNet ready:", DEFAULT_MODEL, flush=True)
    except Exception as e:  # noqa: BLE001
        msg = f"{type(e).__name__}: {e}"
        if "zip archive" in msg or "central directory" in msg:
            msg = "ไฟล์โมเดลเสียหาย (ดาวน์โหลดไม่ครบ) — ปิดหน้าต่างนี้แล้วดับเบิลคลิก repair_ai.bat | " + msg[:200]
        model.update(state="error", error=msg)
        traceback.print_exc()


def taxon_name(cls: str) -> tuple[str, str]:
    """'uuid;class;order;family;genus;species;common name' -> (common name, latin)."""
    parts = (cls or "").split(";")
    common = parts[-1] if parts else ""
    latin = ""
    if len(parts) >= 6 and parts[4] and parts[5]:
        latin = f"{parts[4]} {parts[5]}"
    else:
        for p in reversed(parts[1:6]):
            if p:
                latin = p
                break
    return common or latin, latin


def summarize(pred: dict, rel: str) -> dict:
    """Turn one SpeciesNet prediction into a compact record for the app."""
    out = {"rel": rel, "dets": [], "species": None, "score": None, "latin": None}
    if pred.get("failures"):
        out["error"] = ",".join(pred["failures"])
    for d in pred.get("detections") or []:
        if d.get("category") == "0" or d.get("label") == "whole_image":
            pc = d.get("processed_classification")
            if pc:
                d = dict(d, label="animal", conf=pc.get("score", 0))
            else:
                continue
        item = {"label": d.get("label"), "conf": round(float(d.get("conf", 0)), 3),
                "bbox": [round(float(v), 4) for v in (d.get("bbox") or [])]}
        pc = d.get("processed_classification")
        if pc:
            common, latin = taxon_name(pc.get("class", ""))
            item.update(species=common, latin=latin, sp_score=round(float(pc.get("score", 0)), 3))
        out["dets"].append(item)
    # legacy top-level fields (older speciesnet versions)
    if pred.get("prediction"):
        common, latin = taxon_name(pred["prediction"])
        out.update(species=common, latin=latin, score=pred.get("prediction_score"))
    best = max(out["dets"], key=lambda x: x["conf"], default=None)
    if best and not out["species"]:
        if best.get("species"):
            out.update(species=best["species"], latin=best.get("latin"), score=best.get("sp_score"))
        else:
            out.update(species=best["label"], score=best["conf"])
    if not out["dets"] and not out["species"]:
        out.update(species="blank", score=1.0)
    return out


def mock_prediction(path: str) -> dict:
    r = random.random()
    if r < 0.5:
        return {"filepath": path, "detections": []}
    choices = ["sambar", "gaur", "northern red muntjac", "wild boar", "asian elephant",
               "common palm civet", "human"]
    sp = random.choice(choices)
    label = "human" if sp == "human" else "animal"
    x, y = random.uniform(0.05, 0.6), random.uniform(0.1, 0.5)
    det = {"category": "1", "label": label, "conf": round(random.uniform(0.3, 0.98), 3),
           "bbox": [x, y, random.uniform(0.15, 0.35), random.uniform(0.15, 0.4)]}
    if label == "animal":
        det["processed_classification"] = {
            "class": f"x;mammalia;;;;;{sp}", "score": round(random.uniform(0.4, 0.99), 3),
            "source": "classifier"}
    return {"filepath": path, "detections": [det]}


def predict_images(paths: list[str]) -> dict:
    """Returns {path: prediction} for still images."""
    if ARGS.mock:
        time.sleep(0.05 * len(paths))
        return {p: mock_prediction(p) for p in paths}
    res = model["obj"].predict(filepaths=paths, country=job.get("country") or None,
                               run_mode="multi_thread", batch_size=8, progress_bars=False)
    return {p["filepath"]: p for p in (res or {}).get("predictions", [])}


def video_frames(path: str, every_s: float, tmpdir: str) -> list[str]:
    """Extract one frame every `every_s` seconds to JPGs; returns their paths."""
    import cv2  # installed together with speciesnet (via yolov5)
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, int(round(fps * every_s)))
    out = []
    for i in range(0, max(n, 1), step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            break
        fp = os.path.join(tmpdir, f"f{len(out):03d}.jpg")
        cv2.imwrite(fp, frame)
        out.append(fp)
        if len(out) >= 30:
            break
    cap.release()
    return out


def predict_video(path: str, rel: str, every_s: float) -> dict:
    if ARGS.mock:
        time.sleep(0.2)
        s = summarize(mock_prediction(path), rel)
        s["frames"] = 5
        return s
    with tempfile.TemporaryDirectory() as td:
        frames = video_frames(path, every_s, td)
        if not frames:
            return {"rel": rel, "dets": [], "species": None, "error": "cannot read video"}
        preds = predict_images(frames)
        sums = [summarize(preds.get(f, {}), rel) for f in frames]
    # keep the frame whose most confident detection is highest
    def best_conf(s):
        return max((d["conf"] for d in s["dets"]), default=0)
    best = max(sums, key=best_conf)
    best["frames"] = len(frames)
    best["best_frame_s"] = sums.index(best) * every_s
    return best


def export_megadetector():
    """Export the MegaDetector v5a used inside SpeciesNet to ONNX for the browser (step 1)."""
    import torch
    from speciesnet import DEFAULT_MODEL
    from speciesnet.detector import SpeciesNetDetector
    print("Loading MegaDetector from SpeciesNet...", flush=True)
    det = SpeciesNetDetector(DEFAULT_MODEL)
    m = det.model.float().cpu().eval()
    for mod in m.modules():
        if type(mod).__name__ == "Detect":
            mod.export = True
            mod.dynamic = True
            mod.inplace = False
    dummy = torch.zeros(1, 3, 768, 1280)
    out = os.path.join(HERE, MD_ONNX)
    kw = dict(opset_version=17, input_names=["images"], output_names=["output"],
              dynamic_axes={"images": {2: "height", 3: "width"}, "output": {1: "anchors"}},
              do_constant_folding=True)
    print("Exporting to", out, "(this takes a few minutes)...", flush=True)
    with torch.no_grad():
        try:
            torch.onnx.export(m, dummy, out, dynamo=False, **kw)
        except TypeError:
            torch.onnx.export(m, dummy, out, **kw)
    print(f"Done: {out}  ({os.path.getsize(out) / 1e6:.0f} MB)", flush=True)
    try:
        import numpy as np
        import onnxruntime as ort
        sess = ort.InferenceSession(out, providers=["CPUExecutionProvider"])
        y = sess.run(None, {"images": np.zeros((1, 3, 768, 1280), np.float32)})[0]
        print("Check OK, output shape:", y.shape, flush=True)
    except ImportError:
        print("(onnxruntime not installed - skipped the check)", flush=True)


# ----------------------------------------------------------------------------- jobs
def cache_path(root: str) -> str:
    return os.path.join(root, CACHE_NAME)


def load_cache(root: str) -> dict:
    if root in cache:
        return cache[root]
    c = {}
    try:
        with open(cache_path(root), encoding="utf-8") as f:
            c = json.load(f)
    except Exception:  # noqa: BLE001
        pass
    cache[root] = c
    return c


def save_cache(root: str):
    try:
        tmp = cache_path(root) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache[root], f, ensure_ascii=False)
        os.replace(tmp, cache_path(root))
    except Exception as e:  # noqa: BLE001
        print("Could not save cache:", e, flush=True)


def to_abs(root: str, rel: str) -> str:
    return os.path.normpath(os.path.join(root, *rel.replace("\\", "/").split("/")))


def run_job(root: str, rels: list[str], videos: bool, every_s: float, force: bool):
    rels = list(rels)[:TRIAL_LIMIT]  # trial version cap
    c = load_cache(root)
    todo = []
    for rel in rels:
        low = rel.lower()
        is_vid = low.endswith(VID_EXT)
        if not (low.endswith(IMG_EXT) or (videos and is_vid)):
            continue
        if not force and rel in c and not c[rel].get("error"):
            with lock:
                results.append(c[rel])
            job["skipped"] += 1
            continue
        todo.append(rel)
    job.update(total=len(todo), done=0)
    imgs = [r for r in todo if r.lower().endswith(IMG_EXT)]
    vids = [r for r in todo if r.lower().endswith(VID_EXT)]
    try:
        for i in range(0, len(imgs), BATCH):
            if job["stop"]:
                break
            chunk = imgs[i:i + BATCH]
            job["current"] = chunk[0]
            paths = {to_abs(root, r): r for r in chunk}
            preds = predict_images(list(paths))
            for p, rel in paths.items():
                s = summarize(preds.get(p, {"failures": ["NOT_PROCESSED"]}), rel)
                c[rel] = s
                with lock:
                    results.append(s)
            job["done"] += len(chunk)
            save_cache(root)
        for rel in vids:
            if job["stop"]:
                break
            job["current"] = rel
            try:
                s = predict_video(to_abs(root, rel), rel, every_s)
            except Exception as e:  # noqa: BLE001
                s = {"rel": rel, "dets": [], "species": None, "error": str(e)}
            c[rel] = s
            with lock:
                results.append(s)
            job["done"] += 1
            if job["done"] % 5 == 0:
                save_cache(root)
        save_cache(root)
        job["state"] = "stopped" if job["stop"] else "done"
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        job.update(state="error", error=f"{type(e).__name__}: {e}")
        save_cache(root)


# ----------------------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):  # quieter console
        if not any(k in (a[0] if a else "") for k in ("/api/status", "/api/results")):
            sys.stderr.write("%s\n" % (fmt % a))

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html", "/" + APP_FILE, "/" + OLD_APP_FILE):
            fp = os.path.join(HERE, APP_FILE)
            if not os.path.exists(fp):
                fp = os.path.join(HERE, OLD_APP_FILE)
            if not os.path.exists(fp):
                return self._json({"error": f"put {APP_FILE} next to this script"}, 404)
            data = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            # enables multi-threaded WebAssembly for the in-browser detector
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
            self.end_headers()
            self.wfile.write(data)
            return
        if u.path == "/model/" + MD_ONNX:
            fp = os.path.join(HERE, MD_ONNX)
            if not os.path.exists(fp):
                return self._json({"error": "run: python ct_ai_server.py --export-md"}, 404)
            size = os.path.getsize(fp)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self._cors()
            self.end_headers()
            with open(fp, "rb") as f:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        break
                    self.wfile.write(b)
            return
        if u.path == "/api/status":
            md = os.path.join(HERE, MD_ONNX)
            return self._json({"server": "ct-ai", "version": 1,
                               "md_model": MD_ONNX if os.path.exists(md) else None,
                               "md_size": os.path.getsize(md) if os.path.exists(md) else 0,
                               "model": {k: model[k] for k in ("state", "error", "name")},
                               "job": {k: job.get(k) for k in ("state", "done", "total", "current",
                                                                "error", "skipped", "started")},
                               "results": len(results)})
        if u.path == "/api/results":
            since = int(parse_qs(u.query).get("since", ["0"])[0])
            with lock:
                chunk = results[since:]
            return self._json({"results": chunk, "next": since + len(chunk)})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            body = self._body()
        except Exception:  # noqa: BLE001
            return self._json({"error": "bad json"}, 400)
        if u.path == "/api/check":
            root = body.get("root", "")
            sample = body.get("files", [])[:50]
            if not os.path.isdir(root):
                return self._json({"ok": False, "error": f"ไม่พบโฟลเดอร์: {root}"})
            found = [r for r in sample if os.path.exists(to_abs(root, r))]
            missing = [r for r in sample if r not in found][:5]
            cached = len(load_cache(root))
            return self._json({"ok": len(found) > 0, "found": len(found), "checked": len(sample),
                               "missing": missing, "cached": cached})
        if u.path == "/api/run":
            if model["state"] != "ready":
                return self._json({"ok": False, "error": "โมเดลยังไม่พร้อม: " + model["state"]})
            if job["state"] == "running":
                return self._json({"ok": False, "error": "กำลังรันอยู่แล้ว"})
            root = body.get("root", "")
            if not os.path.isdir(root):
                return self._json({"ok": False, "error": f"ไม่พบโฟลเดอร์: {root}"})
            with lock:
                results.clear()
            job.update(state="running", done=0, total=0, current="", error=None, stop=False,
                       skipped=0, started=time.time(), country=body.get("country") or "THA")
            t = threading.Thread(target=run_job, daemon=True, args=(
                root, body.get("files", []), bool(body.get("videos")),
                float(body.get("every_s") or 2), bool(body.get("force"))))
            t.start()
            return self._json({"ok": True})
        if u.path == "/api/stop":
            job["stop"] = True
            return self._json({"ok": True})
        self._json({"error": "not found"}, 404)


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--mock", action="store_true", help="fake results for testing the app")
    ap.add_argument("--export-md", action="store_true", help="export MegaDetector to ONNX and exit")
    ap.add_argument("--redownload", action="store_true", help="download the model files again (fixes corrupted downloads)")
    ARGS = ap.parse_args()
    if ARGS.export_md:
        export_megadetector()
        return
    threading.Thread(target=load_model, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler)
    print(f"Camera Trap AI server: open http://127.0.0.1:{ARGS.port}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
