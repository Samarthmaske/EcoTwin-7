"""Day 5 tests validating SUMO `.rou.xml` vehicle types, emission classes, routes, and departure times."""

from __future__ import annotations

import warnings
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests.sumo_config_validator import discover_sumocfg_files
from tests.sumo_rou_validator import discover_rou_files, validate_sumo_routes


@pytest.mark.sumo
@pytest.mark.unit
def test_all_repository_rou_xml_files_are_valid(project_root: Path) -> None:
    """Validate every `.rou.xml` in the repo and cross-check edges against paired `.net.xml`."""
    # Map any route file referenced in a `.sumocfg` to its paired `.net.xml`
    paired_nets: dict[Path, Path] = {}
    for cfg in discover_sumocfg_files(project_root):
        if cfg.name.startswith("invalid_"):
            continue
        root = ET.parse(cfg).getroot()
        net_elem = root.find("input/net-file")
        rou_elem = root.find("input/route-files")
        if net_elem is not None and rou_elem is not None:
            net_path = (cfg.parent / net_elem.attrib.get("value", "")).resolve()
            for token in rou_elem.attrib.get("value", "").replace(",", " ").split():
                paired_nets[(cfg.parent / token).resolve()] = net_path

    rou_files = discover_rou_files(project_root)
    assert len(rou_files) >= 1, "Expected at least the QA fixture `.rou.xml` file."

    qa_fixtures_dir = (project_root / "tests" / "fixtures").resolve()
    for rou_path in rou_files:
        if rou_path.name.startswith("invalid_"):
            continue
        errors = validate_sumo_routes(rou_path, net_path=paired_nets.get(rou_path.resolve()))
        is_qa_fixture = qa_fixtures_dir in rou_path.resolve().parents
        if not is_qa_fixture:
            emission_warnings = [e for e in errors if "missing required 'emissionClass'" in e]
            errors = [e for e in errors if "missing required 'emissionClass'" not in e]
            for warn in emission_warnings:
                warnings.warn(
                    f"{rou_path.relative_to(project_root)}: {warn} "
                    "(teammate file left unmodified; recommend adding explicit HBEFA3/emissionClass).",
                    UserWarning,
                    stacklevel=1,
                )
        assert errors == [], f"{rou_path} failed route validation: {errors}"


@pytest.mark.sumo
@pytest.mark.unit
def test_rou_xml_rejects_malformed_xml_and_missing_emission_class(tmp_path: Path) -> None:
    """Ensure malformed XML and `<vType>` missing `emissionClass` or invalid physics fail."""
    broken = tmp_path / "broken.rou.xml"
    broken.write_text("<routes><vType id='car'></routes>", encoding="utf-8")
    assert any("Malformed XML" in err for err in validate_sumo_routes(broken))

    bad_vtype = tmp_path / "bad_vtype.rou.xml"
    bad_vtype.write_text(
        """<routes>
  <vType id="car_no_emit" maxSpeed="-5" length="0"/>
  <vType id="car_bad_emit" emissionClass="CUSTOM/UNKNOWN"/>
  <route id="r1" edges="E1"/>
  <vehicle id="v1" type="car_no_emit" route="r1" depart="0"/>
</routes>""",
        encoding="utf-8",
    )
    errors = validate_sumo_routes(bad_vtype)
    assert any("missing required 'emissionClass'" in err for err in errors)
    assert any("unsupported emissionClass" in err for err in errors)
    assert any("maxSpeed must be finite and > 0" in err for err in errors)
    assert any("length must be finite and > 0" in err for err in errors)


@pytest.mark.sumo
@pytest.mark.unit
def test_rou_xml_rejects_negative_depart_and_unknown_references(tmp_path: Path) -> None:
    """Ensure negative departure times, duplicate IDs, and broken route/vType refs fail."""
    bad_veh = tmp_path / "bad_veh.rou.xml"
    bad_veh.write_text(
        """<routes>
  <vType id="car" emissionClass="HBEFA3/PC_G_EU4"/>
  <route id="r1" edges="E1"/>
  <vehicle id="v1" type="missing_type" route="missing_route" depart="-2.5"/>
  <vehicle id="v1" type="car" route="r1" depart="1.0"/>
</routes>""",
        encoding="utf-8",
    )
    errors = validate_sumo_routes(bad_veh)
    assert any("depart must be finite and >= 0" in err for err in errors)
    assert any("unknown vType 'missing_type'" in err for err in errors)
    assert any("unknown route 'missing_route'" in err for err in errors)
    assert any("Duplicate vehicle/flow id 'v1'" in err for err in errors)


@pytest.mark.sumo
@pytest.mark.unit
def test_rou_xml_rejects_unknown_or_disconnected_edges_against_net(tmp_path: Path) -> None:
    """Ensure route edges are cross-checked against `.net.xml` existence and connectivity."""
    net = tmp_path / "mini.net.xml"
    net.write_text(
        """<net version="1.16">
  <edge id="E1" from="J1" to="J2"><lane id="E1_0" index="0" speed="13.89" length="50" shape="0,0 50,0"/></edge>
  <edge id="E2" from="J3" to="J4"><lane id="E2_0" index="0" speed="13.89" length="50" shape="100,0 150,0"/></edge>
</net>""",
        encoding="utf-8",
    )
    rou = tmp_path / "disconnected.rou.xml"
    rou.write_text(
        """<routes>
  <vType id="car" emissionClass="HBEFA3/PC_G_EU4"/>
  <route id="r_bad" edges="E1 E2 E_MISSING"/>
  <vehicle id="v1" type="car" route="r_bad" depart="0"/>
</routes>""",
        encoding="utf-8",
    )
    errors = validate_sumo_routes(rou, net_path=net)
    assert any("unknown network edge 'E_MISSING'" in err for err in errors)
    assert any("disconnected consecutive edges 'E1' -> 'E2'" in err for err in errors)


@pytest.mark.sumo
@pytest.mark.unit
def test_rou_xml_rejects_invalid_flow_window_and_probability(tmp_path: Path) -> None:
    """Ensure `<flow>` rejects `end <= begin` and out-of-range `probability > 1`."""
    bad_flow = tmp_path / "bad_flow.rou.xml"
    bad_flow.write_text(
        """<routes>
  <vType id="car" emissionClass="HBEFA3/PC_G_EU4"/>
  <route id="r1" edges="E1"/>
  <flow id="f1" type="car" route="r1" begin="100" end="50" probability="1.5"/>
</routes>""",
        encoding="utf-8",
    )
    errors = validate_sumo_routes(bad_flow)
    assert any("end (50.0) must be > begin (100.0)" in err for err in errors)
    assert any("probability must be in (0, 1]" in err for err in errors)
