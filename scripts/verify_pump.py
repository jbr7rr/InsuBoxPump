#!/usr/bin/env python3
"""Automated verification and STEP export harness for housing/Pump.FCStd.

Usage:
  python3 scripts/verify_pump.py [options]
  freecadcmd scripts/verify_pump.py

Options (when invoked via python3):
  --fcstd PATH            Path to Pump.FCStd (default: housing/Pump.FCStd)
  --export-dir PATH       Directory for STEP exports (default: housing/export)
  --baseline PATH         Baseline metrics JSON (default: scripts/baseline_metrics.json)
  --capture-baseline      Capture baseline metrics from current FCStd + STEPs and exit
  --export-step           Export STEP files before running STEP parity checks
  --bodies LIST           Comma-separated bodies to check (default: Body,Bottom,Plunger,PcbStandoff)
  --skip-hygiene          Skip FreeCAD hygiene checks
  --skip-probes           Skip Issue #2 / functional probes
  --skip-step             Skip STEP parity checks
  --report-only           Print all check results without failing exit code
"""

import argparse
import json
import math
import os
import sys
import tempfile

# Ensure FreeCAD libraries are importable when invoked via system python3.
for _fc_lib in ("/usr/lib/freecad/lib", "/usr/lib/freecad-python3/lib", "/usr/local/lib"):
    if os.path.isdir(_fc_lib) and _fc_lib not in sys.path:
        sys.path.append(_fc_lib)

# Ensure headless FreeCAD has a writable user home (e.g. in sandboxes/CI).
if not os.environ.get("FREECAD_USER_HOME"):
    _fc_tmp = os.path.join(tempfile.gettempdir(), "freecad_verify_home")
    os.makedirs(_fc_tmp, exist_ok=True)
    os.environ["FREECAD_USER_HOME"] = _fc_tmp
    os.environ.setdefault("XDG_CONFIG_HOME", _fc_tmp)
    os.environ.setdefault("XDG_DATA_HOME", _fc_tmp)
    os.environ.setdefault("XDG_CACHE_HOME", _fc_tmp)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FCSTD = os.path.join(REPO_ROOT, "housing", "Pump.FCStd")
DEFAULT_EXPORT_DIR = os.path.join(REPO_ROOT, "housing", "export")
DEFAULT_BASELINE = os.path.join(REPO_ROOT, "scripts", "baseline_metrics.json")

BODY_SPEC = {
    "Body": {"step": "Pump-Body.step", "legacy_name": "Body"},
    "Bottom": {"step": "Pump-Bottom.step", "legacy_name": "Body006"},
    "Plunger": {"step": "Pump-Plunger.step", "legacy_name": "Body003"},
    "PcbStandoff": {"step": "Pump-PcbStandoff.step", "legacy_name": "Body007"},
}

ALLOWED_REFERENCE_SKETCH_LABELS = {
    "TopPcbOutline",
    "BottomPcbOutline",
}

ALLOWED_ORIGIN_PLANE_PREFIXES = ("XY_Plane", "XZ_Plane", "YZ_Plane")


class CheckResult:
    def __init__(self):
        self.passes = []
        self.failures = []

    def check(self, name, cond, detail=""):
        msg = f"{name}: {detail}" if detail else name
        if cond:
            self.passes.append(msg)
        else:
            self.failures.append(msg)

    def ok(self):
        return len(self.failures) == 0


def optimal_bb_list(shape):
    bb = shape.optimalBoundingBox()
    return [
        round(float(bb.XMin), 6),
        round(float(bb.XMax), 6),
        round(float(bb.YMin), 6),
        round(float(bb.YMax), 6),
        round(float(bb.ZMin), 6),
        round(float(bb.ZMax), 6),
    ]


def find_body(doc, logical_name):
    """Find a PartDesign::Body by Label first, then Name / legacy name."""
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body" and obj.Label == logical_name:
            return obj
    legacy = BODY_SPEC[logical_name]["legacy_name"]
    for obj in doc.Objects:
        if obj.TypeId == "PartDesign::Body" and obj.Name == legacy:
            return obj
    return None


def probe_box_vol(shape, x0, x1, y0, y1, z0, z1):
    box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))
    return float(shape.common(box).Volume)


def probe_cyl_vol(shape, cx, cy, z0, z1, r):
    cyl = Part.makeCylinder(r, z1 - z0, App.Vector(cx, cy, z0))
    return float(shape.common(cyl).Volume)


def probe_ring_vol(shape, cx, cy, z0, z1, r_in, r_out):
    outer = Part.makeCylinder(r_out, z1 - z0, App.Vector(cx, cy, z0))
    inner = Part.makeCylinder(r_in, z1 - z0, App.Vector(cx, cy, z0))
    ring = outer.cut(inner)
    return float(shape.common(ring).Volume)


def collect_body_metrics(doc, export_dir):
    metrics = {"bodies": {}, "probes": {}, "steps": {}}

    for logical, spec in BODY_SPEC.items():
        body = find_body(doc, logical)
        if body is None:
            continue
        sh = body.Shape
        metrics["bodies"][logical] = {
            "name": body.Name,
            "label": body.Label,
            "volume": round(float(sh.Volume), 6),
            "faces": len(sh.Faces),
            "solids": len(sh.Solids),
            "valid": bool(sh.isValid()),
            "optimal_bb": optimal_bb_list(sh),
        }
        step_path = os.path.join(export_dir, spec["step"])
        if os.path.exists(step_path):
            ssh = Part.read(step_path)
            metrics["steps"][logical] = {
                "file": spec["step"],
                "volume": round(float(ssh.Volume), 6),
                "faces": len(ssh.Faces),
                "solids": len(ssh.Solids),
                "valid": bool(ssh.isValid()),
                "optimal_bb": optimal_bb_list(ssh),
            }

    body_obj = find_body(doc, "Body")
    if body_obj is not None:
        bsh = body_obj.Shape
        metrics["probes"]["body_front_z0_37"] = round(
            probe_box_vol(bsh, -12.0, 34.0, -12.0, 12.0, -0.5, 37.0), 4
        )
        metrics["probes"]["body_cannula_zone_z0_12"] = round(
            probe_box_vol(bsh, -12.0, 12.0, -12.0, 12.0, -0.5, 12.0), 4
        )
        metrics["probes"]["body_reservoir_bore_clear"] = round(
            probe_cyl_vol(bsh, 0.0, 0.0, 0.5, 44.5, 7.45), 4
        )
        metrics["probes"]["body_plunger_zone_x_m7p5_7p5_y_m8_2p5_z45_79"] = round(
            probe_box_vol(bsh, -7.5, 7.5, -8.0, 2.5, 45.0, 79.0), 4
        )
        metrics["probes"]["body_gearbox_cavity_clear"] = round(
            probe_box_vol(bsh, -5.95, 5.95, -4.95, 4.95, 79.1, 87.9), 4
        )
        metrics["probes"]["body_display_front_z4_78"] = round(
            probe_box_vol(bsh, 2.5, 33.5, 9.5, 12.0, 4.0, 78.0), 4
        )
        metrics["probes"]["body_back_logo_text_z4_78"] = round(
            probe_box_vol(bsh, -11.5, 33.5, -12.0, -10.0, 4.0, 78.0), 4
        )
        metrics["probes"]["body_battery_zone_z2_87"] = round(
            probe_box_vol(bsh, 11.0, 33.5, -11.5, 11.5, 2.0, 87.0), 4
        )
        metrics["probes"]["body_shield_arc_z50_75"] = round(
            probe_box_vol(bsh, -9.0, -3.0, 5.0, 10.5, 50.0, 75.0), 4
        )

    return metrics


