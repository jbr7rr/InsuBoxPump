# Model Refactor & Issue #2 (Rear Housing / Motor Mount Flex) Plan

**Branch:** `update-models`  
**Related Issue:** [jbr7rr/InsuBoxPump#2](https://github.com/jbr7rr/InsuBoxPump/issues/2) — *Rear housing / motor mount flexes under hydraulic load (~0.07–0.11 mm axial deflection)*  
**Target Model:** `housing/Pump.FCStd` (FreeCAD 1.1+)

---

## 1. Goals & Scope

1. **Resolve Issue #2 (tool-less first, no length growth initially):**
   - Eliminate the `~0.07–0.11 mm` axial deflection under hydraulic load without adding fasteners or increasing the `101.5 mm` overall length in the first iteration.
   - Redesign **`Body`** first with a solid, TNP-safe rear retention interface so multiple **`Bottom`** variants can be printed and tested quickly without reprinting `Body`.
2. **Fold in requested functional model changes:**
   - **`Body`:** Remove the unused shield cavity (`Sketch056` / `Pocket034`).
   - **`Bottom`:** Remove the `Pad012` (`pcb base`) protrusion (`Z = 68.9–89.0`) so `Face33` sits flat with `Face10` at `Z = 89.0` (also fixing `4.96 mm³` of `Body ∩ Bottom` interference and clearing cabling space), and make `Pad025` (`Outer pcb rail bottom`) flush at `Z = 89.0`.
3. **Full FreeCAD model refactor:**
   - Eliminate Topological Naming Problem (TNP) fragility across all four bodies (`Body`, `Plunger`, `Bottom`, `PcbStandoff`): zero face-attached sketches, zero `UpToFace` on generated faces, zero mid-tree dress-up chamfers, zero cross-body datum dependencies, zero broken references or dead features.
   - Drive shared interfaces from a single `App::VarSet` (`Params`).
4. **Automated geometry & STEP verification:**
   - Add a headless `freecadcmd` verification & STEP export script (`scripts/verify_pump.py`) that enforces model hygiene, dimensional/clearance invariants, interference-free assembly, and FCStd-to-STEP geometry parity.

---

## 2. Coordinate Reference & Baseline Summary

*(Baseline commit: `4d60338` on `update-models`)*

| Axis | Meaning | Key Coordinates (mm) |
|---|---|---|
| **X** | Width (motor → battery) | Pill centers at `0.0` (motor/reservoir) and `22.0` (battery); outer `[-11.5, 33.5]` (`45.0 mm` nominal) |
| **Y** | Thickness (back → front/screen) | Outer `[-11.5, 11.5]` (`23.0 mm`); Bottom PCB plane `Y = -0.45`; Top PCB plane `Y = +6.75` |
| **Z** | Stroke / axial load axis | `0.0` = reservoir top; `45.0` = reservoir bottom; `79.0` = plunger bore / gearbox front; `88.0` = assembly pocket floor; `89.0` = `Bottom` inner rim; `99.0` = `Body` rear rim; `101.5` = `Bottom` rear outer face |

### Root Causes of Issue #2 (Measured)
1. **1.00 mm rear diaphragm behind motor:** `Bottom.Pad010` (`2.50 mm` thick, `Z = 99.0–101.5`) has `Pocket024` (`Motor mount003`, `R = 4.25–8.0 mm`, `1.50 mm` deep) carved around the `R = 3.0–4.25 mm` motor stop ring. This suspends the motor stop on an unsupported Ø16 mm × `1.00 mm` plastic membrane (`Z = 100.5–101.5`).
2. **Cantilevered retention (zero hooks on `-X`):** All 4 snap hooks sit at `X = 2.0–3.5` and `X = 18.5–20.0` (`Y = ±10.5`). The motor thrust at `X = 0.0` lies *outside* the `[2.0, 20.0]` hook span, creating a lever moment that rocks the `-X` motor end rearward (`+Z`).
3. **Thin hook walls & low engagement:** `Body` outer wall at `Z = 88–99` is `1.00 mm` thick; hooks are `1.50 mm` wide × `0.75 mm` radial bite; `Bottom.Pocket033` leaves only a `1.00 mm` tall ligament (`Z = 94–95`) beneath the `+Y` clip holes (`Z = 95–97`).
4. **Unbacked radial gap around motor:** Between the Ø15 mm stepper (`R = 7.5 mm`) and `Bottom`'s `Rigde` (`R = 9.0 mm`), `Z = 88–99` is empty air.

---

## 3. Execution Phases

### Phase 0 — Baseline Capture & Verification Harness
Create `scripts/verify_pump.py` (runnable via `freecadcmd`) **before** modifying `Pump.FCStd` so every refactor step is verified against known-good geometry.

- **Baseline snapshot (`scripts/baseline_metrics.json`):**
  - Record exact bounding boxes, volumes, and geometric probes from `4d60338` for all unchanged functional interfaces:
    - Reservoir bore (`R = 7.5`, `Z = 0–45`), cannula sink (`R = 8.1`, `Z = 0–3.75`), click slot, twin cannula threads (`Thread1`/`Thread2`).
    - Plunger bore (`R = 5.4`, `Z = 45–79`), plunger guide slots (`2.10 × 3.10 mm`), and full `Plunger` body (`vol = 2481.78 mm³`, `1.75/2.75 mm` guides, `1.15 mm` magnet slot).
    - Gearbox cavity (`12 × 10 mm`, `Z = 79–88`), display/front-panel/button/logo/text cutouts, battery cavity, USB cutout, and `PcbStandoff` (`13.20 × 6.15 × 5.30 mm`).
- **Automated checks enforced by `scripts/verify_pump.py`:**
  1. **FreeCAD Hygiene:**
     - Zero recompute errors/warnings (including zero missing `ExternalGeometry` references).
     - 100% of sketches `FullyConstrained == True`.
     - Zero unused sketches and zero no-op (`0 mm³`) features.
     - Zero sketches attached to generated `FaceN`s; zero `UpToFace` referencing generated faces; zero sketches/pads/pockets built after dress-up chamfers.
     - Zero raw cross-body `DatumPlane` attachments.
  2. **Solid & Assembly Integrity:**
     - Every body is a valid single solid (`isValid()`, `len(Solids) == 1`, OCCT `check(True)`).
     - Zero unintended solid overlap (`< 0.001 mm³`) for `Body ∩ Bottom`, `Body ∩ PcbStandoff`, `Bottom ∩ PcbStandoff`, and `Body ∩ Plunger` (at assembled Z).
  3. **Functional & Issue #2 Probes:**
     - Shield cavity absent in `Body` (solid wall restored at `X = -8..-2, Y = 4..9, Z = 48..75`).
     - `Bottom` inner face flush at `Z = 89.0` (no material below `Z = 89.0`, including `Outer pcb rail bottom`).
     - Motor rear backing plate thickness `≥ 2.50 mm` across `R = 3.0–8.0 mm` (only `R = 3.0 mm` center boss pocket recessed to `1.00 mm`).
     - Retention hooks present on both `-X` (motor side) and `+X` sides, with verified nominal engagement and axial alignment.
  4. **STEP Export & Parity:**
     - Export `Pump-Body.step`, `Pump-Bottom.step`, `Pump-Plunger.step`, `Pump-PcbStandoff.step` into `housing/export/`.
     - Re-read each `.step` via `Part.read()` and verify valid single solid, volume delta `< 0.01 mm³`, bounding box delta `< 0.001 mm`, and matching face count.

---

### Phase 1 — Shared Parameters (`Params`) & Full `Body` Refactor

1. **Create `App::VarSet` (`Params`)** at document root for shared dimensions (`BodyLength = 99.0`, `PillRadius = 11.5`, `PillSpacing = 22.0`, `OuterWall = 1.0`, Z stations, motor dimensions, hook coordinates, clearances).
2. **Refactor `Body` cleanly onto origin planes (`XY_Plane`, `XZ_Plane`, `YZ_Plane` + `AttachmentOffset`):**
   - Preserve exact geometry of: outer pill pad, reservoir bore, cannula sink/click/threads, plunger bore & guides, gearbox cavity (`12×10 mm`), battery cavity + additional battery hole, display/front-panel/buttons/logo/text pockets, PCB pocket, and `Bottom pcb rail` (`Pad028`).
   - **Remove:** `Sketch056` + `Pocket034` (`Shield`), `Sketch039` (`Test cutaway`, folding needed dimensions into `FrontPanel`), and `Body.DatumPlane`.
   - **Move all chamfers** (reservoir rim, front outer rim, internal PCB pocket chamfers, hook lead-in chamfers) to the **end** of the `Body` tree.
   - **Rename features/sketches** consistently (fix `Plunger gudie`, `Canule`, generic `Sketch0xx` names).
3. **Rear Retention Redesign on `Body` (Issue #2 — Tool-less, Variant-Friendly):**
   - **Add `-X` motor-end retention catch:** Add a solid inward ramp catch on the `-X` semicircular nose (`X = -10.5..-9.65`, centered on `Y = 0`, `4.0 mm` wide, `Z = 90.5–92.5`, `0.85 mm` radial bite with a full-depth lead-in ramp and crisp flat `Z = 90.5` locking shelf). Placing it at `Z = 90.5–92.5` captures the motor (`X = 0`) inside the retention polygon (`[-10.5, +21.0]`) while giving `Bottom`'s `-X` flex-tab an `8.5 mm` cantilever length (`~2.1%` elastic snap-in strain) and natural tool-less tilt-to-release once the side hooks are unclipped.
   - **Widen & shift the 4 side hooks (`Y = ±10.5`):**
     - Widen from `1.5 mm` → `3.5 mm` (`X = 1.5–5.0` and `X = 17.5–21.0`, verified clear of Top PCB `J1`/`S1` and Bottom PCB/wiring) with `0.90 mm` radial bite and a crisp flat `Z = 95.5` locking shelf.
     - Shift hook band `+0.5 mm` rearward (`Z = 95.0–97.0` → **`Z = 95.5–97.5`**) so `Bottom`'s `+Y` wall gets a **50% thicker lower ligament (`1.5 mm` vs `1.0 mm`)** above the `Pocket033` button-flex relief (`Z = 89–94`) while keeping `1.5 mm` above the slot into the backplate.
   - **Keep `AssemblyPocket1` (`Z = 88–99`) open at `R = 10.5`** so `Bottom` variants can iterate motor-cup thickness, venting, or axial preload without reprinting `Body`.

---

### Phase 2 — Full `Bottom` Refactor & Issue #2 Stiffening

1. **Refactor `Bottom` (`Body006`) cleanly onto `XY_Plane006` / `XZ_Plane006` / `YZ_Plane006` + `Params` offsets:**
   - Remove cross-body dependency on `Body.DatumPlane` and `Binder001` face attachments.
   - Keep `TopPcbOutline` (`30.28 × 50.80 × 1.0 mm` at `Y = 6.75`, matching `pump_pcb_main.kicad_pcb`) and `BottomPcbOutline` (`23.04 × 29.60 × 1.0 mm` at `Y = -0.45`, matching `pump_pcb_power.kicad_pcb`) as clean parametric reference sketches for PCB rail alignment.
   - **Remove:**
     - `Pad012` / `Sketch038` (`pcb base` — `Z = 68.9–89.0` protrusion) → inner face sits flat at **`Z = 89.0`**, eliminating the `4.96 mm³` `Body ∩ Bottom` interferences and freeing the `-Y` cable-routing channel seen in assembly.
     - `Pocket024` (`Motor mount003` — `R = 4.25–8.0 mm` moat) → rear motor backing plate becomes **solid `2.50 mm` thick** (`15.6×` stiffer in bending, `0 mm` length growth). Keep only `MotorBossPocket` (`R = 3.0 mm`, depth `1.50 mm`) for the center brass bearing boss on the `15BY` stepper.
     - Dead/unused items: `Pocket031` (`Post hole` / `Sketch047`), `Sketch045`, `Sketch046`.
   - **Fix:**
     - `Pad025` (`Outer pcb rail bottom`): terminate **flush at `Z = 89.0`** (matching `Pad024`).
     - `Pad027` / `Sketch054`: rebuild cleanly without the 5 broken external-geometry refs.
   - **Preserve `Pocket033` (`X = -2..24, Z = 89–94` on `+Y`):** Required so `Body`'s `+Y` front wall can flex to actuate Top PCB tactile switch `S1` (`Z ≈ 84.7 mm`).
   - **Move chamfers** (`OutsideChamfer`, `UsbChamfer`) to the end of `Bottom`.
2. **Issue #2 Stiffening in `Bottom` (Baseline Variant A):**
   - **Solid `2.50 mm` motor backplate** (`Z = 99.0–101.5`, flat steel rear face of `15BY` motor supported across the full `R = 3.0–7.5 mm` face).
   - **C-shaped filled motor cup (`R ≈ 7.7–10.45 mm`, `Z = 89.0–99.0`):** Fill the empty radial crescent around the `-X`, `-Y`, and `+Y` sides of the Ø15 mm stepper (`Ø15.4 mm` bore = `0.2 mm` radial clearance), **open toward `+X` (PCB side)** so motor leads exit unobstructed directly to `Top PCB J1` (`Z ≈ 95 mm`) and the `-Y` wire channel.
   - **Slotted `-X` flex-tab catch on `Bottom`:** Flanking `0.8 mm` axial relief slots (`Z = 89–98.5`) around a `7.6 mm` wide × `1.20 mm` thick curved tab (`R = 9.25..10.45`) with a `4.4 × 2.0 mm` catch window at `Z = 90.5–92.5` and a `1.55 mm` radial flex gap behind the tab (`R = 7.70..9.25`). This bends elastically (`~2.1%` strain) during straight axial snap-in without stressing `Body`'s rigid curved `-X` arch, while carrying `+Z` hydraulic thrust in pure axial tension once locked.
   - **Matching widened side clip holes (`Y = ±10.45`):** `Z = 95.5–97.5` (`1.5 mm` ligament above `Pocket033` on `+Y`, `1.5 mm` into backplate), with axial play exposed via `Params.HookZPlay` for rapid `Bottom`-only variant tuning.

---

### Phase 3 — `Plunger` & `PcbStandoff` Refactor

1. **`Plunger` (`Body003`):**
   - Detach `Sketch022`, `Sketch023`, `Sketch024`, `Sketch063` and `Pocket014` (`UpToFace`) onto `XY_Plane003` with explicit `Z` offsets.
   - Verify **zero geometry change** (`vol = 2481.78 mm³`, `1.75 / 2.75 mm` guide tabs, `1.15 mm` magnet slot from commit `4d60338`).
2. **`PcbStandoff` (`Body007`):**
   - Detach from `Bottom` `Binder` face/edge indices and rebuild cleanly on `Body007` origin planes driven by `Params`.
   - Verify **zero geometry change** against baseline `Pump-PcbStandoff.step` (`13.20 × 6.15 × 5.30 mm`, volume delta `< 0.01 mm³`).

---

### Phase 4 — Verification, Export & Physical Print-Test Loop

1. Run `scripts/verify_pump.py` — require 100% pass across hygiene, assembly interference, dimensional probes, and STEP parity.
2. Add `./doc/plans` to `EXCLUDE` in `doc/Doxyfile` so internal plans stay out of published Doxygen HTML.
3. **Physical validation sequence (Issue #2):**
   - **Step 1:** Print refactored **`Body`** once + **`Bottom` Variant A** (solid `2.5 mm` backplate + solid motor sleeve + `-X` catch).
   - **Step 2:** Run the Issue #2 water-filled delivery test (`0 → 292 U`, `BOLUS_SPEED = 5`, 1 m primed tubing) and check both axial tracking error and motor temperature.
   - **Step 3 (if needed — `Bottom`-only reprints):**
     - **Variant B (thermal):** Add radial stiffening ribs + air vents in the `R = 7.7–9.0 mm` motor sleeve if full plastic contact traps too much motor heat.
     - **Variant C (axial preload):** Tune `Params.MotorBackOffset` or `Params.HookZPlay` by `±0.05–0.15 mm` to remove any remaining snap-fit seating slack.
     - **Variant D (fallback):** Increase `Params.BottomPlateThickness` by `+1.0–1.5 mm` (growing pump length slightly) or add rear fasteners if tool-less retention still exceeds target tracking margin.

---

## 4. Confirmed Design Decisions & References

- **PCB references verified:**
  - Top/Main PCB (`pcb/pump_pcb_main/pump_pcb_main.kicad_pcb`): `30.28 × 50.80 × 1.0 mm` at `Y = 6.75`, tactile switches `S1–S3` on `F.Cu` (`+Y`, with `S1` at `Z ≈ 84.7 mm`), 4-pin motor connector `J1` on `B.Cu` at `Z ≈ 95 mm`, 12-pin board-to-board `J2` on `B.Cu`.
  - Bottom/Power PCB (`pcb/pump_pcb_power/pump_pcb_power.kicad_pcb`): `23.04 × 29.60 × 1.0 mm` at `Y = -0.45`, USB-C `J1` on `F.Cu` (`Y = 0.75–4.15`), battery `J2` on `F.Cu`.
- **Motor & cabling layout (verified from assembly photo):**
  - `CHS-GM12-15BY` rear steel can (`Ø15 mm`) is completely flat outside the center brass bearing boss (`~Ø5 mm`, fits in `R = 3.0 mm` `MotorBossPocket`).
  - Motor leads exit toward `+X` (PCB side) and bundle along the `-Y` wall — leaving the entire `-X` semicircle around the motor clear for the C-shaped motor cup and `-X` retention catch, and confirming `Pad012`'s removal frees the `-Y` wire channel.
- **`-X` motor-end catch:** Solid inward ramp catch on `Body` (`X = -10.5..-9.65, Z = 90.5–92.5`) paired with a **slotted flex-tab** on `Bottom` (flexes elastically at `~2.1%` strain during axial push-in without stressing `Body`'s rigid semicircular nose, carries `+Z` motor thrust in pure axial tension once locked, and unlatches naturally when the `+X` end is tilted outward after unclipping the side hooks).
- **Button flex preserved:** Keep `Pocket033` (`Z = 89–94` on `+Y`) intact for `S1` actuation; shifting hooks `+0.5 mm` rearward (`Z = 95.5–97.5`) thickens the `+Y` hook ligament from `1.0 mm` → `1.5 mm` without reducing button flex.
- **Documentation:** Keep `doc/plans/` as plain Markdown and exclude `./doc/plans` in `doc/Doxyfile`.
