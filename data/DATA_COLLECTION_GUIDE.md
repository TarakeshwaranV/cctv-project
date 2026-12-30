# Data Collection Guide (DO NOT PUSH DATASETS TO GITHUB)

All files placed inside `data/datasets/` are **automatically gitignored** by `.gitignore`.
Share heavy clips between teammates via **Google Drive / OneDrive / USB**, NOT Git.

---

## PART 1 - TARAKESHWaranV (75% Backend) Video & Model Data Collection

Collect **short, clean MP4 clips (15 - 60 seconds each, 720p/1080p, 15 - 30 fps)** plus fine-tuning images where noted. Name files clearly using `module_scenario_nn.mp4`.

| Folder | Module | What to Collect | Recommended Target | Best Sources |
| :--- | :--- | :--- | :--- | :--- |
| `data/datasets/01_crowd_crush/` | **Mod 1** CPI, Optical Flow, Surge Forecast | 1) Calm walking crowd (control/negative)<br>2) Dense slow bottleneck / station queue<br>3) Fast surging / opposing counter-flow / panic scatter | **6 - 8 clips** (incl. 2 calm + 4 dense/surge) | **MOT20** (`motchallenge.net/data/MOT20`), **PETS 2009**, **Pexels/Pixabay** (`railway station crowd`, `concert crowd`, `festival entrance`) |
| `data/datasets/02_fire_smoke/` | **Mod 2** Fire & Early Smoke + `k`-of-`N` filter | 1) Early gray smoke plume video<br>2) Visible flame / fire CCTV clip<br>3) **Hard negatives:** sunset/orange shirts/red brake lights/headlights (tests false-alarm filter!)<br>4) **Optional training set:** D-Fire YOLO subset | **5 - 6 video clips** (2 smoke, 2 fire, 2 hard negatives) + optional D-Fire subset | **D-Fire** (`github.com/gaia-solutions-on-demand/DFireDataset` / Roboflow), **UCF-Crime** (`Arson` / `Explosion` subset), **Pexels** |
| `data/datasets/03_fall_collapse/` | **Mod 2** YOLO-Pose Fall & `T_fall` Dwell Timer | 1) Person falling and staying still >= 5 sec<br>2) Person slipping & getting back up quickly (< 2 sec)<br>3) **Hard negatives:** sitting down, tying shoe, bending over | **5 - 6 clips** (3 true falls, 2 - 3 false-alarm tests) | **UR Fall Detection Dataset** (`fenix.ur.edu.pl/~mkepski/ds/uf.html` / Kaggle mirror) + **self-recorded phone video** (safest & fastest!) |
| `data/datasets/04_blocked_exit/` | **Mod 2** Polygon Exit & Restricted Zone | 1) Doorway/corridor with normal exit flow<br>2) Exit blocked by boxes, chair, parked scooter, or standing group<br>3) Person crossing into a "restricted" area | **3 - 4 clips** (easy to record on your phone/corridor!) | **Self-recorded corridor/doorway clips** (best because you know exact polygon coordinates!) + **PETS 2009** |
| `data/datasets/05_waterlogging/` | **Mod 2** Toggleable Flood / Debris Mode | 1) Wet/flooded road or underpass CCTV-angle clip<br>2) Dry road/corridor (negative baseline) | **3 - 4 clips** (2 flooded, 2 dry negatives) | **Roadway Flooding / FloodIMG** (Kaggle) + **Pexels/Pixabay** (`flooded street cars`, `monsoon road traffic`) |
| `data/datasets/06_unattended_bag/` | **Mod 2** Unattended / Abandoned Item | 1) Person puts backpack down and walks away (> 30 sec)<br>2) Person holding/wearing bag while standing still (negative!) | **3 - 4 clips** (2 true abandoned, 1 - 2 held-bag negatives) | **PETS 2006 / AVSS 2007** + **self-recorded** hallway clip (highest accuracy for demo!) |
| `data/datasets/07_multicam_spillover/` | **Mod 4** Cross-Camera Tracking & Spillover | **Paired clips** from 2 angles of the same hallway/gate where a group exits Cam A and enters Cam B 5 - 20 sec later | **2 paired sets** (4 clips: `pair1_camA.mp4`, `pair1_camB.mp4`, etc.) | **Record with 2 phones side-by-side** (easiest & proves real spillover!) or **PETS 2009** multi-view (`View_001` & `View_005`) |
| `data/datasets/08_privacy_raw_test/` | **Mod 4** Face & Plate Blur QA | 1) Close-up walking faces (bright & low-light)<br>2) Vehicles with visible license plates<br>3) Group shot to test detection **before vs. after blur** | **3 - 4 clips** (keep strictly private/local!) | **Self-recorded** consenting team/street test clips or **Pexels** (`city crosswalk people`, `parking lot cars`) |

