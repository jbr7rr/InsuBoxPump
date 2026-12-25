# Motor Measurements and v0.3 PCB Fit Check (2026-12-25)

**Result:** Both v0.3 PCBs fit the housing with no overlaps. No housing or PCB fit issue is open.

- Housing: `bbfb99e` plus the two reliefs in section 3
- PCBs: `insubox-pcb` `bb9d3e0` (Main PCB edge step)
- Coordinates: `Pump.FCStd` axes, all values in mm

## 1. Motor measurements (`GM12-15BY`, `1:50`)

![Motor measurements](motor-gm12-15by-measurements.svg)

| Name | Dimension | Measured | CAD placeholder | Housing limit |
|---|---|---:|---:|---|
| A | Gearbox length | 8.6 | 8.4 | - |
| B | Motor body length, without rear bump | 10.3 to 10.4 | 10.8 | - |
| A+B | Gearbox and motor body together | **19.2** | 19.2 | See section 2 |
| C | Motor body diameter | 14.8 | 15.0 | < 15.4 |
| D | Rear bump length | 0.6 | 1.4 | < 1.5 |
| E | Rear bump diameter | 4.8 | 5.0 | < 6.0 |
| F | Screw length, gearbox face to tip | 33 | 33.6 | - |
| G | Gearbox long side | 11.8 | 11.8 | < 12.0 |
| H | Gearbox short side | 9.8 | 9.8 | < 10.0 |
| J | Terminals beyond the round body | about 3 (C+J = 18) | Not modelled | Not checked in CAD |

- Use A+B, not B. The gearbox makes B hard to measure. A and B separately add up to 18.9 to 19.0, so B can be up to 10.6.
- J is below 2.5 when measured against the round body only. The furthest point is towards the bottom of the housing. It was not a problem in earlier prints.

## 2. How the motor is held

The motor is held at its two ends, not on the `Z = 88.0` shoulder in `Body`:

| Item | Length |
|---|---:|
| A+B | 19.2 |
| Front gearbox flange and screws (earlier bench check) | about 0.7 |
| **Motor total** | **about 19.9** |
| Space, `Z = 79.0` to the motor seat at `Z = 98.8` (`MotorBackOffset = -0.2`) | 19.8 |
| **Press fit** | **about 0.1** |

- Keep `MotorBackOffset = -0.2`. The bench log (section 7) says that this preload worked as intended, and the `1:50` motor completed a full filled drain with no skipped steps.
- The motor body starts at about `Z = 88.2..88.5`. The Main PCB edge beside it is at `Z = 87.7`, so the real gap is **about 0.5 to 0.8**. This is calculated, not measured on hardware.

Sources: [retention plan](../plans/petg-reprint-plunger-motor-retention.md) section 2, and `insubox-dhf/06_verification_and_validation/engineering_bench_logs/housing_and_sensor_verification.md`.

## 3. Changes from this check

| Where | Problem | Change | Gap after |
|---|---|---|---:|
| `Bottom` | Rim touched the `U2` (`BM20C`) corner | `BleRelief`, `Params.BleReliefDepth = 0.5` | 0.42 |
| `PcbStandoff` | 0.075 to USB-C `J1` in front | Ledge 0.9 -> 0.7, `Params.StandoffUsbLedgeThickness` | 0.09 (sideways) |
| Main PCB | Edge touched the placeholder motor | Edge step, `Z = 88.0` -> `87.7` beside the motor | 0.30 to placeholder |
| Main PCB | `R6` was 0.07 from the `Body` slot | `R6` moved 0.2 | 0.27 |

## 4. Fit check results

| Check | Smallest gap |
|---|---:|
| USB-C `J1` to `Bottom` | 0.125 |
| Display connector `J3` to `Body` | 0.13 |
| `U6` to `PcbStandoff` | 0.19 |
| Hall sensors `U3`-`U5` to plunger, 30 mm stroke | 0.21 |
| Buttons `S1`-`S3` to `Body` | 0.21 |
| Motor connector `J1` (Main PCB) to `Bottom` | 0.30 |
| 18.6 x 67.3 battery to both PCBs | 0.9 |

- Both boards stay clear when they slide 0.2 forward or rearward.
- `scripts/verify_pump.py`: 123 passed, 0 failed.
- KiCad DRC: no errors on either board.
- Not checked: wires, mated plugs, motor terminals and the slide-in path.

## 5. PCB STEP placement in FreeCAD

KiCad exports only the 0.91 board core. The outer copper and solder mask (0.045 on each side) are not in the STEP body. Add 0.045 to `Py`, or the boards sit too low.

| Board | Px | Py | Pz | Rotation |
|---|---:|---:|---:|---|
| Main | 120.3006 | **6.795** | 157.700 | 180 deg about (0, 1, 1) |
| Power | 101.5902 | **-0.405** | 157.600 | 180 deg about (0, 1, 1) |

## 6. Still to do

1. Update `housing/Pump-Assembly.FCStd`. It has the old boards, the old `Py` values and the placeholder motor.
2. Export new `Bottom` and `PcbStandoff` 3MF files before printing.
3. Check the motor terminals in the next `Bottom` print.