def check_hygiene(doc, target_bodies, res):
    # 1. Full recompute check
    try:
        doc.recompute()
    except Exception as ex:
        res.check("Hygiene/Recompute", False, f"exception: {ex}")
        return

    body_objs = [find_body(doc, b) for b in target_bodies]
    body_objs = [b for b in body_objs if b is not None]
    target_set = set(body_objs)
    member_to_body = {}
    for b in body_objs:
        for child in b.Group:
            member_to_body[child] = b

    # Check document-level errors on target bodies & their children + Params
    bad_states = []
    for obj in doc.Objects:
        in_scope = (
            obj in target_set
            or obj in member_to_body
            or obj.TypeId == "App::VarSet"
        )
        if not in_scope:
            continue
        states = list(getattr(obj, "State", []))
        if "Invalid" in states or "Error" in states:
            bad_states.append(f"{obj.Name}({states})")
        status = obj.getStatusString() if hasattr(obj, "getStatusString") else ""
        if status and status.lower() not in ("valid", "touched", ""):
            if "error" in status.lower() or "invalid" in status.lower():
                bad_states.append(f"{obj.Name}({status})")
    res.check("Hygiene/NoRecomputeErrors", len(bad_states) == 0, ", ".join(bad_states) or "0 errors")

    # Check Params VarSet exists and has properties
    varsets = [o for o in doc.Objects if o.TypeId == "App::VarSet"]
    param_props = []
    for vs in varsets:
        for p in vs.PropertiesList:
            if vs.getGroupOfProperty(p) not in ("Base", ""):
                param_props.append(p)
    res.check(
        "Hygiene/ParamsVarSetPopulated",
        len(varsets) >= 1 and len(param_props) >= 10,
        f"{len(varsets)} VarSet(s), {len(param_props)} user properties",
    )

    for b in body_objs:
        bname = b.Label
        sketches = [o for o in b.Group if o.TypeId == "Sketcher::SketchObject"]
        unconstrained = [s.Label for s in sketches if not s.FullyConstrained]
        res.check(
            f"Hygiene/{bname}/AllSketchesFullyConstrained",
            len(unconstrained) == 0,
            f"unconstrained={unconstrained}" if unconstrained else f"{len(sketches)} sketches 100% constrained",
        )

        # Broken / missing ExternalGeometry
        bad_ext = []
        for s in sketches:
            for ref_obj, subs in getattr(s, "ExternalGeometry", []):
                if ref_obj is None:
                    bad_ext.append(f"{s.Label}:None")
                    continue
                for sub in subs:
                    if not sub or "?" in sub:
                        bad_ext.append(f"{s.Label}:{ref_obj.Name}.{sub}")
                        continue
                    try:
                        ref_obj.Shape.getElement(sub)
                    except Exception:
                        bad_ext.append(f"{s.Label}:{ref_obj.Name}.{sub}")
        res.check(
            f"Hygiene/{bname}/NoBrokenExternalGeo",
            len(bad_ext) == 0,
            ", ".join(bad_ext) or "0 broken refs",
        )

        # Face-attached sketches or non-origin plane attachments
        bad_attach = []
        for s in sketches:
            sup = getattr(s, "AttachmentSupport", [])
            if not sup:
                bad_attach.append(f"{s.Label}:unattached")
                continue
            for ref_obj, subs in sup:
                if ref_obj is None:
                    bad_attach.append(f"{s.Label}:None")
                    continue
                is_origin_plane = (
                    ref_obj.TypeId == "App::Plane"
                    and ref_obj.Name.startswith(ALLOWED_ORIGIN_PLANE_PREFIXES)
                )
                # Ensure origin plane belongs to this body's own Origin
                if is_origin_plane and b.Origin and ref_obj not in b.Origin.OriginFeatures:
                    bad_attach.append(f"{s.Label}:cross-body-plane({ref_obj.Name})")
                elif not is_origin_plane:
                    bad_attach.append(f"{s.Label}:{ref_obj.Name}{list(subs)}")
        res.check(
            f"Hygiene/{bname}/OriginPlaneAttachmentsOnly",
            len(bad_attach) == 0,
            ", ".join(bad_attach) or f"all {len(sketches)} on own origin planes",
        )

        # No cross-body DatumPlane or SubShapeBinder
        cross_refs = [
            o.Label
            for o in b.Group
            if o.TypeId in ("PartDesign::Plane", "PartDesign::SubShapeBinder")
        ]
        res.check(
            f"Hygiene/{bname}/NoCrossBodyBindersOrDatums",
            len(cross_refs) == 0,
            ", ".join(cross_refs) or "0 binders/datums",
        )

        # No UpToFace on generated faces
        up_to_face = []
        for o in b.Group:
            if o.TypeId in ("PartDesign::Pad", "PartDesign::Pocket"):
                if str(getattr(o, "Type", "")) == "UpToFace":
                    up_to_face.append(o.Label)
        res.check(
            f"Hygiene/{bname}/NoUpToFaceFeatures",
            len(up_to_face) == 0,
            ", ".join(up_to_face) or "0 UpToFace",
        )

        # Unused sketches
        used_sketches = set()
        for o in b.Group:
            prof = getattr(o, "Profile", None)
            if prof and prof[0] is not None:
                used_sketches.add(prof[0])
            for ref_obj, _ in getattr(o, "ExternalGeometry", []):
                if ref_obj is not None:
                    used_sketches.add(ref_obj)
        unused = [
            s.Label
            for s in sketches
            if s not in used_sketches and s.Label not in ALLOWED_REFERENCE_SKETCH_LABELS
        ]
        res.check(
            f"Hygiene/{bname}/NoUnusedSketches",
            len(unused) == 0,
            ", ".join(unused) or "0 unused sketches",
        )

        # No ShapeString relying on missing font files
        missing_fonts = []
        for o in b.Group:
            if hasattr(o, "FontFile"):
                ff = str(o.FontFile)
                if not ff or not os.path.exists(ff):
                    missing_fonts.append(f"{o.Label}:{ff}")
        res.check(
            f"Hygiene/{bname}/NoMissingFonts",
            len(missing_fonts) == 0,
            ", ".join(missing_fonts) or "OK",
        )

        # No modeling features after Chamfer/Fillet dress-ups
        seen_dressup = False
        post_dressup = []
        modeling_types = (
            "PartDesign::Pad",
            "PartDesign::Pocket",
            "PartDesign::SubtractiveHelix",
            "PartDesign::AdditiveHelix",
            "PartDesign::Revolution",
            "PartDesign::Groove",
        )
        for o in b.Group:
            if o.TypeId in ("PartDesign::Chamfer", "PartDesign::Fillet"):
                seen_dressup = True
            elif seen_dressup and o.TypeId in modeling_types:
                post_dressup.append(o.Label)
        res.check(
            f"Hygiene/{bname}/DressupsAtEndOfTree",
            len(post_dressup) == 0,
            ", ".join(post_dressup) or "all chamfers/fillets at end",
        )

        # No zero-volume (no-op) features (intentionally Suppressed parametric features are skipped)
        prev_vol = 0.0
        noops = []
        solid_feat_types = modeling_types + ("PartDesign::Chamfer", "PartDesign::Fillet")
        for o in b.Group:
            if o.TypeId in solid_feat_types:
                if getattr(o, "Suppressed", False):
                    continue
                v = float(o.Shape.Volume)
                if abs(v - prev_vol) < 1e-4:
                    noops.append(f"{o.Label}(dV={v - prev_vol:.6f})")
                prev_vol = v
        res.check(
            f"Hygiene/{bname}/NoNoOpFeatures",
            len(noops) == 0,
            ", ".join(noops) or "all features modify solid",
        )


