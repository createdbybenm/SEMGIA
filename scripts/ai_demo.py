"""Show what the AI models do on recorded samples: a web page with one picture per sample and a
button per model (threshold, logreg, lda, forest).

Each sample is replayed through the live pipeline (Filter -> Windower -> features -> rest baseline ->
model -> Smoother), exactly like save_web_sample, so this is what the AI would say live.
Picture, top: notch-filtered signal (same Filter as the AI), GREEN background = AI says CONTRACT,
orange dashed lines = where the timer label switches. Bottom: timer label 0/1 (orange) vs. AI 0/1 (green).
The AI says nothing in the first rest phase (it is the rest baseline).

Models: logreg = models/model.joblib (the official model). lda + forest are trained here on the same
TRAIN samples (clean windows, not TEST_PLACEMENTS) and cached in data/demo/models/. threshold = the floor.
Inputs: web-page downloads (semgia_sample_*.json), sample folders, or folders that contain either.

    python scripts/ai_demo.py                                          # every sample in data/raw
    python scripts/ai_demo.py "/mnt/c/Users/me/Downloads/proof that ai works" data/raw
    python scripts/ai_demo.py data/raw/sample_055 --models logreg threshold --out /tmp/plots
Output: --out/index.html (open in a browser) + PNGs + the score table on screen.
Train scores are optimistic (the models were trained on them); test (E06) is the fair number.
"""

import argparse
import html
import json
import sys
import tempfile
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")   # no window, only files
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from semgia import config  # noqa: E402
from semgia.evaluation import split_train_test  # noqa: E402
from semgia.model import ML_KINDS, MLModel, ThresholdModel  # noqa: E402
from semgia.processing import Filter  # noqa: E402
from semgia.recorder import label_at, save_web_sample  # noqa: E402
from semgia.report import reject_reason, split_of  # noqa: E402
from semgia.storage import load_sample  # noqa: E402
from train import load_all  # noqa: E402  (scripts/train.py: the official model's train samples)

MODEL_NAMES = ["threshold", *ML_KINDS]
CACHE = config.DATA_DEMO / "models"
GREEN, ORANGE, BLUE = "#22c55e", "#f59e0b", "#1d4ed8"


def load_models(names: list[str]) -> dict:
    """threshold, the official logreg, and the other ML kinds trained on the train samples (cached)."""
    models = {}
    for name in names:
        if name == "threshold":
            models[name] = ThresholdModel()
        elif name == "logreg":
            models[name] = MLModel.load()
        elif (CACHE / f"{name}.joblib").exists():
            models[name] = MLModel.load(CACHE / f"{name}.joblib")
        else:
            train, _ = split_train_test(load_all(config.DATA_RAW))
            X = np.vstack([s["X"] for s in train])
            y = np.concatenate([s["y"] for s in train])
            models[name] = MLModel(name).fit(X, y)
            models[name].save(CACHE / f"{name}.joblib")
            print(f"trained {name} on {len(train)} train samples -> {CACHE / name}.joblib")
    return models


def find_inputs(paths: list[str]) -> list[Path]:
    """JSON downloads and sample folders (folders are searched one level deep)."""
    out = []
    for p in map(Path, paths):
        if p.suffix == ".json" or (p / "signal.csv").exists():
            out.append(p)
        elif p.is_dir():
            out += sorted(p.glob("semgia_sample_*.json"))
            out += sorted(q for q in p.iterdir() if (q / "signal.csv").exists())
    return out


def load_payload(p: Path) -> tuple[str, dict, str]:
    """(name, web payload, set) for a JSON download or a sample folder."""
    if p.suffix == ".json":
        return p.stem, json.loads(p.read_text()), "new"
    df, meta = load_sample(p)
    payload = {"format": "semgia-sample-1", "metadata": meta, "values": df.value.astype(int).tolist()}
    return p.name, payload, split_of(meta.get("placement_id", ""))


