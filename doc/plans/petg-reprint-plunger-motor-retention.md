# Next-Iteration Plan: Plunger Stability, Motor Axial Seat & Dev Disassembly (PETG Reprint)

**Branch:** `update-models`  
**Baseline Commit:** `9e7075f` (*Refactor Pump.FCStd housing and stiffen rear motor mount (#2)*)  
**Target Model:** `housing/Pump.FCStd`  
**Evidence Source:** `../notes/housing_and_sensor_verification.md` (PLA test campaign, 2026-12-08)

---

## 1. Summary of PLA Test Findings & Root Causes

The `9e7075f` rear-housing refactor verified Issue #2's rear cover flex as fixed (`-0.10 U` / `~0.01 mm` on rear press with glued PCB), but the PLA print campaign exposed three remaining mechanical issues to resolve before the PETG reprint:

| Observation (Test Report & Bench Inspection) | Quantitative Evidence | Root Cause in Current CAD (`9e7075f`) / Material |
|---|---|---|
| **Plunger radial play & tilt** | Front press at `15 U` jumped `|B2|` by **`+39%`** (`270 → 375 G`, `spos -8.72 U`); reservoir load shifted `Bottom X` by **`+1050`** identically before & after gluing PCB. | `Body.PlungerHole` is `R = 5.40 mm` (`Ø10.80`) vs `Plunger.MainCylinder` `R = 5.00 mm` (`Ø10.00`) → **`0.40 mm` radial (`0.80 mm` diametral) gap**. Shifting `0.40 mm` closer at `r ≈ 4.0 mm` predicts `(4.0/3.6)³ = +37%` dipole rise. `Plunger.Guides` is only `4.0 mm` tall with `0.35–0.50 mm` clearances and no `+Y` guide. |
| **Motor indent across full `Ø15 mm` backplate + permanent axial shift** | Front press permanently shifted the `0 U` physical stop by **`~0.33 mm`** (`-3..4 U`); water bolus (`37 → 57 U`) lost **`-0.40 mm`** (`-3.63 U`) without step loss; full `Ø15 mm` indent visible on PLA `Bottom` after removal. | 1) **Axial stackup gap:** Nominal cavity `Z = 79.0..99.0` is **`20.0 mm`**, while measured `motor + gearbox` flat-to-flat is **`19.2 mm`** (`0.80 mm` nominal gap unless front gearbox screw heads stand proud).<br>2) **PLA thermal creep (`Tg ≈ 55–60 °C`):** Enclosed solid `MotorCup` traps stepper heat during 18 min calibration + 12 min bolus, letting the warm `Ø15 mm` steel face indent into PLA under thrust. |
| **Hard cover disassembly / tab snapping** | Removing `Bottom` without cracking tabs is difficult. | `NegXCatch` (`0.85 mm` 90° shelf, `Z = 90.5..92.5`) is enclosed inside `Body`'s rigid `-X` wall with no external tool access; `SideHooks` (`3.5 mm` wide × `0.90 mm` bite) are stiff to release simultaneously in brittle PLA. |
| **Stick-slip friction** | Fast-print PLA had **`46.9%`** p95 step jitter (up to `274%`) vs **`15.1%`** p95 on prior PETG print. | PLA surface friction / fast-print seam roughness + full-length cylinder rubbing when cocked sideways. |
| **Bottom button (`S1`, `Z = 84.8`) stiffer** *(deferred)* | Harder to actuate than prior PETG build. | PLA flexural modulus (~1.6× stiffer than PETG) + stiffer rear ring (`Bottom.OuterRidge` runs across `Z = 94..99` directly behind `S1` at `X = 6..16`). |

---

## 2. Pre-Implementation Bench Checks (Completed)

All pre-implementation bench checks were completed on the PLA test housing before editing `housing/Pump.FCStd`:

