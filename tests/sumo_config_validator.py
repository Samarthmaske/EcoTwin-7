"""Validation helpers for SUMO `.sumocfg` simulation configuration files."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
VALID_NET_SUFFIXES = (".net.xml", ".net.xml.gz")
VALID_ROUTE_SUFFIXES = (".rou.xml", ".rou.xml.gz", ".rou.alt.xml", ".trips.xml")
SUMO_BOOL_VALUES = {"true", "false", "1", "0", "yes", "no"}


def discover_sumocfg_files(repo_root: Path) -> list[Path]:
    """Return all `.sumocfg` files in the repository, skipping ignored directories."""
    results: list[Path] = []
    for path in sorted(repo_root.rglob("*.sumocfg")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        results.append(path)
    return results


def _split_sumo_file_list(raw_value: str) -> list[str]:
    """Split comma- or whitespace-separated SUMO file paths into clean tokens."""
    return [token.strip() for token in re.split(r"[,\s]+", raw_value.strip()) if token.strip()]


def _parse_float_attr(element: ET.Element | None, name: str, errors: list[str]) -> float | None:
    """Parse a finite numeric `value` attribute from a SUMO XML element."""
    if element is None:
        return None
    raw = element.attrib.get("value", "").strip()
    if not raw:
        errors.append(f"<{name}> element is missing a non-empty 'value' attribute.")
        return None
    try:
        parsed = float(raw)
    except ValueError:
        errors.append(f"<{name}> value '{raw}' is not a valid number.")
        return None
    if not math.isfinite(parsed):
        errors.append(f"<{name}> value '{raw}' must be finite.")
        return None
    return parsed


def _validate_file_refs(
    section: ET.Element,
    tag_name: str,
    config_dir: Path,
    valid_suffixes: tuple[str, ...],
    required: bool,
    errors: list[str],
) -> None:
    """Validate that a SUMO `<input>` file reference tag exists and resolves on disk."""
    elem = section.find(tag_name)
    if elem is None:
        if required:
            errors.append(f"Missing required <{tag_name}> inside <input>.")
        return

    raw_value = elem.attrib.get("value", "").strip()
    if not raw_value:
        errors.append(f"<{tag_name}> 'value' attribute cannot be empty.")
        return

    for ref in _split_sumo_file_list(raw_value):
        if valid_suffixes and not ref.endswith(valid_suffixes):
            errors.append(
                f"<{tag_name}> reference '{ref}' does not end with expected suffix {valid_suffixes}."
            )
        resolved = (config_dir / ref).resolve()
        if not resolved.is_file():
            errors.append(f"<{tag_name}> referenced file does not exist: '{ref}' (resolved: {resolved}).")


def validate_sumocfg(config_path: Path) -> list[str]:
    """Validate a SUMO `.sumocfg` file and return a list of human-readable error strings."""
    errors: list[str] = []
    if not config_path.is_file():
        return [f"SUMO config file does not exist: {config_path}"]

    try:
        tree = ET.parse(config_path)
    except ET.ParseError as exc:
        return [f"Malformed XML in '{config_path.name}': {exc}"]

    root = tree.getroot()
    if root.tag != "configuration":
        errors.append(f"Expected root tag <configuration>, found <{root.tag}>.")

    config_dir = config_path.parent

    # 1. Validate <input> files and relative path resolution
    input_section = root.find("input")
    if input_section is None:
        errors.append("Missing required <input> section.")
    else:
        _validate_file_refs(
            input_section, "net-file", config_dir, VALID_NET_SUFFIXES, required=True, errors=errors
        )
        _validate_file_refs(
            input_section, "route-files", config_dir, VALID_ROUTE_SUFFIXES, required=True, errors=errors
        )
        _validate_file_refs(
            input_section, "additional-files", config_dir, (), required=False, errors=errors
        )

    # 2. Validate <time> bounds and step-length
    time_section = root.find("time")
    if time_section is not None:
        begin_val = _parse_float_attr(time_section.find("begin"), "begin", errors)
        end_val = _parse_float_attr(time_section.find("end"), "end", errors)
        step_val = _parse_float_attr(time_section.find("step-length"), "step-length", errors)

        if begin_val is not None and begin_val < 0:
            errors.append(f"<begin> must be >= 0, got {begin_val}.")
        if begin_val is not None and end_val is not None and end_val <= begin_val:
            errors.append(f"<end> ({end_val}) must be greater than <begin> ({begin_val}).")
        if step_val is not None and not (0.0 < step_val <= 1.0):
            errors.append(f"<step-length> must be in (0.0, 1.0], got {step_val}.")

    # 3. Validate <output> and <report> flags
    output_section = root.find("output")
    if output_section is not None:
        for out_tag in ("emission-output", "tripinfo-output", "fcd-output"):
            out_elem = output_section.find(out_tag)
            if out_elem is not None and not out_elem.attrib.get("value", "").strip():
                errors.append(f"<{out_tag}> 'value' attribute cannot be empty when declared.")

    report_section = root.find("report")
    if report_section is not None:
        for bool_tag in ("no-step-log", "duration-log.disable", "verbose"):
            flag_elem = report_section.find(bool_tag)
            if flag_elem is not None:
                val = flag_elem.attrib.get("value", "").strip().lower()
                if val not in SUMO_BOOL_VALUES:
                    errors.append(f"<{bool_tag}> must be a SUMO boolean ({sorted(SUMO_BOOL_VALUES)}), got '{val}'.")

    return errors