def check_solids_and_assembly(doc, target_bodies, res):
    shapes = {}
    for logical in target_bodies:
        body = find_body(doc, logical)
        res.check(f"Solid/{logical}/Exists", body is not None, logical)
        if body is None:
            continue
        sh = body.Shape
        shapes[logical] = sh
        is_single = len(sh.Solids) == 1
        is_valid = bool(sh.isValid())
        occt_ok = True
        occt_err = ""
        try:
            sh.check(True)
        except Exception as ex:
            occt_ok = False
            occt_err = str(ex)
        res.check(
            f"Solid/{logical}/ValidSingleSolid",
            is_single and is_valid and occt_ok,
            f"solids={len(sh.Solids)} valid={is_valid} occt_ok={occt_ok} vol={sh.Volume:.4f}"
            + (f" err={occt_err}" if occt_err else ""),
        )

    # Assembly interference checks
    pairs = [
        ("Body", "Bottom"),
        ("Body", "PcbStandoff"),
        ("Bottom", "PcbStandoff"),
    ]
    for a, b in pairs:
        if a in shapes and b in shapes:
            ov = float(shapes[a].common(shapes[b]).Volume)
            res.check(
                f"Assembly/{a}_vs_{b}_NoOverlap",
                ov < 0.001,
                f"overlap={ov:.6f} mm^3",
            )

    # Body vs Plunger at assembled positions (Plunger rotated 180 deg around Y so guides are at +Z rear,
    # -Y guide tab stays at -Y, +Y magnet faces Top PCB)
    if "Body" in shapes and "Plunger" in shapes:
        for label, z_rear in [("Retracted_Z79", 79.0), ("Extended_Z50", 50.0)]:
            pl = shapes["Plunger"].copy()
            pl.rotate(App.Vector(0, 0, 0), App.Vector(0, 1, 0), 180.0)
            pl.translate(App.Vector(0, 0, z_rear))
            ov = float(shapes["Body"].common(pl).Volume)
            res.check(
                f"Assembly/Body_vs_Plunger_{label}",
                ov < 0.001,
                f"overlap={ov:.6f} mm^3",
            )


def check_baseline_preservation(doc, target_bodies, baseline, export_dir, res):
    if not baseline:
        res.check("Baseline/Loaded", False, "baseline_metrics.json missing")
        return

    # Unchanged bodies: PcbStandoff must match baseline STEP/FCStd exactly
    for logical in ("PcbStandoff",):
        if logical not in target_bodies or logical not in baseline.get("bodies", {}):
            continue
        body = find_body(doc, logical)
        if body is None:
            continue
        base_m = baseline["bodies"][logical]
        sh = body.Shape
        dv = abs(float(sh.Volume) - base_m["volume"])
        bb = optimal_bb_list(sh)
        dbb = max(abs(a - b) for a, b in zip(bb, base_m["optimal_bb"]))
        res.check(
            f"Preserve/{logical}/VolumeMatch",
            dv < 0.05,
            f"new={sh.Volume:.4f} base={base_m['volume']:.4f} dV={dv:.4f}",
        )
        res.check(
            f"Preserve/{logical}/BBoxMatch",
            dbb < 0.005,
            f"max_dBB={dbb:.6f} mm",
        )
        # If baseline STEP exists on disk (or we compare against current export when not overwritten),
        # check symmetric difference if we have a reference shape? Only compare vs baseline JSON here
        # so re-running after export stays idempotent.

    # Unchanged Body zones
    if "Body" in target_bodies and "probes" in baseline:
        body = find_body(doc, "Body")
        if body is not None:
            bsh = body.Shape
            bp = baseline["probes"]
            preserved_probes = [
                ("body_reservoir_bore_clear", probe_cyl_vol(bsh, 0.0, 0.0, 0.5, 44.5, 7.45), 0.01),
                ("body_plunger_zone_x_m7p5_7p5_y_m8_2p5_z45_79", probe_box_vol(bsh, -7.5, 7.5, -8.0, 2.5, 45.0, 79.0), 0.15),
                ("body_gearbox_cavity_clear", probe_box_vol(bsh, -5.95, 5.95, -4.95, 4.95, 79.1, 87.9), 0.01),
                ("body_display_front_z4_78", probe_box_vol(bsh, 2.5, 33.5, 9.5, 12.0, 4.0, 78.0), 0.15),
            ]
            for pname, val, tol in preserved_probes:
                if pname in bp:
                    diff = abs(val - bp[pname])
                    res.check(
                        f"Preserve/Body/{pname}",
                        diff <= tol,
                        f"new={val:.4f} base={bp[pname]:.4f} diff={diff:.4f} (tol={tol})",
                    )


