"""Validation helpers for SUMO `.net.xml` road network and signal topology files."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
VALID_SIGNAL_CHARS = set("GgyYrRoOsu")


def discover_net_files(repo_root: Path) -> list[Path]:
    """Return all `.net.xml` files in the repository, skipping ignored directories."""
    results: list[Path] = []
    for path in sorted(repo_root.rglob("*.net.xml")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        results.append(path)
    return results


def _parse_boundary_quad(raw: str, attr_name: str, errors: list[str]) -> tuple[float, float, float, float] | None:
    """Parse a 4-float SUMO boundary attribute `xmin,ymin,xmax,ymax`."""
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        errors.append(f"<location> '{attr_name}' must contain 4 comma-separated floats, got '{raw}'.")
        return None
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError:
        errors.append(f"<location> '{attr_name}' contains non-numeric values: '{raw}'.")
        return None
    if not all(math.isfinite(v) for v in vals):
        errors.append(f"<location> '{attr_name}' contains non-finite values: '{raw}'.")
        return None
    xmin, ymin, xmax, ymax = vals
    if xmin >= xmax or ymin >= ymax:
        errors.append(f"<location> '{attr_name}' has invalid bounds (min >= max): '{raw}'.")
    return xmin, ymin, xmax, ymax


def _parse_finite_float(raw: str | None, context: str, errors: list[str]) -> float | None:
    """Parse a required finite float attribute."""
    if raw is None or not raw.strip():
        errors.append(f"Missing numeric attribute for {context}.")
        return None
    try:
        val = float(raw)
    except ValueError:
        errors.append(f"Invalid float '{raw}' for {context}.")
        return None
    if not math.isfinite(val):
        errors.append(f"Non-finite float '{raw}' for {context}.")
        return None
    return val


def _validate_location(root: ET.Element, errors: list[str]) -> None:
    """Validate `<location>` boundaries including geographic lon/lat limits when projected."""
    location = root.find("location")
    if location is None:
        errors.append("Missing required <location> element in .net.xml.")
        return

    conv_raw = location.attrib.get("convBoundary", "")
    _parse_boundary_quad(conv_raw, "convBoundary", errors)

    orig_raw = location.attrib.get("origBoundary", "")
    if orig_raw:
        orig = _parse_boundary_quad(orig_raw, "origBoundary", errors)
        proj = location.attrib.get("projParameter", "!")
        # When projParameter != '!' or origBoundary looks like lon/lat (not SUMO sentinel 1e40),
        # enforce valid WGS84 geographic bounds so Deck.gl/Leaflet overlays align cleanly.
        if orig is not None and (proj != "!" or all(abs(v) <= 360.0 for v in orig)):
            lon_min, lat_min, lon_max, lat_max = orig
            if not (-180.0 <= lon_min <= 180.0 and -180.0 <= lon_max <= 180.0):
                errors.append(f"<location> origBoundary longitude out of [-180, 180]: {orig_raw}.")
            if not (-90.0 <= lat_min <= 90.0 and -90.0 <= lat_max <= 90.0):
                errors.append(f"<location> origBoundary latitude out of [-90, 90]: {orig_raw}.")


def validate_sumo_net(net_path: Path) -> list[str]:
    """Validate a SUMO `.net.xml` file and return a list of human-readable error strings."""
    if not net_path.is_file():
        return [f"SUMO network file does not exist: {net_path}"]

    try:
        tree = ET.parse(net_path)
    except ET.ParseError as exc:
        return [f"Malformed XML in '{net_path.name}': {exc}"]

    root = tree.getroot()
    if root.tag != "net":
        return [f"Expected root tag <net>, found <{root.tag}>."]

    errors: list[str] = []
    _validate_location(root, errors)

    # 1. Collect and validate junctions
    junction_ids: set[str] = set()
    tls_junction_ids: set[str] = set()
    junction_inc_lanes: list[tuple[str, list[str]]] = []

    for junc in root.findall("junction"):
        jid = junc.attrib.get("id", "").strip()
        if not jid:
            errors.append("Found <junction> without an 'id' attribute.")
            continue
        if jid in junction_ids:
            errors.append(f"Duplicate <junction> id '{jid}'.")
        junction_ids.add(jid)

        _parse_finite_float(junc.attrib.get("x"), f"<junction id='{jid}'> x", errors)
        _parse_finite_float(junc.attrib.get("y"), f"<junction id='{jid}'> y", errors)

        if junc.attrib.get("type") == "traffic_light":
            tls_junction_ids.add(jid)

        inc_raw = junc.attrib.get("incLanes", "").strip()
        if inc_raw:
            junction_inc_lanes.append((jid, inc_raw.split()))

    # 2. Collect and validate non-internal edges & lanes
    edge_ids: set[str] = set()
    lane_ids: set[str] = set()
    non_internal_edge_count = 0

    for edge in root.findall("edge"):
        eid = edge.attrib.get("id", "").strip()
        if not eid:
            errors.append("Found <edge> without an 'id' attribute.")
            continue
        if eid in edge_ids:
            errors.append(f"Duplicate <edge> id '{eid}'.")
        edge_ids.add(eid)

        is_internal = edge.attrib.get("function") == "internal" or eid.startswith(":")
        if not is_internal:
            non_internal_edge_count += 1
            for endpoint in ("from", "to"):
                jref = edge.attrib.get(endpoint, "").strip()
                if not jref:
                    errors.append(f"<edge id='{eid}'> missing '{endpoint}' junction attribute.")
                elif jref not in junction_ids:
                    errors.append(f"<edge id='{eid}'> references unknown '{endpoint}' junction '{jref}'.")

        lanes = edge.findall("lane")
        if not lanes:
            errors.append(f"<edge id='{eid}'> contains no <lane> definitions.")
        for lane in lanes:
            lid = lane.attrib.get("id", "").strip()
            if not lid:
                errors.append(f"<edge id='{eid}'> contains a <lane> without 'id'.")
                continue
            if lid in lane_ids:
                errors.append(f"Duplicate <lane> id '{lid}'.")
            lane_ids.add(lid)

            speed = _parse_finite_float(lane.attrib.get("speed"), f"<lane id='{lid}'> speed", errors)
            length = _parse_finite_float(lane.attrib.get("length"), f"<lane id='{lid}'> length", errors)
            if speed is not None and speed <= 0:
                errors.append(f"<lane id='{lid}'> speed must be > 0, got {speed}.")
            if length is not None and length <= 0:
                errors.append(f"<lane id='{lid}'> length must be > 0, got {length}.")

            shape = lane.attrib.get("shape", "").strip()
            if shape and len(shape.split()) < 2:
                errors.append(f"<lane id='{lid}'> shape must contain at least 2 coordinate pairs.")

    if non_internal_edge_count == 0:
        errors.append("Network must define at least one non-internal <edge>.")

    # Verify junction incLanes reference known lanes
    for jid, inc_tokens in junction_inc_lanes:
        for lid in inc_tokens:
            if lid not in lane_ids:
                errors.append(f"<junction id='{jid}'> incLanes references unknown lane '{lid}'.")

    # 3. Validate <tlLogic> programs and phases
    tl_state_lengths: dict[str, int] = {}
    tl_logics = root.findall("tlLogic")
    if not tl_logics:
        errors.append("Network must define at least one <tlLogic> traffic light program for EcoTwin RL control.")

    for tl in tl_logics:
        tl_id = tl.attrib.get("id", "").strip()
        if not tl_id:
            errors.append("Found <tlLogic> without an 'id' attribute.")
            continue

        phases = tl.findall("phase")
        if not phases:
            errors.append(f"<tlLogic id='{tl_id}'> has no <phase> entries.")
            continue

        expected_len: int | None = None
        for idx, phase in enumerate(phases):
            dur = _parse_finite_float(phase.attrib.get("duration"), f"<tlLogic id='{tl_id}'> phase[{idx}] duration", errors)
            if dur is not None and dur <= 0:
                errors.append(f"<tlLogic id='{tl_id}'> phase[{idx}] duration must be > 0, got {dur}.")

            state = phase.attrib.get("state", "").strip()
            if not state:
                errors.append(f"<tlLogic id='{tl_id}'> phase[{idx}] missing 'state' string.")
                continue
            invalid_chars = set(state) - VALID_SIGNAL_CHARS
            if invalid_chars:
                errors.append(
                    f"<tlLogic id='{tl_id}'> phase[{idx}] has invalid signal chars {sorted(invalid_chars)}."
                )
            if expected_len is None:
                expected_len = len(state)
            elif len(state) != expected_len:
                errors.append(
                    f"<tlLogic id='{tl_id}'> phase[{idx}] state length {len(state)} != expected {expected_len}."
                )

        if expected_len is not None:
            tl_state_lengths[tl_id] = expected_len

    for tls_jid in tls_junction_ids:
        if tls_jid not in tl_state_lengths:
            errors.append(f"Traffic-light junction '{tls_jid}' has no matching <tlLogic> program.")

    # 4. Validate <connection> references and TLS linkIndex bounds
    for conn in root.findall("connection"):
        src = conn.attrib.get("from", "").strip()
        dst = conn.attrib.get("to", "").strip()
        if src and src not in edge_ids:
            errors.append(f"<connection> references unknown 'from' edge '{src}'.")
        if dst and dst not in edge_ids:
            errors.append(f"<connection> references unknown 'to' edge '{dst}'.")

        tl_ref = conn.attrib.get("tl", "").strip()
        if tl_ref:
            if tl_ref not in tl_state_lengths:
                errors.append(f"<connection> references unknown tlLogic '{tl_ref}'.")
            else:
                link_raw = conn.attrib.get("linkIndex")
                if link_raw is None:
                    errors.append(f"<connection> with tl='{tl_ref}' is missing 'linkIndex'.")
                else:
                    try:
                        link_idx = int(link_raw)
                    except ValueError:
                        errors.append(f"<connection> linkIndex '{link_raw}' is not an integer.")
                    else:
                        state_len = tl_state_lengths[tl_ref]
                        if not (0 <= link_idx < state_len):
                            errors.append(
                                f"<connection> linkIndex {link_idx} out of range [0, {state_len}) for tl='{tl_ref}'."
                            )

    return errors