def run_ai(payload: dict, model) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replay through the live pipeline. Returns (signal t_s,value,label; predictions t_s,prediction)."""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(save_web_sample(payload, root=Path(tmp), model=model))
        return pd.read_csv(d / "signal.csv"), pd.read_csv(d / "predictions.csv")


def hum_peak_hz(values: np.ndarray) -> float:
    """Strongest frequency above NOTCH_HZ/2, assuming FS. Far from NOTCH_HZ = board did not sample at FS."""
    f = np.fft.rfftfreq(len(values), 1 / config.FS)
    p = np.abs(np.fft.rfft(values - values.mean()))
    p[f < config.NOTCH_HZ / 2] = 0
    return float(f[np.argmax(p)])


def score(pred: pd.DataFrame) -> dict:
    """Agreement with the timer label (window end time), overall and per phase."""
    y = label_at((pred.t_s.to_numpy() * config.FS).round().astype(int) - 1)
    ok = pred.prediction.to_numpy() == y
    return {"accuracy": ok.mean(), "contract_found": ok[y == config.CONTRACT].mean(),
            "rest_found": ok[y == config.REST].mean()}


def runs(t: np.ndarray, on: np.ndarray):
    """(start, end) times where on is True; each prediction covers one STEP_S."""
    start = None
    for ti, o in zip(t, on):
        if o and start is None:
            start = ti - config.STEP_S
        if not o and start is not None:
            yield start, ti - config.STEP_S
            start = None
    if start is not None:
        yield start, t[-1]


def plot(path: Path, title: str, sig: pd.DataFrame, filtered: np.ndarray, pred: pd.DataFrame,
         note: str) -> None:
    fig, (ax, lab) = plt.subplots(2, 1, figsize=(12, 4.8), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for a, b in runs(pred.t_s.to_numpy(), pred.prediction.to_numpy() == config.CONTRACT):
        ax.axvspan(a, b, color=GREEN, alpha=0.35, lw=0)
    ax.plot(sig.t_s, filtered, lw=0.4, color=BLUE)
    lim = np.max(np.abs(filtered)) * 1.1 or 1
    ax.set_ylim(-lim, lim)
    changes = sig.t_s[sig.label.diff().fillna(0) != 0]
    for a in (ax, lab):
        for t in changes:
            a.axvline(t, color=ORANGE, ls="--", lw=1.2)
    ax.set_ylabel("EMG, 60 Hz notch")
    ax.set_title(title, fontsize=10)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=GREEN, alpha=0.35),
                       plt.Line2D([], [], color=ORANGE, ls="--")],
              labels=["AI says CONTRACT", "timer label switches"], loc="lower right", fontsize=8)
    if note:
        ax.text(0.01, 0.03, note, transform=ax.transAxes, fontsize=8, color="#b91c1c")
    lab.fill_between(sig.t_s, sig.label, step="post", color=ORANGE, alpha=0.35, lw=0,
                     label="timer label (0/1)")
    lab.step(pred.t_s, pred.prediction * 0.85, where="post", color=GREEN, lw=2, label="AI (0/1)")
    lab.set_yticks([0, 1], ["0 rest", "1 contract"])
    lab.set_ylim(-0.1, 1.1)
    lab.set_xlim(0, sig.t_s.max())
    lab.set_xlabel("time (s)")
    lab.legend(loc="upper right", fontsize=8, ncols=2)
    fig.tight_layout()
    fig.savefig(path, dpi=95)
    plt.close(fig)


PAGE = """<!doctype html><meta charset="utf-8"><title>SEMGIA AI demo</title>
<style>
body{font-family:system-ui;background:#fff;color:#111;max-width:1200px;margin:auto;padding:16px}
button{font-size:16px;padding:8px 16px;margin:0 6px 6px 0;border:1px solid #888;border-radius:8px;
  background:#f3f4f6;cursor:pointer}
button.on{background:#1d4ed8;color:#fff;border-color:#1d4ed8}
table{border-collapse:collapse;margin:8px 0 16px}
td,th{border:1px solid #ccc;padding:4px 10px;text-align:right}
th:first-child,td:first-child{text-align:left}img{width:100%;margin-bottom:4px}h3{margin:20px 0 4px}
.note{color:#b91c1c}
</style>
<h1>SEMGIA AI demo</h1>
<p>Green background = AI says CONTRACT. Orange = timer label (the cue: 0 rest / 1 contract).
Train scores are optimistic (the models were trained on them); <b>test</b> = the fair number.</p>
<div id="btns"></div>
<table id="sum"></table>
<div id="list"></div>
<script>
const D = __DATA__;
const pct = x => (x === null || x === undefined || isNaN(x)) ? "–" : Math.round(100 * x) + " %";
function show(m) {
  document.querySelectorAll("#btns button").forEach(b => b.className = b.dataset.m === m ? "on" : "");
  let h = "<tr><th>set</th><th>samples</th><th>agrees with cue</th>"
        + "<th>contraction found</th><th>rest found</th></tr>";
  for (const [set, s] of Object.entries(D.summary[m]))
    h += `<tr><td>${set}</td><td>${s.n}</td><td>${pct(s.accuracy)}</td>`
       + `<td>${pct(s.contract_found)}</td><td>${pct(s.rest_found)}</td></tr>`;
  document.getElementById("sum").innerHTML = h;
  document.getElementById("list").innerHTML = D.samples.map(s => {
    const r = s.scores[m];
    return `<h3>${s.name} · ${s.placement} · ${s.set} · agrees ${pct(r.accuracy)}
      (contraction ${pct(r.contract_found)}, rest ${pct(r.rest_found)})</h3>
      ${s.note ? `<div class="note">${s.note}</div>` : ""}<img src="${m}/${s.name}.png" loading="lazy">`;
  }).join("");
}
document.getElementById("btns").innerHTML = D.models.map(m => `<button data-m="${m}">${m}</button>`).join("");
document.querySelectorAll("#btns button").forEach(b => b.onclick = () => show(b.dataset.m));
show(D.models.includes("logreg") ? "logreg" : D.models[0]);
</script>
"""


def write_page(models: list[str], rows: list[dict], out: Path) -> None:
    table = pd.DataFrame([{"model": m, "set": r["set"], **r["scores"][m]} for r in rows for m in models])
    summary = {m: {s: {"n": len(g), **g[["accuracy", "contract_found", "rest_found"]].mean().to_dict()}
                   for s, g in table[table.model == m].groupby("set")} for m in models}
    samples = [{**r, "name": html.escape(r["name"]), "note": html.escape(r["note"])} for r in rows]
    data = json.dumps({"models": models, "summary": summary, "samples": samples}).replace("NaN", "null")
    (out / "index.html").write_text(PAGE.replace("__DATA__", data), encoding="utf-8")


def progress(i: int, n: int, text: str) -> None:
    done = int(30 * i / n)
    print(f"\r[{'#' * done}{'.' * (30 - done)}] {i}/{n} {text:<40}", end="", flush=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("paths", nargs="*", default=[str(config.DATA_RAW)])
    p.add_argument("--models", nargs="+", choices=MODEL_NAMES, default=MODEL_NAMES)
    p.add_argument("--out", default=str(config.DATA_DEMO / "ai_demo"), help="index.html + PNGs go here")
    p.add_argument("--all", action="store_true", help="also samples rejected in QUALITY-REPORT")
    a = p.parse_args()
    out = Path(a.out)
    models = load_models(a.models)
    for m in models:
        (out / m).mkdir(parents=True, exist_ok=True)
    inputs = find_inputs(a.paths)
    rows, n = [], len(inputs) * len(models)
    for i, path in enumerate(inputs):
        name, payload, split = load_payload(path)
        meta = payload["metadata"]
        row = {"name": name, "placement": meta.get("placement_id", ""), "set": split, "scores": {}}
        for j, (m, model) in enumerate(models.items()):
            progress(i * len(models) + j, n, f"{name} · {m}")
            sig, pred = run_ai(payload, model)
            if j == 0:
                reason = reject_reason(sig, meta)
                if reason and split != "new" and not a.all:
                    break
                filtered = Filter().process(sig.value.to_numpy(float))
                filtered -= filtered.mean()
                hum = hum_peak_hz(sig.value.to_numpy(float))
                bad_fs = abs(hum - config.NOTCH_HZ) > config.NOTCH_HZ / config.NOTCH_Q
                fs_note = (f"hum at {hum:.0f} Hz, not {config.NOTCH_HZ:.0f}: board did not sample at "
                           f"{config.FS}/s, labels are off") if bad_fs else ""
                row["note"] = "; ".join(x for x in (reason, fs_note) if x)
            s = score(pred)
            row["scores"][m] = s
            title = (f"{name} · {row['placement']} · {meta.get('subject_id', '?')} · {m}: agrees with cue "
                     f"{s['accuracy']:.0%} (contraction found {s['contract_found']:.0%}, "
                     f"rest found {s['rest_found']:.0%})")
            plot(out / m / f"{name}.png", title, sig, filtered, pred, row["note"])
        else:
            rows.append(row)
    progress(n, n, "done")
    print()
    if not rows:
        sys.exit(f"No samples found in {a.paths}")
    write_page(list(models), rows, out)
    table = pd.DataFrame([{"model": m, "set": r["set"], **r["scores"][m]} for r in rows for m in models])
    means = table.groupby(["model", "set"])[["accuracy", "contract_found", "rest_found"]].mean()
    print(means.round(3).to_string())
    print(f"\nopen: {out / 'index.html'}")


if __name__ == "__main__":
    main()
