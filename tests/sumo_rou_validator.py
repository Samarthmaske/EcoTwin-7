"""Validation helpers for SUMO `.rou.xml` vehicle types, emission classes, routes, and flows."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
VALID_EMISSION_PREFIXES = (
    "HBEFA3/",
    "HBEFA4/",
    "PHEMlight/",
    "PHEMlight5/",
    "Zero/",
    "Energy/",
    "MMPEVEM/",
)
SPECIAL_DEPART_TOKENS = {"triggered", "containerTriggered", "split", "now"}


def discover_rou_files(repo_root: Path) -> list[Path]:
    """Return all `.rou.xml` files in the repository, skipping ignored directories."""
    results: list[Path] = []
    for path in sorted(repo_root.rglob("*.rou.xml")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        results.append(path)
    return results


def _load_net_topology(net_path: Path) -> tuple[set[str], set[tuple[str, str]], dict[str, tuple[str, str]]]:
    """Extract edge IDs, explicit connections, and (from, to) junction pairs from `.net.xml`."""
    tree = ET.parse(net_path)
    root = tree.getroot()
    edge_endpoints: dict[str, tuple[str, str]] = {}
    for edge in root.findall("edge"):
        eid = edge.attrib.get("id", "").strip()
        if eid and edge.attrib.get("function") != "internal" and not eid.startswith(":"):
            edge_endpoints[eid] = (edge.attrib.get("from", ""), edge.attrib.get("to", ""))

    connections: set[tuple[str, str]] = set()
    for conn in root.findall("connection"):
        src = conn.attrib.get("from", "").strip()
        dst = conn.attrib.get("to", "").strip()
        if src and dst:
            connections.add((src, dst))

    return set(edge_endpoints.keys()), connections, edge_endpoints


def _parse_positive_float(raw: str | None, context: str, errors: list[str]) -> float | None:
    """Validate an optional attribute is a finite strictly-positive float when present."""
    if raw is None:
        return None
    try:
        val = float(raw)
    except ValueError:
        errors.append(f"{context} must be numeric, got '{raw}'.")
        return None
    if not math.isfinite(val) or val <= 0.0:
        errors.append(f"{context} must be finite and > 0, got {val}.")
        return None
    return val


def _parse_non_negative_float(raw: str | None, context: str, errors: list[str]) -> float | None:
    """Validate an attribute is a finite float >= 0."""
    if raw is None or not raw.strip():
        errors.append(f"Missing required numeric attribute for {context}.")
        return None
    try:
        val = float(raw)
    except ValueError:
        errors.append(f"{context} must be numeric, got '{raw}'.")
        return None
    if not math.isfinite(val) or val < 0.0:
        errors.append(f"{context} must be finite and >= 0, got {val}.")
        return None
    return val


def _validate_edge_sequence(
    edges: list[str],
    context: str,
    net_edges: set[str] | None,
    net_conns: set[tuple[str, str]] | None,
    edge_endpoints: dict[str, tuple[str, str]] | None,
    errors: list[str],
) -> None:
    """Verify route edge IDs exist and consecutive edges connect cleanly in the network."""
    if not edges:
        errors.append(f"{context} defines an empty edge list.")
        return

    if net_edges is None:
        return

    for eid in edges:
        if eid not in net_edges:
            errors.append(f"{context} references unknown network edge '{eid}'.")

    for src, dst in zip(edges, edges[1:]):
        if src in net_edges and dst in net_edges:
            connected_explicit = net_conns is not None and (src, dst) in net_conns
            connected_junction = (
                edge_endpoints is not None
                and edge_endpoints[src][1] == edge_endpoints[dst][0]
                and edge_endpoints[src][1] != ""
            )
            if not (connected_explicit or connected_junction):
                errors.append(f"{context} has disconnected consecutive edges '{src}' -> '{dst}'.")


def validate_sumo_routes(rou_path: Path, net_path: Path | None = None) -> list[str]:
    """Validate a SUMO `.rou.xml` file (and optionally cross-check against a `.net.xml`)."""
    if not rou_path.is_file():
        return [f"SUMO route file does not exist: {rou_path}"]

    try:
        tree = ET.parse(rou_path)
    except ET.ParseError as exc:
        return [f"Malformed XML in '{rou_path.name}': {exc}"]

    root = tree.getroot()
    if root.tag != "routes":
        return [f"Expected root tag <routes>, found <{root.tag}>."]

    errors: list[str] = []
    net_edges: set[str] | None = None
    net_conns: set[tuple[str, str]] | None = None
    edge_endpoints: dict[str, tuple[str, str]] | None = None

    if net_path is not None:
        if not net_path.is_file():
            errors.append(f"Paired .net.xml file does not exist: {net_path}")
        else:
            net_edges, net_conns, edge_endpoints = _load_net_topology(net_path)

    # 1. Validate <vType> definitions and emission classes
    vtype_ids: set[str] = set()
    vtypes = root.findall("vType")
    if not vtypes:
        errors.append("Route file must define at least one <vType>.")

    for vt in vtypes:
        vtid = vt.attrib.get("id", "").strip()
        if not vtid:
            errors.append("Found <vType> missing 'id'.")
            continue
        if vtid in vtype_ids:
            errors.append(f"Duplicate <vType> id '{vtid}'.")
        vtype_ids.add(vtid)

        emission_class = vt.attrib.get("emissionClass", "").strip()
        if not emission_class:
            errors.append(f"<vType id='{vtid}'> is missing required 'emissionClass' for CO2 tracking.")
        elif not emission_class.startswith(VALID_EMISSION_PREFIXES):
            errors.append(
                f"<vType id='{vtid}'> has unsupported emissionClass '{emission_class}' "
                f"(expected prefix in {VALID_EMISSION_PREFIXES})."
            )

        for attr in ("accel", "decel", "length", "maxSpeed"):
            _parse_positive_float(vt.attrib.get(attr), f"<vType id='{vtid}'> {attr}", errors)

    # 2. Validate standalone <route> definitions
    route_ids: set[str] = set()
    for route in root.findall("route"):
        rid = route.attrib.get("id", "").strip()
        if not rid:
            errors.append("Found top-level <route> missing 'id'.")
            continue
        if rid in route_ids:
            errors.append(f"Duplicate <route> id '{rid}'.")
        route_ids.add(rid)

        edges = route.attrib.get("edges", "").split()
        _validate_edge_sequence(
            edges, f"<route id='{rid}'>", net_edges, net_conns, edge_endpoints, errors
        )

    # 3. Validate <vehicle> entries
    demand_ids: set[str] = set()
    vehicles = root.findall("vehicle")
    flows = root.findall("flow")
    if not vehicles and not flows:
        errors.append("Route file must define at least one <vehicle> or <flow>.")

    for veh in vehicles:
        vid = veh.attrib.get("id", "").strip()
        if not vid:
            errors.append("Found <vehicle> missing 'id'.")
            continue
        if vid in demand_ids:
            errors.append(f"Duplicate vehicle/flow id '{vid}'.")
        demand_ids.add(vid)

        depart_raw = veh.attrib.get("depart", "").strip()
        if depart_raw not in SPECIAL_DEPART_TOKENS:
            _parse_non_negative_float(depart_raw, f"<vehicle id='{vid}'> depart", errors)

        vtype_ref = veh.attrib.get("type", "").strip()
        if vtype_ref and vtype_ref not in vtype_ids:
            errors.append(f"<vehicle id='{vid}'> references unknown vType '{vtype_ref}'.")

        route_ref = veh.attrib.get("route", "").strip()
        inline_route = veh.find("route")
        if route_ref:
            if route_ref not in route_ids:
                errors.append(f"<vehicle id='{vid}'> references unknown route '{route_ref}'.")
        elif inline_route is not None:
            edges = inline_route.attrib.get("edges", "").split()
            _validate_edge_sequence(
                edges, f"<vehicle id='{vid}'> inline <route>", net_edges, net_conns, edge_endpoints, errors
            )
        else:
            errors.append(f"<vehicle id='{vid}'> must specify a 'route' attribute or inline <route>.")

    # 4. Validate <flow> entries
    for flow in flows:
        fid = flow.attrib.get("id", "").strip()
        if not fid:
            errors.append("Found <flow> missing 'id'.")
            continue
        if fid in demand_ids:
            errors.append(f"Duplicate vehicle/flow id '{fid}'.")
        demand_ids.add(fid)

        begin_val = _parse_non_negative_float(flow.attrib.get("begin"), f"<flow id='{fid}'> begin", errors)
        end_raw = flow.attrib.get("end")
        if end_raw is not None:
            end_val = _parse_non_negative_float(end_raw, f"<flow id='{fid}'> end", errors)
            if begin_val is not None and end_val is not None and end_val <= begin_val:
                errors.append(f"<flow id='{fid}'> end ({end_val}) must be > begin ({begin_val}).")

        vtype_ref = flow.attrib.get("type", "").strip()
        if vtype_ref and vtype_ref not in vtype_ids:
            errors.append(f"<flow id='{fid}'> references unknown vType '{vtype_ref}'.")

        route_ref = flow.attrib.get("route", "").strip()
        from_edge = flow.attrib.get("from", "").strip()
        to_edge = flow.attrib.get("to", "").strip()
        if route_ref:
            if route_ref not in route_ids:
                errors.append(f"<flow id='{fid}'> references unknown route '{route_ref}'.")
        elif from_edge and to_edge:
            if net_edges is not None:
                if from_edge not in net_edges:
                    errors.append(f"<flow id='{fid}'> references unknown 'from' edge '{from_edge}'.")
                if to_edge not in net_edges:
                    errors.append(f"<flow id='{fid}'> references unknown 'to' edge '{to_edge}'.")
        else:
            errors.append(f"<flow id='{fid}'> must define either 'route' or both 'from' and 'to' edges.")

        rate_attrs = ("vehsPerHour", "period", "probability", "number")
        present_rates = [attr for attr in rate_attrs if attr in flow.attrib]
        if not present_rates:
            errors.append(f"<flow id='{fid}'> missing traffic rate attribute ({rate_attrs}).")
        for attr in present_rates:
            val = _parse_positive_float(flow.attrib.get(attr), f"<flow id='{fid}'> {attr}", errors)
            if attr == "probability" and val is not None and val > 1.0:
                errors.append(f"<flow id='{fid}'> probability must be in (0, 1], got {val}.")

    return errors
