"""Read the installed SUMO setup and simulation configuration."""

import os
import shutil
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[2]
SUMO_CONFIG_PATH = BACKEND_DIR / "sumo_files" / "grid.sumocfg"


@lru_cache(maxsize=1)
def get_external_edge_ids() -> tuple[str, ...]:
    """Read the configured SUMO network's external edge IDs without starting SUMO."""
    try:
        config_root = ET.parse(SUMO_CONFIG_PATH).getroot()
        input_section = config_root.find("input")
        network_element = input_section.find("net-file") if input_section is not None else None
        network_value = network_element.get("value") if network_element is not None else None
        if not network_value:
            return ()
        network_path = SUMO_CONFIG_PATH.parent / network_value
        network_root = ET.parse(network_path).getroot()
    except (ET.ParseError, OSError):
        return ()

    return tuple(sorted(
        edge_id
        for edge in network_root.findall("edge")
        if edge.get("function") != "internal"
        and (edge_id := edge.get("id"))
        and not edge_id.startswith(":")
    ))


def _find_sumo_executable() -> str | None:
    """Find SUMO through PATH or the standard SUMO_HOME/bin location."""
    executable = shutil.which("sumo")
    if executable:
        return executable

    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        candidate = Path(sumo_home) / "bin" / ("sumo.exe" if os.name == "nt" else "sumo")
        if candidate.is_file():
            return str(candidate)

    return None


def get_simulation_config_status() -> dict[str, Any]:
    """Return file availability, SUMO availability, and configured time bounds."""
    config_exists = SUMO_CONFIG_PATH.is_file()
    network_exists = False
    route_exists = False
    simulation_begin: float | None = None
    simulation_end: float | None = None
    config_error: str | None = None

    if config_exists:
        try:
            root = ET.parse(SUMO_CONFIG_PATH).getroot()
            config_dir = SUMO_CONFIG_PATH.parent

            input_section = root.find("input")
            if input_section is not None:
                network_element = input_section.find("net-file")
                route_element = input_section.find("route-files")
                if network_element is not None and network_element.get("value"):
                    network_exists = (config_dir / network_element.get("value", "")).is_file()
                if route_element is not None and route_element.get("value"):
                    route_paths = [value.strip() for value in route_element.get("value", "").split(",")]
                    route_exists = bool(route_paths) and all(
                        value and (config_dir / value).is_file() for value in route_paths
                    )

            time_section = root.find("time")
            if time_section is not None:
                begin_element = time_section.find("begin")
                end_element = time_section.find("end")
                if begin_element is not None and begin_element.get("value") is not None:
                    simulation_begin = float(begin_element.get("value", ""))
                if end_element is not None and end_element.get("value") is not None:
                    simulation_end = float(end_element.get("value", ""))
        except (ET.ParseError, OSError, ValueError) as error:
            config_error = str(error)

    sumo_available = _find_sumo_executable() is not None
    ready_to_run = (
        config_exists
        and network_exists
        and route_exists
        and sumo_available
        and simulation_begin is not None
        and simulation_end is not None
        and config_error is None
    )

    result: dict[str, Any] = {
        "sumo_available": sumo_available,
        "config_file_exists": config_exists,
        "network_file_exists": network_exists,
        "route_file_exists": route_exists,
        "simulation_begin": simulation_begin,
        "simulation_end": simulation_end,
        "ready_to_run": ready_to_run,
    }
    if config_error:
        result["config_error"] = config_error

    return result