### Minimum Day-1 Priority Order (for Tarakeshwaran)
1. First grab **2 crowd clips + 1 calm clip** (`01_crowd_crush/`) so CPI & optical flow can be built right away.
2. Grab **1 fire + 1 smoke + 1 orange-shirt negative** (`02_fire_smoke/`).
3. Record quick **phone clips** for `03_fall_collapse/`, `04_blocked_exit/`, `06_unattended_bag/`, and `07_multicam_spillover/` (recording them yourself takes 15 minutes and beats spending hours hunting watermarked stock videos!).
4. Keep **10 - 15 sec clips** for fast debugging; keep **1 - 2 min clips** for final benchmarks.

---

## PART 2 - PREM (25% Backend: Forensics, Alerts, PDF, Simulator, QA) Data Collection

Prem does **NOT** need a GPU or giant training datasets! Prem collects **lightweight test/validation assets** inside `data/datasets/09_prem_qa_benchmarks/`:

| Item | Module / Task | What Prem Should Collect / Prepare | Purpose |
| :--- | :--- | :--- | :--- |
| **1. Sample Ground-Truth Manifest (`gt_labels.csv`)** | Benchmark Runner (`B15`) | Simple CSV listing each test clip's filename + expected hazard + approximate start timestamp (`clip,expected_hazard,start_sec,end_sec,is_negative`) | Measures true positives, false positives, detection lead time & `k`-of-`N` false-alarm drop rate |
| **2. Blurred vs. Unblurred Test Frames (5 - 10 JPGs)** | Hash Chain & PDF (`B03`, `B09`) | Sample redacted JPEG snapshots (can be dummy/blurred frames until Tarakeshwaran hits G2) | Tests SHA-256 chaining, **tamper detection** (flip 1 byte!), and PDF image embedding |
| **3. Sample Alert & Playbook Test Cases (JSON)** | AlertManager & Playbooks (`B06`, `B08`) | 10 realistic `AlertEvent` JSON fixtures covering all 10 `HazardType` values & all 4 `Severity` levels (`INFO/WARN/HIGH/CRITICAL`) | Verifies cooldown suppression, webhook formatting, and EN/HI/TA playbook completeness |
| **4. Official Multilingual Emergency Copy** | Playbooks (`B08`) | Verified clear, calm **English, Hindi, and Tamil** PA announcement & SMS dispatch strings per hazard (reviewed so translations are accurate & natural!) | Makes Module 5 playbooks genuinely usable & accurate in demos |
| **5. Webhook Sandbox Channel** | Webhooks (`B07`) | Create 1 private **Discord test server webhook URL** (or Telegram test bot) stored locally in `.env` (NEVER committed!) | Proves live push notifications working end-to-end |
| **6. Benchmark Reference Notes** | Report / CSV (`B15`) | Grab 2 short public clips (1 dense crowd from MOT20/PETS, 1 fire/smoke from D-Fire video samples) + note frame count, resolution, and FPS | Produces real reproducible CSV numbers for the final college report & PPT |
| **7. Sample Simulator Scenarios** | Stress Simulator (`B11`) | Define 4 scripted timing presets (`normal`, `gradual_surge`, `blocked_exit_crush`, `fire_panic_scatter`) | Gives consistent, repeatable 1-click interview demos |

---

## PART 3 - HARSHA (100% Frontend) Sample Assets

Harsha only needs:
- `docs/mock_payloads/sample_events.json` (already committed!)
- 2 - 3 lightweight **placeholder blurred preview JPGs** for developing the UI Timeline/Forensics pages before Gate G2.
- Final clean **dark-mode dashboard screenshots** saved under `docs/screenshots/` on Days 27 - 28.

---

## Licensing & Ethics Reminder
- Do **NOT** redistribute downloaded academic datasets publicly on GitHub or YouTube.
- Always **blur faces/plates** before sharing screenshots, PDF reports, or demo recordings.
- Only record consenting classmates/friends for self-recorded test clips.
