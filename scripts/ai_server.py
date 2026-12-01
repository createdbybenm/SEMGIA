"""Local AI analysis page next to the ESP32 recording page: http://localhost:8000 beside http://192.168.4.1.

The ESP32 page downloads every sample as semgia_sample_*.json. This server watches that folder; each new
sample is replayed through the trained AI (same live pipeline as scripts/ai_demo.py: Filter -> windows ->
features -> rest baseline -> model -> Smoother) and shown with a progress bar: the signal, GREEN = AI says
CONTRACT, YELLOW = timer label (the cue), scores, and a button per model (logreg = the official model).
Only on this PC (127.0.0.1): nothing is uploaded and data/raw is not touched.

    python scripts/ai_server.py --watch /mnt/c/Users/<you>/Downloads     # WSL
    python scripts/ai_server.py --watch C:/Users/<you>/Downloads          # Windows
Then open http://localhost:8000 (keep it open in a second tab while recording).
"""

import argparse
import json
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_demo import MODEL_NAMES, hum_peak_hz, load_models, run_ai, score  # noqa: E402

from semgia import config  # noqa: E402
from semgia.processing import Filter  # noqa: E402
from semgia.report import reject_reason  # noqa: E402

PATTERN = "semgia_sample_*.json"
POLL_S = 1.0          # look for new downloads every second
SETTLE_S = 1.0        # a file must be this old before we read it (browser still writing)
PLOT_BIN_S = 0.01     # signal sent to the page as min/max per 10 ms (2400 points for 24 s)
CONTRACT_START_S, CONTRACT_END_S = (sum(s for _, s in config.SAMPLE_STEPS[:k]) for k in (1, 2))


