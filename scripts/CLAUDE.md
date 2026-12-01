# scripts/ – command line tools (thin wrappers around semgia/)

| Script | Does | Example |
|---|---|---|
| `record.py` | recording app: live plot + AI, "Collect sample" button, metadata form, 24 s cues | `python scripts/record.py --source mock` |
| `import_web.py` | web-interface downloads (`semgia_*.json`) → `data/raw/sample_NNN/`, `calibration_EXX/` | `python scripts/import_web.py` |
| `make_mock_samples.py` | fake samples instantly → `data/synthetic/` (5 placements × 10) | `python scripts/make_mock_samples.py` |
| `train.py` | clean windows of all **train** samples → `models/model.joblib` (`--kind logreg\|lda\|forest`) | `python scripts/train.py --data data/synthetic` |
| `evaluate.py` | leave-one-placement-out on train placements: threshold floor vs. logreg/lda/forest; `--final` = test once; `--out x.md` | `python scripts/evaluate.py` |
| `export_metadata.py` | `data/metadata.csv` (course columns + `file_name` + our fields) | `python scripts/export_metadata.py` |
| `check_quality.py` | quality rule → `QUALITY-REPORT.md` (train/evaluate skip rejected samples) | `python scripts/check_quality.py` |
| `ai_demo.py` | trained AI on samples (JSON downloads or folders): `index.html` with one picture per sample, a button per model (threshold/logreg/lda/forest) | `python scripts/ai_demo.py data/raw` |
| `ai_server.py` | **live AI demo page** `http://localhost:8000`: watches Downloads, analyses every new web-page sample automatically (progress bar, model buttons). Step by step: `docs/ai_demo.md` | `python scripts/ai_server.py` (Linux: watches `~/Downloads`; WSL: `--watch /mnt/c/Users/<you>/Downloads`) |
| `first_look.py` | one PNG per sample → `figures/first_look/`: check TRIM_S and thresholds by eye | `python scripts/first_look.py --samples sample_001` |
| `upload_sample.py` | push offline-recorded samples to Azure | `python scripts/upload_sample.py data/raw/sample_007` |
| `delete_sample.py` | privacy: delete a sample locally + in Azure (blobs, table rows) | `python scripts/delete_sample.py sample_007` |

## record.py
- **Backup/demo only.** The real recording happens in the ESP32 web page (`firmware/semgia_emg/`). Keep record.py working and
  in line with the same file format, but don't add big features here.
- GUI: tkinter + embedded matplotlib. `App` holds the logic (`tick()` = read → predict → record),
  `run_gui()` only displays it. `--no-gui` runs the same `App` headless (used for testing). Keep it that way.
- Flags: `--source mock|serial|file`, `--port COM3`, `--model threshold|ml`, `--no-upload`, `--font-scale 2`,
  headless: `--no-gui --count 3 --subject P001 --operator OP01 --placement-id E01`.
- The form is pre-filled from the newest sample's metadata.json. Dropdown choices come from `config.py`.
- Predictions need a rest baseline → nothing is shown before second 8 of the first sample.
- Subject screen: big cue + "Sample 4 of 10 · E01" (`config.SAMPLES_PER_PLACEMENT`) + a beep at start, each switch, end.
- **Demo fallback:** `--source file --file data/raw/sample_NNN/signal.csv` replays a recording. "Collect sample"
  rewinds the file so the cues match it; output goes to `data/demo/` (gitignored), never `data/raw/`, no upload.

## ai_server.py / ai_demo.py (AI demo, 2026-11-30)
- Both replay a sample through `save_web_sample` with the chosen model = the live pipeline, no second feature path.
- `logreg` = `models/model.joblib` (official). `lda`/`forest` are trained on the train placements on first use and
  cached in `data/demo/models/` (gitignored); they never replace `models/model.joblib`.
- `ai_server.py`: stdlib HTTP server on 127.0.0.1 only, page = `ai_server.html` (same look as `pagina.h`). Nothing is
  uploaded or written to `data/raw`. It flags samples whose hum is not at 60 Hz (= ESP32 did not sample at 1000/s).

## Rules
- Scripts import from `semgia`. No signal-processing logic in here.
- Each script starts with a docstring showing how to run it. Keep it up to date.
- Every script must work with mock data (no hardware, no Azure).
- `evaluate.py --final` opens the test set. Run it once, at the end. Never commit outputs made from `data/synthetic`.