- [x] **`Ø2 × 6 mm` magnet stock:** Confirmed in stock → locked in `Params.MagnetLength = 6.30 mm` (`Params.MagnetStartZ = 5.00 mm`, bottom of magnet `5.0 mm` from rear of plunger).
- [x] **Installed motor recess inside printed `Body`:** Measured **`≤ 0.1 mm` max** (essentially flush with `Body`'s `Z = 99.0` rear rim — `19.2 mm` body + `~0.7 mm` front gearbox flange/screws inside `20.0 mm` cavity).
  - *Key takeaway:* The `Ø15 mm` PLA indent was caused by direct contact at `Z = 99.0` combined with PLA thermal softening (`Tg ≈ 55–60 °C`) inside the enclosed solid `MotorCup`, **not** a `0.8 mm` air gap. Therefore **`Params.MotorBackOffset` stays `0.0 mm`** (zero risk of preventing cover latch across motor tolerances), while `MotorSeatPad` + `MotorBossPocket` are now wired parametrically so any negative preload (`MotorBackOffset < 0`) activates automatically if ever needed.
- [x] **Gearbox shaft axial end-play:** Confirmed present and motor-dependent at **`≤ 0.05 mm` max** (to be compensated in firmware).
- [x] **Motor seat reinforcement:** Confirmed **Option A** (PETG + vented radial-rib `MotorCup` + solid `2.50 mm` backplate, zero extra BOM hardware).

---

## 3. Implemented CAD Changes (`housing/Pump.FCStd`)

All edits preserve the `9e7075f` TNP-safe architecture (origin planes only, `Params` VarSet driven — now 66 parameters, 100% `FullyConstrained` sketches, dress-ups at end of tree).

### 3.1 `Plunger` — 3-Land Revolved Profile, Tightened Guides & 6 mm Magnet (Priority 0)

`Body.PlungerHole` (`R = 5.40 mm`) and `Body.PlungerGuides` remain unchanged so `Plunger` fit variants reprint in ~15 minutes in PETG without reprinting `Body`.

1. **3-land revolved bearing profile (`PlungerProfile`, replacing `MainCylinder`):**
   - Single TNP-safe `PartDesign::Revolution` on `XZ_Plane002` with **`Params.PlungerBearingRadius = 5.20 mm`** (`0.20 mm` radial clearance, 2× tighter) and **`Params.PlungerWaistRadius = 5.05 mm`**, connected by gentle self-supporting `0.5 mm` (`16.7°`) lead-in ramps so retract re-entry through `Body Z = 45.0` can never catch:
     - **Rear land:** `Z_plunger = 0.0..4.3 mm` (blends seamlessly with `Guides` and stays engaged inside `Body.PlungerHole` even at `300 U`).
     - **Magnet waist:** `Z_plunger = 4.8..11.8 mm` (`R = 5.05 mm`, cleanly houses the `5.0..11.3 mm` magnet pocket with zero step).
     - **Mid land:** `Z_plunger = 12.3..18.3 mm` (keeps dual-land anti-tilt engaged through `~190 U`).
     - **Upper waist:** `Z_plunger = 18.8..26.8 mm` (`R = 5.05 mm`, cuts sliding contact area ~50%).
     - **Front land:** `Z_plunger = 27.3..33.5 mm` (engages `Body`'s `+Y` bore collar at `Body Z = 45..48 mm` across `0..60 U`, maximizing wheelbase to `~28 mm`).
2. **Tightened `Plunger.Guides` clearances:**
   - `±X` tabs: `1.90 mm` wide (`Params.PlungerGuideXHalfWidth = 0.95 mm`, `0.10 mm`/side in `2.10 mm` slot), radial reach `Params.PlungerGuideXReach = 7.15 mm` (`0.25 mm` in `7.40 mm` slot).
   - `-Y` tab: `2.90 mm` wide (`Params.PlungerGuideNegYHalfWidth = 1.45 mm`, `0.10 mm`/side in `3.10 mm` slot), radial reach `Params.PlungerGuideNegYReach = 7.15 mm` (`0.25 mm`, halved from `0.50 mm`).
3. **Locked-in `6 mm` single-magnet pocket:**
   - `Params.MagnetStartZ = 5.00 mm`, `Params.MagnetLength = 6.30 mm` (spans `Z_plunger = 5.00..11.30 mm`, bottom of magnet `5.0 mm` from rear face), with outer cut arc `Params.PlungerBearingRadius + 0.5 mm` so the `+Y` channel always clears cleanly.

### 3.2 `Bottom` — Vented 4-Rib `MotorCup` & Parametric Motor Seat (Priority 1)

1. **Vented radial-rib `MotorCup`:**
   - Replaced the solid `180°` C-wall with **4 symmetric full-height radial centering ribs** (`104.5°..115.5°`, `130.0°..141.0°`, `219.0°..230.0°`, `244.5°..255.5°`, driven by `Params.MotorCupRibHalfAngle = 5.5°`, `~1.5–1.8 mm` wide). All 4 ribs are 100% backed across their full `Z = 89..99 mm` height by `OuterRidge` (clear of `ButtonFlexRelief` at `X = -2.0 mm` and `NegXFlexGap`).
   - Cuts circumferential thermal contact by **75%** and opens two `14.5°` (`~2.0–2.4 mm`) ventilation channels at `122.5°` and `237.5°`, plus the wide `-X` flex-tab air gap and open `+X` wire side.
2. **Parametric motor axial seat (`MotorSeatPad` + `MotorBossPocket`):**
   - `Params.MotorBackOffset = 0.0 mm` (flush at `Z = 99.0` per the `≤ 0.1 mm` bench measurement; `MotorSeatPad` auto-suppresses when `>= 0` and activates automatically for any negative offset, shifting `MotorBossPocket` in lockstep).

### 3.3 `Body` — Dev-Only `-X` Release Slot (Priority 2)

1. **Dev release slot on `-X` nose (`DevReleaseHole`):**
   - Obround `2.60 × 1.60 mm` slot (`Params.DevReleaseHoleWidth`, `Params.DevReleaseHoleHeight`, `Params.DevReleaseHoleCenterZ = 89.50 mm` → `Z = 88.7..90.3 mm`), sitting `0.20 mm` cleanly below `NegXCatch` (`Z = 90.5..92.5 mm`) and aligned dead-center on `Bottom`'s `-X` flex-tab tip bar (`Z = 89.0..90.5 mm`).
   - Toggleable via **`Params.DevReleaseHole`** (`True` = open for dev builds; `False` = suppressed / sealed wall for production builds; verified error-free in both states).
2. **Side hooks unchanged at full bite:**
   - Kept **`Params.HookProtrusion = 0.90 mm`** (`SideHooksChamfer.Size = Params.HookProtrusion - 0.05 mm = 0.85 mm`), relying on `DevReleaseHole` + PETG ductility for clean disassembly without giving up side-hook retention.

### 3.4 Material & Print Guidelines (PETG)

- **Material:** Clean **PETG** (higher `Tg ≈ 80 °C` resists stepper heat creep; higher elongation prevents snap-tab cracking; 3× smoother plunger motion already confirmed in Run 10 vs Run 14).
- **Slicer settings:**
  - `Bottom`: `4+` perimeters / `100%` infill in the rear backplate (`Z = 98..101.5`) so the motor seat is solid PETG with no sparse infill voids underneath.
  - `Body` & `Plunger`: align Z-seam away from the `+Y` plunger bore / guide faces (e.g. rear `-Y` or outer corner) to minimize bore friction.

---

## 4. Verification & Test Plan

### 4.1 Automated CAD & STEP Verification (`scripts/verify_pump.py`) — **113/113 PASSED**
`python3 scripts/verify_pump.py --export-step` passes **113/113** checks:
- 100% FreeCAD hygiene (0 recompute errors, 66 `Params` properties, 100% `FullyConstrained` sketches on origin planes, dress-ups at end) and OCCT single-solid checks (`Body` `35016.16 mm³`, `Bottom` `3744.59 mm³`, `Plunger` `2635.17 mm³`, `PcbStandoff` `229.10 mm³`).
- Zero interference (`0.000000 mm³`) across `Body ∩ Bottom`, `Body ∩ PcbStandoff`, `Bottom ∩ PcbStandoff`, and `Body ∩ Plunger` (both `Retracted_Z79` and `Extended_Z50`).
- Verified probes for `Plunger` 3 bearing lands / 2 waists / `6 mm` magnet capture (`Z = 5.0..11.3 mm`) / tightened guides, `Bottom` 4 full-height `OuterRidge`-backed ribs / 2 open vent channels / parametric `MotorBackOffset`, `Body` `-X` `DevReleaseHole` opening & alignment onto `Bottom`'s flex-tab tip bar + full `0.90 mm` side hooks, plus exact FCStd-to-STEP round-trip parity across all 4 exported `.step` files.

### 4.2 Physical Verification Sequence (PETG Build)
1. **Bench fit & disassembly check (dry, before wiring):**
   - Verify `Plunger` slides smoothly through `Body` (`0 → 300 U`) with minimal radial rock and zero binding; if tight/loose, iterate `Plunger` only (`±0.05 mm` on `PlungerBearingRadius`).
   - Verify `Bottom` snaps firmly with zero axial rattle on the installed motor, and releases cleanly using the `-X` dev release hole without whitening or cracking tabs.
   - Re-check bottom button `S1` press feel in PETG.
2. **Sensor & hydraulic verification (matching Dec 8 test protocol):**
   - Full `0 → 300 U` dry calibration + consistency sweep → target `p95` step jitter `≤ 20%` and dry `max |err| ≤ 0.30 U`.
   - Static press test at `15 U` (rear press, front plunger press, squeeze) → target front-press `|B2|` jump drastically reduced from `+39%` and post-homing `0 U` permanent shift `< 0.5 U` (`< 0.05 mm`).
   - Full hands-off water-filled delivery test (`0 → 300 U`) → confirm no `-0.40 mm` mid-run axial lag, then open `Bottom` and inspect motor seat for zero indent.

---

## 5. Deferred Items (Flagged for Later Iteration)

- **Bottom button (`S1`) extra relief:** Only if `S1` still feels too firm in PETG — extend `Bottom.ButtonFlexRelief` deeper in Z (`Z = 89..97`) across the center span `X = 6.5..15.5` only (between the two `+Y` hooks), preserving the full `1.5 mm` hook ligaments at `X = 1.5..5.0` and `17.5..21.0`.
- **Positive PCB retention (screenless builds):** Dedicated retaining clip/bosses or dummy screen spacer once core mechanics pass.
- **Firmware follow-ups (separate repo):** Scale-invariant angle-weighted LUT matching (`PosSensorMath`), mid-retract ESP32-S3 freeze root cause, and `jbr7rr/insuBox` issues `#9–#11`.