def check_functional_and_issue2_probes(doc, target_bodies, res):
    body_obj = find_body(doc, "Body") if "Body" in target_bodies else None
    bot_obj = find_body(doc, "Bottom") if "Bottom" in target_bodies else None
    pl_obj = find_body(doc, "Plunger") if "Plunger" in target_bodies else None
    params = doc.getObject("Params")

    # --- Body functional & Issue #2 probes ---
    if body_obj is not None:
        bsh = body_obj.Shape
        bb = bsh.optimalBoundingBox()
        res.check(
            "Probe/Body/OuterEnvelope",
            abs(bb.XMin - (-11.5)) < 0.01
            and abs(bb.XMax - 33.5) < 0.01
            and abs(bb.YMin - (-11.5)) < 0.01
            and abs(bb.YMax - 11.5) < 0.01
            and abs(bb.ZMin - 0.0) < 0.01
            and abs(bb.ZMax - 99.0) < 0.01,
            f"BB={optimal_bb_list(bsh)}",
        )

        # Shield cavity removed: solid wall at R=9.8..10.45 in the +Y/-X arc (e.g., angle 110..150 deg, Z=50..75)
        shield_probe = Part.makeBox(0.5, 0.5, 20.0, App.Vector(-5.25, 8.6, 52.0))
        # Radius at (-5.0, 8.85) = sqrt(25 + 78.32) = 10.16 mm (strictly inside old 9.75..10.5 Shield slot)
        sh_vol = float(bsh.common(shield_probe).Volume)
        res.check(
            "Probe/Body/ShieldCavityRemoved",
            sh_vol > 4.95,
            f"solid_vol={sh_vol:.4f}/5.0000 mm^3 at old Shield arc",
        )

        # Battery bore clear in the battery compartment (R=9.5 centered at (22, -1), Z=2..87) & thickened PcbPocket/Battery wall (Face262 >= 0.90 mm)
        bat_bore_clear = probe_cyl_vol(bsh, 22.0, -1.0, 2.0, 87.0, 9.45)
        res.check(
            "Probe/Body/BatteryBoreClear",
            bat_bore_clear < 0.01,
            f"intrusion={bat_bore_clear:.6f} mm^3",
        )
        # Sample solid wall between PcbPocket (14.65,6.40)->(13.25,4.80) and BatteryHole R=9.5@(22,-1) across Z=48.5..68.5
        wall_ok = True
        min_wall_vol = 999.0
        for px, py in [(14.65, 6.40), (13.95, 5.60), (13.25, 4.80)]:
            # Step 0.45 mm along outward normal toward (22,-1) into the middle of the >=0.91 mm wall
            dx, dy = 22.0 - px, -1.0 - py
            dist = math.hypot(dx, dy)
            cx, cy = px + 0.45 * dx / dist, py + 0.45 * dy / dist
            wv = probe_box_vol(bsh, cx - 0.25, cx + 0.25, cy - 0.25, cy + 0.25, 48.5, 68.5)
            min_wall_vol = min(min_wall_vol, wv)
            if wv < 0.5 * 0.5 * 20.0 * 0.95:
                wall_ok = False
        res.check(
            "Probe/Body/PcbBatteryWallThickened",
            wall_ok,
            f"min_probe_vol={min_wall_vol:.3f}/5.000 mm^3 along Z=48.5..68.5 (>=0.91 mm wall)",
        )

        # Option 2+ flush side-PCM battery bulge cutout (-X/-Y flush w/ Y=-10.5 inner back wall & AP2/BottomPcbRail through Z=88)
        if params is not None and hasattr(params, "BatteryBulgeMinX"):
            # Verify full axial slide-in of an Ø18.5 cell + W=6.0 mm, D_max=22.00 mm (+3.50 mm) side-PCM bulge at θ=211° across Z=1.5..87.5
            rad = math.radians(211.0)
            ux, uy = math.cos(rad), math.sin(rad)
            tx, ty = -uy, ux
            hw = 3.0  # 6.0 mm wide bulge
            r_in = math.sqrt(9.25 * 9.25 - hw * hw)
            r_out = 9.25 + 3.50  # D_max = 22.00 mm
            b_pts = [
                App.Vector(22.0 + r_in * ux - hw * tx, -1.0 + r_in * uy - hw * ty, 1.5),
                App.Vector(22.0 + r_out * ux - hw * tx, -1.0 + r_out * uy - hw * ty, 1.5),
                App.Vector(22.0 + r_out * ux + hw * tx, -1.0 + r_out * uy + hw * ty, 1.5),
                App.Vector(22.0 + r_in * ux + hw * tx, -1.0 + r_in * uy + hw * ty, 1.5),
            ]
            b_pts.append(b_pts[0])
            bulge_solid = Part.Face(Part.makePolygon(b_pts)).extrude(App.Vector(0, 0, 86.0))
            bulge_ov = float(bsh.common(bulge_solid).Volume)
            res.check(
                "Probe/Body/BatteryPcmBulgeSlideInClear",
                bulge_ov < 0.01,
                f"overlap={bulge_ov:.6f} mm^3 for D_max=22.00 x W=6.0 mm across Z=1.5..87.5",
            )
            # Closed outer back wall (Y=-11.20..-10.55 clears 0.25 mm Text engraving) across X=10.5..22.0, Z=2.0..68.0
            back_wall_vol = probe_box_vol(bsh, 10.5, 22.0, -11.20, -10.55, 2.0, 68.0)
            exp_back = 11.5 * 0.65 * 66.0
            res.check(
                "Probe/Body/BatteryCutoutClosedBackWall",
                back_wall_vol >= exp_back * 0.99,
                f"solid_vol={back_wall_vol:.2f}/{exp_back:.2f} mm^3 (1.00 mm outer wall, 0.75 mm at Text)",
            )
            # Solid septum between reservoir/plunger-guide and flush cutout (X=7.6..8.9 at Y=-5.5..-3.5; X=7.6..10.1 at Y=-2.0..-0.7)
            sep_res = probe_box_vol(bsh, 7.6, 8.9, -5.5, -3.5, 2.0, 68.0)
            sep_guide = probe_box_vol(bsh, 7.6, 10.1, -2.0, -0.7, 46.0, 68.0)
            exp_sep_res = 1.3 * 2.0 * 66.0
            exp_sep_guide = 2.5 * 1.3 * 22.0
            res.check(
                "Probe/Body/BatteryCutoutSeptumSolid",
                sep_res >= exp_sep_res * 0.98 and sep_guide >= exp_sep_guide * 0.98,
                f"res_septum={sep_res:.2f}/{exp_sep_res:.2f}, guide_septum={sep_guide:.2f}/{exp_sep_guide:.2f} mm^3",
            )
            # Trimmed BottomPcbRail: Power PCB ledge solid (Z=69.5..87.5), lower skirt open, and Z<69 support solid (zero overhang)
            rail_ledge = probe_box_vol(bsh, 9.1, 10.15, -2.0, -0.65, 69.5, 87.5)
            exp_ledge = 1.05 * 1.35 * 18.0
            rail_skirt_clear = probe_box_vol(bsh, 9.1, 10.3, -9.0, -3.5, 69.5, 87.5)
            rail_base_sup = probe_box_vol(bsh, 9.05, 10.15, -2.0, -0.65, 67.5, 68.9)
            exp_base = 1.10 * 1.35 * 1.4
            res.check(
                "Probe/Body/BottomPcbRailTrimmedAndSupported",
                rail_ledge >= exp_ledge * 0.98 and rail_skirt_clear < 0.01 and rail_base_sup >= exp_base * 0.98,
                f"ledge={rail_ledge:.2f}/{exp_ledge:.2f}, skirt_clear={rail_skirt_clear:.6f}, z69_support={rail_base_sup:.2f}/{exp_base:.2f} mm^3",
            )
            # Verify all 4 walls are 100% flush across Z=69.0 (zero step between Z=1..69 and Z=69..88)
            flush_targets = [
                ("X9_wall", 9.00, 9.00, -9.00, -3.30),
                ("X10p2_wall", 10.20, 10.20, -2.10, -0.60),
                ("Bevel45", 9.00, 10.20, -3.30, -2.10),
                ("CornerFilletR1p5", 9.00, 10.50, -10.50, -9.00),
            ]
            flush_matched = []
            for fname, x0, x1, y0, y1 in flush_targets:
                has_lo = any(
                    abs(f.BoundBox.XMin - x0) < 0.01 and abs(f.BoundBox.XMax - x1) < 0.01
                    and abs(f.BoundBox.YMin - y0) < 0.01 and abs(f.BoundBox.YMax - y1) < 0.01
                    and f.BoundBox.ZMin <= 1.05 and f.BoundBox.ZMax >= 68.95
                    for f in bsh.Faces
                )
                has_hi = any(
                    abs(f.BoundBox.XMin - x0) < 0.01 and abs(f.BoundBox.XMax - x1) < 0.01
                    and abs(f.BoundBox.YMin - y0) < 0.01 and abs(f.BoundBox.YMax - y1) < 0.01
                    and f.BoundBox.ZMin <= 69.05 and f.BoundBox.ZMax >= 87.95
                    for f in bsh.Faces
                )
                if has_lo and has_hi:
                    flush_matched.append(fname)
            res.check(
                "Probe/Body/BatteryCutoutFlushZ1to88",
                len(flush_matched) == 4,
                f"flush_Z1_88_walls={len(flush_matched)}/4 ({', '.join(flush_matched)})",
            )

        # -X motor-end retention catch on Body: deeper bite (1.05 mm -> X=-10.5..-9.45) + self-locking barb undercut
        catch_bite = float(params.NegXCatchBite) if (params and hasattr(params, "NegXCatchBite")) else 0.85
        negx_catch_vol = probe_box_vol(bsh, -10.5, -(10.5 - catch_bite) + 0.05, -2.0, 2.0, 90.5, 92.5)
        res.check(
            "Probe/Body/NegXMotorCatchPresent",
            negx_catch_vol >= 3.0,
            f"catch_vol={negx_catch_vol:.4f} mm^3 (bite={catch_bite:.2f} mm)",
        )
        if params is not None and hasattr(params, "NegXCatchUndercut") and float(params.NegXCatchUndercut) > 0.05:
            # Tip at X=-9.55, Z=90.52..90.68 should be solid; root undercut recess at X=-10.45..-10.30, |Y|<=0.5, Z=90.50..90.60 should be open
            tip_barb = probe_box_vol(bsh, -9.60, -9.47, -1.5, 1.5, 90.52, 90.68)
            root_clear = probe_box_vol(bsh, -10.45, -10.30, -0.5, 0.5, 90.50, 90.60)
            res.check(
                "Probe/Body/NegXCatchSelfLockingUndercut",
                tip_barb > 0.04 and root_clear < 0.005,
                f"tip_barb={tip_barb:.4f}, root_clear={root_clear:.6f} mm^3",
            )

        # -X dev pin release hole on Body (aligned with Bottom flex-tab tip bar Z=89.0..90.5, below NegXCatch)
        if params is not None and hasattr(params, "DevReleaseHole"):
            dev_hole_solid = probe_box_vol(bsh, -11.6, -10.4, -0.7, 0.7, 89.0, 90.0)
            if bool(params.DevReleaseHole):
                res.check(
                    "Probe/Body/DevReleaseHoleOpen",
                    dev_hole_solid < 0.01,
                    f"solid_in_slot={dev_hole_solid:.6f} mm^3 (expect open)",
                )
                if bot_obj is not None:
                    # Confirm pushing a pin through DevReleaseHole hits Bottom's solid flex-tab tip bar
                    tip_hit = probe_box_vol(bot_obj.Shape, -10.4, -9.3, -0.7, 0.7, 89.1, 90.3)
                    res.check(
                        "Probe/Body/DevReleaseHoleHitsBottomTabTip",
                        tip_hit >= 1.5,
                        f"bottom_tab_tip_vol={tip_hit:.3f} mm^3",
                    )
            else:
                res.check(
                    "Probe/Body/DevReleaseHoleSealed",
                    dev_hole_solid >= 1.2,
                    f"solid_wall_vol={dev_hole_solid:.4f} mm^3 (expect sealed)",
                )

        # 4 widened & shifted side hooks: X=1.5..5.0 and X=17.5..21.0, Y=±(10.5-HookProtrusion..10.5), Z=95.5..97.5
        hook_prot = float(params.HookProtrusion) if (params and hasattr(params, "HookProtrusion")) else 0.90
        hook_inner_y = 10.5 - hook_prot - 0.05
        for side_name, y0, y1 in [("PosY", hook_inner_y, 10.5), ("NegY", -10.5, -hook_inner_y)]:
            for idx, (x0, x1) in enumerate([(1.5, 5.0), (17.5, 21.0)], 1):
                hv = probe_box_vol(bsh, x0, x1, y0, y1, 95.5, 97.5)
                res.check(
                    f"Probe/Body/SideHook_{side_name}_{idx}",
                    hv >= 3.0,
                    f"hook_vol={hv:.4f} mm^3 (protrusion={hook_prot:.2f} mm)",
                )

        # AssemblyPocket1 stays open for Bottom variants (motor bore R=7.5 clear at Z=88.5..98.9)
        motor_clear = probe_cyl_vol(bsh, 0.0, 0.0, 88.5, 98.9, 7.6)
        res.check(
            "Probe/Body/MotorBoreClear",
            motor_clear < 0.001,
            f"intrusion={motor_clear:.6f} mm^3",
        )

        # PCB clearance in Body (exact extruded v0.3 Top PCB w/ Z=46.70 front + 3.0x2.0 reg notch, & Bottom PCB)
        top_pcb_pts = [
            App.Vector(-3.273863, 6.75, 46.7),
            App.Vector(-3.273863, 6.75, 88.0),
            App.Vector(9.75, 6.75, 88.0),
            App.Vector(9.75, 6.75, 98.8),
            App.Vector(27.0, 6.75, 98.8),
            App.Vector(27.0, 6.75, 69.2),
            App.Vector(15.35, 6.75, 69.2),
            App.Vector(15.35, 6.75, 46.7),
            App.Vector(6.5, 6.75, 46.7),
            App.Vector(6.5, 6.75, 48.7),
            App.Vector(3.5, 6.75, 48.7),
            App.Vector(3.5, 6.75, 46.7),
            App.Vector(-3.273863, 6.75, 46.7),
        ]
        top_pcb_solid = Part.Face(Part.makePolygon(top_pcb_pts)).extrude(App.Vector(0, 1.0, 0))
        bot_pcb_pts = [
            App.Vector(9.4, -0.45, 69.2),
            App.Vector(9.4, -0.45, 88.0),
            App.Vector(14.2, -0.45, 88.0),
            App.Vector(14.2, -0.45, 98.8),
            App.Vector(30.490307, -0.45, 98.8),
            App.Vector(30.490307, -0.45, 88.0),
            App.Vector(32.040307, -0.45, 88.0),
            App.Vector(32.040307, -0.45, 69.2),
            App.Vector(9.4, -0.45, 69.2),
        ]
        bot_pcb_solid = Part.Face(Part.makePolygon(bot_pcb_pts)).extrude(App.Vector(0, 1.0, 0))
        top_pcb_inner = float(bsh.common(top_pcb_solid).Volume)
        res.check(
            "Probe/Body/TopPcbClearance",
            top_pcb_inner < 0.01,
            f"overlap={top_pcb_inner:.6f} mm^3",
        )
        bot_pcb_inner = float(bsh.common(bot_pcb_solid).Volume)
        res.check(
            "Probe/Body/BottomPcbClearance",
            bot_pcb_inner < 0.01,
            f"overlap={bot_pcb_inner:.6f} mm^3",
        )

        # Option B PCB pocket extension (PcbPocketStartZ=46.50), front reg boss, and tightened -X slot
        if params is not None and hasattr(params, "PcbRegBossCenterX"):
            # 1.50 mm solid bulkhead between ReservoirDepth=45.0 and PcbPocketStartZ=46.5 across X=-3.3..15.3, Y=5.5..7.0
            bh_vol = probe_box_vol(bsh, -3.3, 15.3, 5.5, 7.0, 45.0, 46.5)
            exp_bh = 18.6 * 1.5 * 1.5
            res.check(
                "Probe/Body/PcbPocketBulkhead1p5mm",
                bh_vol >= exp_bh * 0.99,
                f"solid_vol={bh_vol:.2f}/{exp_bh:.2f} mm^3 (Z=45.0..46.5)",
            )
            # Front registration boss engages inside PCB notch (X=3.5..6.5, Y=6.75..7.75, Z=46.7..48.7),
            # sits flush with the Y=8.05 display shelf, and clears the display (Y>=8.05)
            boss_vol = probe_box_vol(bsh, 3.5, 6.5, 6.75, 7.75, 46.7, 48.7)
            boss_flush = probe_box_vol(bsh, 4.0, 6.0, 7.96, 8.04, 46.7, 47.7)
            exp_flush = 2.0 * 0.08 * 1.0
            disp_inner = Part.makeBox(17.88, 2.34, 62.48, App.Vector(2.11, 8.06, 6.01))
            disp_ov = float(bsh.common(disp_inner).Volume)
            res.check(
                "Probe/Body/PcbRegBossPresentAndClearOfDisplay",
                boss_vol >= 4.0 and boss_flush >= exp_flush * 0.98 and disp_ov < 0.005,
                f"boss_in_notch={boss_vol:.3f} mm^3, flush_y8p05={boss_flush:.3f}/{exp_flush:.3f}, disp_overlap={disp_ov:.6f}",
            )
            # Top outer wall closed near PcbStepBevel (Y=10.55..11.45, X=0.5..3.3, Z=44.0..48.0 — no piercing hole)
            top_wall_vol = probe_box_vol(bsh, 0.5, 3.3, 10.55, 11.45, 44.0, 48.0)
            exp_top_wall = 2.8 * 0.9 * 4.0
            res.check(
                "Probe/Body/TopOuterWallClosedNearPcbStep",
                top_wall_vol >= exp_top_wall * 0.99,
                f"solid_vol={top_wall_vol:.3f}/{exp_top_wall:.3f} mm^3",
            )
            # Tightened -X PCB slot: open Y=6.76..7.84, solid lowered ceiling Y=7.86..8.04
            slot_open = probe_box_vol(bsh, -3.65, -2.55, 6.76, 7.84, 47.0, 87.0)
            slot_ceil = probe_box_vol(bsh, -3.65, -2.55, 7.86, 8.04, 47.0, 87.0)
            exp_ceil = 1.1 * 0.18 * 40.0
            res.check(
                "Probe/Body/TopPcbNegXSlotTightened",
                slot_open < 0.005 and slot_ceil >= exp_ceil * 0.99,
                f"slot_open_solid={slot_open:.6f}, ceiling_solid={slot_ceil:.3f}/{exp_ceil:.3f} mm^3 (1.10 mm slot)",
            )

    # --- Bottom functional & Issue #2 probes ---
    if bot_obj is not None:
        bt = bot_obj.Shape
        bb = bt.optimalBoundingBox()
        res.check(
            "Probe/Bottom/FlushAtZ89",
            bb.ZMin >= 88.999 and abs(bb.ZMax - 101.5) < 0.01,
            f"Z=[{bb.ZMin:.4f}, {bb.ZMax:.4f}] (expect [89.0, 101.5])",
        )
        res.check(
            "Probe/Bottom/NoLengthGrowth",
            bb.ZMax <= 101.501,
            f"ZMax={bb.ZMax:.4f} mm",
        )

        # Motor rear backing plate thickness >= 2.50 - MotorBackOffset across R=3.5..7.4 mm
        motor_back_off = float(params.MotorBackOffset) if (params and hasattr(params, "MotorBackOffset")) else 0.0
        seat_z = 99.0 + motor_back_off
        expected_thick = 101.5 - seat_z
        min_plate_vol = 999.0
        for r in (3.5, 5.5, 7.4):
            for deg in (0, 45, 90, 135, 180, 225, 270, 315):
                ang = math.radians(deg)
                cx = r * math.cos(ang)
                cy = r * math.sin(ang)
                v = probe_box_vol(bt, cx - 0.1, cx + 0.1, cy - 0.1, cy + 0.1, seat_z, 101.5)
                if v < min_plate_vol:
                    min_plate_vol = v
        min_thick_mm = min_plate_vol / 0.04  # cross-section 0.2 * 0.2 = 0.04 mm^2
        res.check(
            "Probe/Bottom/MotorBackplateSolid2p5mm",
            min_thick_mm >= expected_thick - 0.01,
            f"min_thickness={min_thick_mm:.4f} mm across R=3.5..7.4 (seat_z={seat_z:.2f})",
        )

        # Center brass boss recess at R<=2.8 mm: seat_z..seat_z+1.45 clear, seat_z+1.55..101.45 solid
        boss_clear = probe_cyl_vol(bt, 0.0, 0.0, seat_z, seat_z + 1.45, 2.8)
        boss_back = probe_cyl_vol(bt, 0.0, 0.0, seat_z + 1.55, 101.45, 2.8)
        expected_boss_back = math.pi * (2.8 ** 2) * (101.45 - (seat_z + 1.55))
        res.check(
            "Probe/Bottom/MotorBossPocketPreserved",
            boss_clear < 0.01 and abs(boss_back - expected_boss_back) < 0.2,
            f"recess_solid={boss_clear:.4f}, back_solid={boss_back:.2f}/{expected_boss_back:.2f}",
        )

        # Motor bore (Ø15.4 mm -> R=7.60 safe probe) clear in Z=89.0..seat_z-0.05
        cup_bore_clear = probe_cyl_vol(bt, 0.0, 0.0, 89.0, seat_z - 0.05, 7.60)
        res.check(
            "Probe/Bottom/MotorCupBoreClear",
            cup_bore_clear < 0.001,
            f"intrusion={cup_bore_clear:.6f} mm^3",
        )

        # Vented radial-rib MotorCup: 4 solid full-height ribs (110, 135.5, 224.5, 250 deg) + 2 open vent channels (122.5, 237.5 deg)
        for rname, deg in [("PosY_110", 110.0), ("NegXPosY_135p5", 135.5), ("NegXNegY_224p5", 224.5), ("NegY_250", 250.0)]:
            rad = math.radians(deg)
            px, py = 8.3 * math.cos(rad), 8.3 * math.sin(rad)
            sv = probe_box_vol(bt, px - 0.3, px + 0.3, py - 0.3, py + 0.3, 90.0, 98.5)
            expected = 0.6 * 0.6 * 8.5
            res.check(
                f"Probe/Bottom/MotorCupRib_{rname}",
                sv >= expected * 0.95,
                f"vol={sv:.3f}/{expected:.3f} mm^3",
            )
            # Also verify outer attachment to full-height OuterRidge at R=9.25 (Z=89.5..98.5)
            ox, oy = 9.25 * math.cos(rad), 9.25 * math.sin(rad)
            ov = probe_box_vol(bt, ox - 0.25, ox + 0.25, oy - 0.25, oy + 0.25, 89.5, 98.5)
            exp_ov = 0.5 * 0.5 * 9.0
            res.check(
                f"Probe/Bottom/MotorCupRibFullHeightBacked_{rname}",
                ov >= exp_ov * 0.95,
                f"outer_vol={ov:.3f}/{exp_ov:.3f} mm^3",
            )
        for vname, deg in [("UpperVent_122p5", 122.5), ("LowerVent_237p5", 237.5)]:
            rad = math.radians(deg)
            px, py = 8.35 * math.cos(rad), 8.35 * math.sin(rad)
            vv = probe_box_vol(bt, px - 0.3, px + 0.3, py - 0.3, py + 0.3, 89.5, 98.5)
            res.check(
                f"Probe/Bottom/MotorCupVentOpen_{vname}",
                vv < 0.01,
                f"solid_in_vent={vv:.6f} mm^3",
            )

        # +X motor wire exit open toward PCB side (X=5.0..9.5, Y=-4.0..4.0, Z=89.5..98.5)
        wire_exit = probe_box_vol(bt, 5.0, 9.0, -4.0, 4.0, 89.5, 98.5)
        res.check(
            "Probe/Bottom/MotorWireExitOpenPosX",
            wire_exit < 0.01,
            f"solid_in_wire_exit={wire_exit:.6f} mm^3",
        )

        # -X slotted flex-tab: solid full-thickness wall (R=NegXTabInnerRadius..10.45), open window at Z=90.6..92.4,
        # clear radial flex space behind tab (R=7.75..NegXTabInnerRadius-0.05), and rounded-bottom flanking U-slots
        slot_len = float(params.NegXFlexSlotLength) if (params and hasattr(params, "NegXFlexSlotLength")) else 9.5
        tab_inner_r = float(params.NegXTabInnerRadius) if (params and hasattr(params, "NegXTabInnerRadius")) else 9.0
        tab_hw = float(params.NegXTabHalfWidth) if (params and hasattr(params, "NegXTabHalfWidth")) else 4.5
        slot_w = float(params.NegXTabSlotWidth) if (params and hasattr(params, "NegXTabSlotWidth")) else 0.8
        slot_z_end = 89.0 + slot_len
        gap_h = (slot_z_end - 0.1) - 89.5
        tab_solid = probe_box_vol(bt, -10.4, -(tab_inner_r + 0.05), -(tab_hw - 0.3), tab_hw - 0.3, 92.6, 98.5)
        tab_window = probe_box_vol(bt, -10.5, -8.8, -2.0, 2.0, 90.6, 92.4)
        gap_outer = Part.makeCylinder(tab_inner_r - 0.05, gap_h, App.Vector(0, 0, 89.5))
        gap_inner = Part.makeCylinder(7.75, gap_h, App.Vector(0, 0, 89.5))
        gap_clip = Part.makeBox(10.0, 2 * (tab_hw - 0.1), gap_h, App.Vector(-10.0, -(tab_hw - 0.1), 89.5))
        tab_flex_gap = float(bt.common(gap_outer.cut(gap_inner).common(gap_clip)).Volume)
        res.check(
            "Probe/Bottom/NegXFlexTabSolid",
            tab_solid > 40.0,
            f"vol={tab_solid:.3f} mm^3 (R_in={tab_inner_r:.2f}, halfW={tab_hw:.2f})",
        )
        res.check("Probe/Bottom/NegXFlexTabWindowOpen", tab_window < 0.01, f"vol={tab_window:.6f} mm^3")
        res.check(
            "Probe/Bottom/NegXFlexTabBackGapClear",
            tab_flex_gap < 0.01,
            f"vol={tab_flex_gap:.6f} mm^3 (R=7.75..{tab_inner_r-0.05:.2f}, Z=89.5..{slot_z_end-0.1:.1f})",
        )

        # Flanking U-slots around -X flex-tab (Y = ±(tab_hw..tab_hw+slot_w), Z = 89.5..slot_z_end-slot_w/2)
        sy0, sy1 = tab_hw + 0.10, tab_hw + slot_w - 0.10
        sz_top = slot_z_end - slot_w / 2.0 - 0.05
        slot_pos = probe_box_vol(bt, -10.2, -7.8, sy0, sy1, 89.5, sz_top)
        slot_neg = probe_box_vol(bt, -10.2, -7.8, -sy1, -sy0, 89.5, sz_top)
        res.check(
            "Probe/Bottom/NegXFlexTabSlotsClear",
            slot_pos < 0.01 and slot_neg < 0.01,
            f"posY_slot={slot_pos:.6f}, negY_slot={slot_neg:.6f} (Y=±{tab_hw:.2f}..{tab_hw+slot_w:.2f}, len={slot_len:.2f} mm)",
        )
        # Widened side legs beside NegXCatchWindow (Y = ±(2.4..tab_hw-0.15), Z = 90.5..98.5)
        leg_pos = probe_box_vol(bt, -10.2, -8.5, 2.4, tab_hw - 0.15, 90.5, 98.5)
        leg_neg = probe_box_vol(bt, -10.2, -8.5, -(tab_hw - 0.15), -2.4, 90.5, 98.5)
        res.check(
            "Probe/Bottom/NegXFlexTabSideLegsReinforced",
            leg_pos > 16.0 and leg_neg > 16.0,
            f"posY_leg={leg_pos:.3f}, negY_leg={leg_neg:.3f} mm^3 (width={tab_hw - 2.2:.2f} mm each)",
        )

        # Pocket033 button-flex relief preserved (Y=9.0..10.5, X=0..22, Z=89.5..93.8 empty)
        p33_vol = probe_box_vol(bt, 0.0, 22.0, 9.1, 10.45, 89.5, 93.8)
        res.check(
            "Probe/Bottom/ButtonFlexReliefPreserved",
            p33_vol < 0.01,
            f"solid_in_Pocket033={p33_vol:.6f} mm^3",
        )

        # +Y hook ligament >= 1.4 mm above Pocket033 (Z=94.1..95.4 solid under both +Y clip holes)
        lig1 = probe_box_vol(bt, 2.0, 4.5, 9.2, 10.3, 94.1, 95.4)
        lig2 = probe_box_vol(bt, 18.0, 20.5, 9.2, 10.3, 94.1, 95.4)
        exp_lig = 2.5 * 1.1 * 1.3
        res.check(
            "Probe/Bottom/PosYHookLigamentThickened",
            lig1 >= exp_lig * 0.90 and lig2 >= exp_lig * 0.90,
            f"lig1={lig1:.3f}, lig2={lig2:.3f} (expect ~{exp_lig:.3f} mm^3)",
        )

        # 4 side clip holes open at Z=95.6..97.4
        for side_name, y0, y1 in [("PosY", 9.0, 10.5), ("NegY", -10.5, -9.0)]:
            for idx, (x0, x1) in enumerate([(1.7, 4.8), (17.7, 20.8)], 1):
                hv = probe_box_vol(bt, x0, x1, y0, y1, 95.6, 97.4)
                res.check(
                    f"Probe/Bottom/ClipHole_{side_name}_{idx}_Open",
                    hv < 0.01,
                    f"solid={hv:.6f} mm^3",
                )

        # PCB clearance inside Bottom (exact extruded v0.3 Top PCB & Bottom PCB footprints)
        top_pcb_pts = [
            App.Vector(-3.273863, 6.75, 46.7),
            App.Vector(-3.273863, 6.75, 88.0),
            App.Vector(9.75, 6.75, 88.0),
            App.Vector(9.75, 6.75, 98.8),
            App.Vector(27.0, 6.75, 98.8),
            App.Vector(27.0, 6.75, 69.2),
            App.Vector(15.35, 6.75, 69.2),
            App.Vector(15.35, 6.75, 46.7),
            App.Vector(6.5, 6.75, 46.7),
            App.Vector(6.5, 6.75, 48.7),
            App.Vector(3.5, 6.75, 48.7),
            App.Vector(3.5, 6.75, 46.7),
            App.Vector(-3.273863, 6.75, 46.7),
        ]
        top_pcb_solid = Part.Face(Part.makePolygon(top_pcb_pts)).extrude(App.Vector(0, 1.0, 0))
        bot_pcb_pts = [
            App.Vector(9.4, -0.45, 69.2),
            App.Vector(9.4, -0.45, 88.0),
            App.Vector(14.2, -0.45, 88.0),
            App.Vector(14.2, -0.45, 98.8),
            App.Vector(30.490307, -0.45, 98.8),
            App.Vector(30.490307, -0.45, 88.0),
            App.Vector(32.040307, -0.45, 88.0),
            App.Vector(32.040307, -0.45, 69.2),
            App.Vector(9.4, -0.45, 69.2),
        ]
        bot_pcb_solid = Part.Face(Part.makePolygon(bot_pcb_pts)).extrude(App.Vector(0, 1.0, 0))
        top_pcb_bot = float(bt.common(top_pcb_solid).Volume)
        bot_pcb_bot = float(bt.common(bot_pcb_solid).Volume)
        res.check("Probe/Bottom/TopPcbClearance", top_pcb_bot < 0.01, f"overlap={top_pcb_bot:.6f}")
        res.check("Probe/Bottom/BottomPcbClearance", bot_pcb_bot < 0.01, f"overlap={bot_pcb_bot:.6f}")

    # --- Plunger functional probes (3-land bearing profile, tightened guides, 6mm magnet slot) ---
    if pl_obj is not None:
        psh = pl_obj.Shape
        pbb = psh.optimalBoundingBox()
        r_bear = float(params.PlungerBearingRadius) if (params and hasattr(params, "PlungerBearingRadius")) else 5.20
        r_waist = float(params.PlungerWaistRadius) if (params and hasattr(params, "PlungerWaistRadius")) else 5.05
        gx = float(params.PlungerGuideXReach) if (params and hasattr(params, "PlungerGuideXReach")) else 7.15
        gy = float(params.PlungerGuideNegYReach) if (params and hasattr(params, "PlungerGuideNegYReach")) else 7.15
        res.check(
            "Probe/Plunger/OuterEnvelope",
            abs(pbb.XMin - (-gx)) < 0.01
            and abs(pbb.XMax - gx) < 0.01
            and abs(pbb.YMin - (-gy)) < 0.01
            # +Y bearing lands carry a 0.15 mm flat chord trimmed tangent to the waist radius
            and abs(pbb.YMax - r_waist) < 0.01
            and abs(pbb.ZMin - 0.0) < 0.01
            and abs(pbb.ZMax - 40.0) < 0.01,
            f"BB={optimal_bb_list(psh)}",
        )
        # +Y land flat: no material above the waist radius (gives TMAG5273 package clearance)
        flat_vol = probe_box_vol(psh, -gx - 0.1, gx + 0.1, r_waist + 0.005, r_bear + 0.1, -0.5, 40.5)
        res.check(
            "Probe/Plunger/PlusYLandFlatClear",
            flat_vol < 0.01,
            f"solid_above_waist={flat_vol:.6f} mm^3 (flat at Y={r_waist:.2f}, cut={r_bear - r_waist:.2f} mm)",
        )
        # Bearing lands solid at R = r_bear - 0.08..r_bear - 0.02 across Rear, Mid, Front
        # (allow ~6% ring loss from the +Y flat chord)
        for lname, z0, z1 in [("Rear", 0.5, 4.0), ("Mid", 12.8, 17.8), ("Front", 27.8, 33.0)]:
            lv = probe_ring_vol(psh, 0.0, 0.0, z0, z1, r_bear - 0.08, r_bear - 0.02)
            exp_lv = math.pi * ((r_bear - 0.02)**2 - (r_bear - 0.08)**2) * (z1 - z0)
            res.check(
                f"Probe/Plunger/BearingLand_{lname}",
                lv >= exp_lv * 0.90,
                f"ring_vol={lv:.3f}/{exp_lv:.3f} mm^3 (incl. +Y flat)",
            )
        # Waists clear outside R = r_waist + 0.03
        for wname, z0, z1 in [("MagnetWaist", 5.3, 11.3), ("UpperWaist", 19.3, 26.3)]:
            wv = probe_ring_vol(psh, 0.0, 0.0, z0, z1, r_waist + 0.03, r_bear + 0.1)
            res.check(
                f"Probe/Plunger/WaistRecessed_{wname}",
                wv < 0.01,
                f"intrusion={wv:.6f} mm^3",
            )
        # 6mm magnet slot open in Z=5.1..11.2 (R=1.0 @ Y=3.85) with axial end-stops above & below
        mag_start = float(params.MagnetStartZ) if (params and hasattr(params, "MagnetStartZ")) else 5.0
        mag_len = float(params.MagnetLength) if (params and hasattr(params, "MagnetLength")) else 6.30
        mag_clear = probe_cyl_vol(psh, 0.0, 3.85, mag_start + 0.1, mag_start + mag_len - 0.1, 1.0)
        mag_stop_lo = probe_box_vol(psh, -0.8, 0.8, 3.2, 4.5, mag_start - 0.8, mag_start - 0.1)
        mag_stop_hi = probe_box_vol(psh, -0.8, 0.8, 3.2, 4.5, mag_start + mag_len + 0.1, mag_start + mag_len + 0.8)
        res.check(
            "Probe/Plunger/MagnetSlot6mmCaptured",
            mag_clear < 0.01 and mag_stop_lo >= 1.2 and mag_stop_hi >= 1.2,
            f"slot_solid={mag_clear:.4f}, lo_stop={mag_stop_lo:.3f}, hi_stop={mag_stop_hi:.3f}",
        )
        # Tightened guide tabs solid near outer tips
        tab_px = probe_box_vol(psh, 6.2, 7.10, -0.90, 0.90, 0.5, 3.5)
        tab_nx = probe_box_vol(psh, -7.10, -6.2, -0.90, 0.90, 0.5, 3.5)
        tab_ny = probe_box_vol(psh, -1.40, 1.40, -7.10, -6.2, 0.5, 3.5)
        res.check(
            "Probe/Plunger/TightenedGuideTabs",
            tab_px > 4.5 and tab_nx > 4.5 and tab_ny > 7.0,
            f"+X={tab_px:.2f}, -X={tab_nx:.2f}, -Y={tab_ny:.2f} mm^3",
        )