class Analyzer:
    """Watches the folder, analyses one file at a time in a worker thread, keeps the results."""

    def __init__(self, watch: Path, names: list[str]):
        self.watch, self.names = watch, names
        self.models: dict | None = None
        self.jobs: queue.Queue[Path] = queue.Queue()
        self.lock = threading.Lock()
        self.status = {"busy": False, "text": "", "pct": 0, "file": None, "done": 0, "last": None,
                       "error": ""}
        self.results: dict[str, dict] = {}
        self.seen: set[str] = set()

    def files(self) -> list[Path]:
        try:
            return sorted(self.watch.glob(PATTERN), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return []

    def set(self, **kw) -> None:
        with self.lock:
            self.status.update(kw)

    def start(self) -> None:
        existing = self.files()
        self.seen = {p.name for p in existing}
        if existing:                      # show the newest sample right away
            self.jobs.put(existing[0])
        threading.Thread(target=self._watch, daemon=True).start()
        threading.Thread(target=self._work, daemon=True).start()

    def _watch(self) -> None:
        while True:
            for p in self.files():
                try:
                    settled = time.time() - p.stat().st_mtime > SETTLE_S
                except OSError:
                    continue
                if p.name not in self.seen and settled:
                    self.seen.add(p.name)
                    self.jobs.put(p)
            time.sleep(POLL_S)

    def _work(self) -> None:
        while True:
            p = self.jobs.get()
            try:
                self.analyse(p)
            except Exception as e:  # noqa: BLE001 - shown on the page, server keeps running
                self.set(busy=False, error=f"{p.name}: {e}")

    def analyse(self, path: Path) -> None:
        self.set(busy=True, file=path.name, pct=2, text="Leyendo la muestra…", error="")
        payload = json.loads(path.read_text())
        meta = payload["metadata"]
        if self.models is None:
            self.set(pct=5, text="Cargando los modelos de IA (la primera vez entrena lda y forest)…")
            self.models = load_models(self.names)
        res = {"file": path.name, "meta": {k: meta.get(k, "") for k in
                                           ("subject_id", "placement_id", "muscle", "effort", "condition",
                                            "start_time_utc")}, "models": {}}
        n = len(self.models)
        for i, (name, model) in enumerate(self.models.items()):
            self.set(pct=10 + 85 * i / n,
                     text=f"IA «{name}» ({i + 1}/{n}): filtro 60 Hz → ventanas de 200 ms → características → "
                          f"modelo → suavizado…")
            sig, pred = run_ai(payload, model)
            t, p = pred.t_s.to_numpy(), pred.prediction.to_numpy()
            on = t[(t >= CONTRACT_START_S) & (p == config.CONTRACT)]
            off = t[(t >= CONTRACT_END_S) & (p == config.REST)]
            res["models"][name] = {**score(pred), "t": t.round(2).tolist(), "p": p.astype(int).tolist(),
                                   "onset_s": float(on[0] - CONTRACT_START_S) if len(on) else None,
                                   "offset_s": float(off[0] - CONTRACT_END_S) if len(off) else None}
        values = sig.value.to_numpy(float)
        res.update(signal_plot(values), notes=notes(sig, meta, values),
                   changes=[CONTRACT_START_S, CONTRACT_END_S], duration_s=len(values) / config.FS)
        with self.lock:
            self.results[path.name] = res
            done = self.status["done"] + 1
            self.status.update(busy=False, pct=100, text="Listo", last=path.name, done=done)


def signal_plot(values: np.ndarray) -> dict:
    """Notch-filtered signal (same Filter as the AI) as min/max per PLOT_BIN_S, for drawing."""
    f = Filter().process(values)
    f -= f.mean()
    b = int(PLOT_BIN_S * config.FS)
    f = f[: len(f) // b * b].reshape(-1, b)
    return {"bin_s": PLOT_BIN_S, "lo": f.min(1).round(1).tolist(), "hi": f.max(1).round(1).tolist()}


def notes(sig, meta: dict, values: np.ndarray) -> list[str]:
    """Problems the teacher should know about (quality rule + sampling-rate check)."""
    out = [r for r in reject_reason(sig, meta).split("; ") if r]
    hum = hum_peak_hz(values)
    if abs(hum - config.NOTCH_HZ) > config.NOTCH_HZ / config.NOTCH_Q:
        out.append(f"el zumbido está en {hum:.0f} Hz y no en {config.NOTCH_HZ:.0f} Hz: el ESP32 no "
                   f"muestreó a {config.FS}/s, los tiempos (y las etiquetas) no cuadran")
    return out


PAGE = Path(__file__).with_name("ai_server.html")   # the page (same look as firmware/semgia_emg/pagina.h)


def make_handler(an: Analyzer):
    class Handler(BaseHTTPRequestHandler):
        def send(self, code: int, body: str, kind: str = "application/json") -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            url = urlparse(self.path)
            f = parse_qs(url.query).get("f", [""])[0]
            if url.path == "/":
                return self.send(200, PAGE.read_text(encoding="utf-8"), "text/html")
            if url.path == "/api/state":
                with an.lock:
                    files = [{"name": p.name, "scores": {m: {"accuracy": r["accuracy"]} for m, r in
                                                         an.results[p.name]["models"].items()}
                              if p.name in an.results else None} for p in an.files()]
                    return self.send(200, json.dumps({**an.status, "files": files, "watch": str(an.watch)}))
            if url.path == "/api/result":
                with an.lock:
                    r = an.results.get(Path(f).name)
                return self.send(200, json.dumps(r)) if r else self.send(404, "{}")
            if url.path == "/api/analyse":
                p = an.watch / Path(f).name
                if p.exists() and p.match(PATTERN):
                    an.jobs.put(p)
                    return self.send(200, "{}")
            return self.send(404, "{}")

        def log_message(self, *args) -> None:  # quiet: the page polls every 0.7 s
            pass

    return Handler


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--watch", default=str(Path.home() / "Downloads"), help="browser's download folder")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--models", nargs="+", choices=MODEL_NAMES,
                   default=["logreg", "lda", "forest", "threshold"])
    a = p.parse_args()
    watch = Path(a.watch)
    if not watch.is_dir():
        sys.exit(f"Folder not found: {watch} (use --watch with your Downloads folder)")
    an = Analyzer(watch, a.models)
    an.start()
    server = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(an))
    print(f"SEMGIA AI analysis: open http://localhost:{a.port}  (watching {watch} for {PATTERN}; "
          "Ctrl+C = stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
