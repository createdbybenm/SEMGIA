# AI demo: record a new sample, see the trained AI on it

Goal: record one sample on the ESP32 page and show, a few seconds later, what the trained AI
(`models/model.joblib`, logistic regression) says about it.

- **ESP32** (`firmware/semgia_emg/`) = recording: sensor → web page `http://192.168.4.1` → download `semgia_sample_*.json`.
- **Laptop** (`scripts/ai_server.py`) = AI: watches the download folder → page `http://localhost:8000` with the result.

The AI cannot run on the ESP32 (Python / scikit-learn), so the work is split. Nothing is uploaded, `data/raw/` is not touched.

## A. Once per laptop (Linux)

1. Get the code and the Python packages:
   ```bash
   git clone https://github.com/createdbybenm/SEMGIA.git && cd SEMGIA     # or: cd SEMGIA && git pull
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Arduino IDE 2 → Boards Manager → **esp32 by Espressif**, version 3.3.12.
3. Serial port access (once, then log out and in again): `sudo usermod -aG dialout $USER`.
4. Browser: downloads must be saved **without asking**, to your download folder
   (Chrome: Settings → Downloads → "Ask where to save each file" off. Firefox: Settings → Downloads → "Save files to").

Windows/WSL: same steps in WSL. The Arduino IDE on Windows cannot open sketches in `\\wsl.localhost\…`:
copy `firmware/semgia_emg/` to `C:\Users\<you>\Documents\Arduino\semgia_emg\` and open it there.

## B. Flash and check the ESP32 (once per board / after a firmware change)

1. Arduino IDE → File → Open → `firmware/semgia_emg/semgia_emg.ino` (two tabs: `.ino` and `pagina.h`).
   Board **ESP32 Dev Module**, port `/dev/ttyUSB0` or `/dev/ttyACM0` (Windows: `COMx`) → **Upload**.
   No IDE: `arduino-cli` from a terminal works too (`firmware/CLAUDE.md`).
   Stuck at `Connecting....` → hold **BOOT** until it starts.
2. Tools → Serial Monitor, **115200** baud. Every second: `samples/s 1000` and the signal's `level` / `RMS` / `min` / `max`
   (own filter board at rest: level ≈ 1862, RMS ≈ 5).
   Not ≈ 1000 → don't record. Value ≈ 0 or ≈ 4095 → check the wiring (`firmware/CLAUDE.md`).

## C. Before each demo

1. **Unplug the laptop charger** (safety: the person is connected to the sensor; also less 60 Hz hum).
2. Start the AI server in a terminal and keep it open:
   ```bash
   cd SEMGIA && source .venv/bin/activate
   python scripts/ai_server.py --watch "$(xdg-user-dir DOWNLOAD)"      # Windows/WSL: --watch /mnt/c/Users/<you>/Downloads
   ```
   It prints `open http://localhost:8000`.
3. Connect the laptop to Wi-Fi **SEMGIA-EMG** (password `fisio1234`).
   Linux: `nmcli dev wifi connect SEMGIA-EMG password fisio1234`. It has no internet; that is normal.
4. Browser → `http://192.168.4.1` → banner **green, ≈ 1000 muestras/s**.
5. Click **"3· Ver análisis IA"**: the analysis opens in its **own window**. Put both windows side by side.
   Never put the ESP32 page in a background tab or minimise it: the browser slows it down and samples get lost.

## D. Record one sample (ESP32 page)

1. Sensor on the muscle (hamstrings), strap tight on bare skin. Person relaxed.
   Check: raw plot = calm, thin band; RMS curve rises clearly on a short test contraction.
2. Sujeto **P002**, Operador **OP01**, Colocación = a **new** number (E07, E08, …; E01–E06 are the report data).
3. **"1· Calibrar colocación"** → follow PREPÁRESE / REPOSO / ¡MÁXIMO!. Must be accepted (max ≥ 2 × rest).
4. **"2· Tomar muestra"** → muscle hamstrings, side, effort, condition → **Comenzar**.
   The person follows REPOSO 8 s → ¡CONTRAIGA! 8 s → REPOSO 8 s. Keep the page visible for all 24 s.
5. The browser downloads `semgia_sample_E07_….json`.

## E. Show the result (analysis window)

Within ~1 s the banner turns yellow with a progress bar (filter → windows → features → model), then shows:

| What | Meaning |
|---|---|
| Green background | AI says CONTRACT (one decision every 100 ms) |
| Yellow bar / dashed lines | the cue from the timer: 8–16 s = contract (label 1), else rest (label 0) |
| "La IA coincide con la consigna" | share of 100 ms decisions that match the cue |
| "Contracción / Reposo detectado" | share found inside the contract phase / the last rest phase |
| "Retraso" | seconds from the cue to the AI's switch (start / end of the contraction) |
| 0–8 s | the AI says nothing: the first rest is its rest baseline |

- Buttons **logreg (oficial) / lda / forest / threshold** switch the model. `threshold` = the simple floor;
  the trained models should beat it clearly.
- The list at the bottom = all samples in the download folder; click one to see it again.
- **Red ⚠ notes** = the sample does not count (wrong subject, clipping, ESP32 not at 1000/s). Record it again.
- Official numbers for the report: test placement E06, never used in training:
  **0.887 all windows / 0.949 clean windows** (`docs/report/results_test.md`). All old samples as pictures:
  `python scripts/ai_demo.py data/raw` → `data/demo/ai_demo/index.html`.

## If something goes wrong

| Problem | Fix |
|---|---|
| ESP32 page: "Sin conexión con el ESP32" | laptop left the SEMGIA-EMG Wi-Fi (it has no internet) → reconnect, reload the page |
| Banner yellow, ≈ 500 muestras/s | ESP32 page hidden / in a background tab, or too far from the ESP32 → bring it to the front, move closer |
| Countdown freezes, then jumps | slow Wi-Fi link: `ping 192.168.4.1` should be a few ms. Busy channel → other `AP_CHANNEL` (`firmware/CLAUDE.md`) |
| `ModuleNotFoundError: numpy` when starting `ai_server.py` | system Python, not the project's → `source .venv/bin/activate` first |
| Sample aborted "se perdieron datos" | same as above; record again |
| Calibration rejected | no contraction in the signal: electrode contact, strap, laptop on battery |
| Analysis page: "Sin conexión con el servidor local" | `ai_server.py` is not running → start it again (C.2) |
| Nothing appears after a sample | browser asked where to save, or saves elsewhere → `--watch` must be the folder the file lands in |