def export_and_check_steps(doc, target_bodies, export_dir, do_export, res):
    os.makedirs(export_dir, exist_ok=True)
    for logical in target_bodies:
        body = find_body(doc, logical)
        if body is None:
            continue
        step_path = os.path.join(export_dir, BODY_SPEC[logical]["step"])
        if do_export:
            body.Shape.exportStep(step_path)

        if not os.path.exists(step_path):
            res.check(f"STEP/{logical}/Exists", False, f"missing {step_path}")
            continue

        bsh = body.Shape
        ssh = Part.read(step_path)
        dv = abs(float(ssh.Volume) - float(bsh.Volume))
        bb_b = optimal_bb_list(bsh)
        bb_s = optimal_bb_list(ssh)
        dbb = max(abs(a - b) for a, b in zip(bb_b, bb_s))
        faces_match = len(ssh.Faces) == len(bsh.Faces)
        valid_single = bool(ssh.isValid()) and len(ssh.Solids) == 1
        res.check(
            f"STEP/{logical}/Parity",
            valid_single and dv < 0.01 and dbb < 0.001 and faces_match,
            f"valid={valid_single} dV={dv:.6f} dBB={dbb:.6f} faces={len(ssh.Faces)}/{len(bsh.Faces)}",
        )


def parse_args():
    # When invoked under freecadcmd, sys.argv contains freecadcmd + script path
    argv = [a for a in sys.argv[1:] if not a.endswith(".py")]
    p = argparse.ArgumentParser(description="Verify Pump.FCStd geometry & export STEP files.")
    p.add_argument("--fcstd", default=DEFAULT_FCSTD)
    p.add_argument("--export-dir", default=DEFAULT_EXPORT_DIR)
    p.add_argument("--baseline", default=DEFAULT_BASELINE)
    p.add_argument("--capture-baseline", action="store_true")
    p.add_argument("--export-step", action="store_true")
    p.add_argument("--bodies", default="Body,Bottom,Plunger,PcbStandoff")
    p.add_argument("--skip-hygiene", action="store_true")
    p.add_argument("--skip-probes", action="store_true")
    p.add_argument("--skip-step", action="store_true")
    p.add_argument("--report-only", action="store_true")
    return p.parse_args(argv)


