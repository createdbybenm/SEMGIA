# firmware/ – microcontroller code

| Folder | Board | Use |
|---|---|---|
| `semgia_emg/` | **ESP32** | **Main recording path.** Samples GPIO 34 at 1 kHz, Wi-Fi hotspot + web page for calibration and samples |
| `emg_serial/` | Arduino Uno | Backup only: prints one ADC value per line for `record.py --source serial` |

`semgia_emg/` = one ESP32, nothing else. `semgia_emg.ino` only samples and serves raw ADC counts (`GET /datos`);
`pagina.h` (the web page, runs in the browser) does everything else: live RMS + % activation, calibration
(prepare 3 s / rest 5 s / max 5 s → rest + max RMS), the 24 s samples and the downloads for `import_web.py`.
Button "3· Ver análisis IA" opens `scripts/ai_server.py` (`http://localhost:8000`, `URL_IA`) in its own **window**:
the ESP page must stay visible. Chrome slows hidden tabs (1 poll/s, later 1/min) → page falls behind → samples lost.
The banner turns yellow when the measured rate is > 5 % off 1000 samples/s (`TASA_TOL`): don't record then.
`/datos` sends up to 4 s per reply (`MAX_REPLY`) and the page asks again at once while behind, so it catches up.

## Front end now: our own 3-electrode filter board (since 2026-11-30)
| From | ESP32 pin |
|---|---|
| board **output** (one signal, 0–3.3 V) | **GPIO 34** (`PIN_EMG`) – same pin as the SEN0240, firmware unchanged |
| board **GND** | **GND** (must be shared, also when the board has its own battery) |
| board **+3.3 V** | **3V3** (unless it has its own battery) |
- Electrodes: 2 on the muscle belly along the fibres (amplifier + and −), the 3rd (reference) to the board's reference,
  on a bony spot. Single 3.3 V supply → the reference usually has to sit at mid-supply (~1.65 V), not 0 V, or the
  output sticks at 0 V.
- First check (Serial, 2026-11-30): rest level ≈ 1862 counts, RMS ≈ 5 quiet, 100–250 active. Flat `level 0` = no
  power / no shared GND / output stuck. Raw or envelope and the 60 Hz hum level are not checked yet (MEMORY.md).
- **Safety:** the reference electrode is wired to ESP32 GND → USB → laptop: laptop **on battery**, charger unplugged.

## SEN0240 wiring (used for all 11-21 data, E01–E06; stopped working 2026-11-30)
| Sensor cable | Pin label on sensor | ESP32 pin |
|---|---|---|
| **blue** | `A` – analog signal 0–3.0 V | **GPIO 34** (`PIN_EMG`, ADC1) |
| **red** | `+` – supply 3.3–5.5 V | **3V3** (or 5V/VIN when powered by USB) |
| **black** | `-` – 0 V | **GND** |
- The output is **analog** (amplified ×1000, 20–500 Hz, nominal centre 1.5 V; measured rest ≈ 1650 counts), not digital and not an
  envelope → analog pin, `RAW_SIGNAL = True`.
- ADC1 pins only (GPIO 32–39). ADC2 pins do not work while Wi-Fi is on. GPIO 34–39 are input-only, which is fine.
- Colours: Gravity standard. If your cable differs, follow the `A / + / -` labels on the sensor board.
- Dry electrodes along the muscle direction, strap tight on bare skin. No gel.
- **Safety:** the person may only be connected to battery-powered electronics: laptop unplugged from mains while
  the sensor is on the skin.

## Flashing `semgia_emg`
1. Arduino IDE with the ESP32 core (tested: esp32 3.3.12). No extra libraries.
2. File → Open → `firmware/semgia_emg/semgia_emg.ino`. Board **ESP32 Dev Module**, the board's COM port → Upload.
   Stuck at `Connecting....` → hold **BOOT** until it starts.
   Terminal instead of the IDE (Linux/macOS/Windows, no VS Code needed), once:
   `arduino-cli core install esp32:esp32@3.3.12 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json`,
   then `arduino-cli compile --fqbn esp32:esp32:esp32 -u -p /dev/ttyACM0 firmware/semgia_emg` (port: `ls /dev/ttyACM* /dev/ttyUSB*`;
   Linux: user in group `uucp`/`dialout`). Opening the port resets the board; a program that keeps the port open
   (Serial Monitor, a logger) blocks the upload. Python reader that does not hold the board in reset: set
   `dtr = rts = False` before `open()` (pyserial).
3. Serial Monitor 115200: prints the Wi-Fi name, channel and `http://192.168.4.1`, then every second `samples/s 1000`,
   the last second of signal (`level` = mean, `RMS` = 200 ms windows like the page, `min`/`max`; own board at rest:
   level ≈ 1862, RMS ≈ 5; SEN0240: level ≈ 1650, RMS 25–60 on skin; min 0 or max ≥ 3720 = clipped / wiring problem),
   free RAM / largest free block and
   the slowest `/datos` reply (a few ms = good link; ≥ 200 ms = slow Wi-Fi, see Pitfalls). Works without Wi-Fi.
4. Laptop: Wi-Fi `SEMGIA-EMG` (password `fisio1234`, local hotspot only) → `http://192.168.4.1`.
5. Check: the live graph moves when the muscle contracts. Recording steps: `docs/protocol.md`.
Compile check without a board (used for PRs): Arduino IDE's bundled `arduino-cli compile --fqbn esp32:esp32:esp32 firmware/semgia_emg`.

## Contracts (change only together with the Python side)
- Web page downloads → `scripts/import_web.py` (`semgia/recorder.py:save_web_sample`): format `semgia-sample-1` /
  `semgia-calib-2`, `values` = raw 12-bit ADC counts (24 000 per sample, 13 000 per calibration). Page constants
  marked `= config.X` (`PASOS`, `PASOS_CAL`, `VENT`, dropdowns, `N_PLAN`, …) must match `semgia/config.py`:
  `tests/test_sources_storage.py::test_web_page_constants_match_config` fails otherwise.
- Serial path (`emg_serial`, frozen – `semgia/sources.py:SerialSource`): `"<value>\n"`, 115200 baud, FS = 1000.

## Pitfalls
- SEN0240 saturates at 3.0 V ≈ 3720 counts (not 4095): the quality check does not see that. Look at the plot.
- 2026-11-30 the SEN0240 failed: rest level 1650 → ~2450, RMS 14–16 on skin, no change on contraction, in air pinned
  at ~3700. New wires did not help; not measured further (sensor vs ESP32 input). Same firmware read it before.
- Use `micros()`/timer-based sampling, never `delay()`, or the sampling rate drifts.
- Keep the web page in the foreground during a sample (browser > 8 s behind → sample aborted, repeat it).
- **Page lags (countdown freezes, then jumps) = slow Wi-Fi link, not the page.** The page runs at 60 fps; it only shows
  data once it has arrived. 2026-11-30: on channel 1 / 40 MHz (old default) ping to the board was 54–1388 ms at 1 m
  and −46 dBm, with 10 networks on channel 1 nearby. Now `AP_CHANNEL` = 11 at 20 MHz. Check the air with
  `nmcli -f SSID,CHAN,SIGNAL dev wifi list` and pick the emptiest of 1 / 6 / 11; check the link with
  `ping 192.168.4.1` (a few ms = good).