def main():
    args = parse_args()
    target_bodies = [b.strip() for b in args.bodies.split(",") if b.strip()]

    doc = App.openDocument(args.fcstd)

    if args.capture_baseline:
        metrics = collect_body_metrics(doc, args.export_dir)
        os.makedirs(os.path.dirname(args.baseline), exist_ok=True)
        with open(args.baseline, "w") as f:
            json.dump(metrics, f, indent=2)
        print(f"Captured baseline metrics to {args.baseline}")
        for k, v in metrics["bodies"].items():
            print(f"  {k}: vol={v['volume']:.4f}, faces={v['faces']}, bb={v['optimal_bb']}")
        for k, v in metrics["probes"].items():
            print(f"  probe {k}: {v}")
        App.closeDocument(doc.Name)
        return 0

    baseline = None
    if os.path.exists(args.baseline):
        with open(args.baseline) as f:
            baseline = json.load(f)

    res = CheckResult()

    if not args.skip_hygiene:
        check_hygiene(doc, target_bodies, res)

    check_solids_and_assembly(doc, target_bodies, res)
    check_baseline_preservation(doc, target_bodies, baseline, args.export_dir, res)

    if not args.skip_probes:
        check_functional_and_issue2_probes(doc, target_bodies, res)

    if not args.skip_step:
        export_and_check_steps(doc, target_bodies, args.export_dir, args.export_step, res)

    App.closeDocument(doc.Name)

    print(f"\n=== PUMP VERIFICATION SUMMARY ({len(res.passes)} passed, {len(res.failures)} failed) ===")
    for msg in res.passes:
        print(f"  [PASS] {msg}")
    for msg in res.failures:
        print(f"  [FAIL] {msg}")

    if args.report_only:
        return 0
    return 0 if res.ok() else 1


if __name__ == "__main__":
    sys.exit(main())
