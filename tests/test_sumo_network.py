"""Day 4 tests validating SUMO `.net.xml` edges, junctions, TLS logic, and coordinate bounds."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.sumo_net_validator import discover_net_files, validate_sumo_net


@pytest.mark.sumo
@pytest.mark.unit
def test_all_repository_net_xml_files_are_valid(project_root: Path) -> None:
    """Validate the canonical fixture `.net.xml` and any teammate network files in the repo."""
    net_files = discover_net_files(project_root)
    assert len(net_files) >= 1, "Expected at least the QA fixture `.net.xml` file."

    for net_path in net_files:
        if net_path.name.startswith("invalid_"):
            continue
        errors = validate_sumo_net(net_path)
        assert errors == [], f"{net_path} failed network validation: {errors}"


@pytest.mark.sumo
@pytest.mark.unit
def test_net_xml_rejects_malformed_xml_and_wrong_root(tmp_path: Path) -> None:
    """Ensure malformed `.net.xml` files and non-`<net>` root tags fail cleanly."""
    malformed = tmp_path / "broken.net.xml"
    malformed.write_text("<net><edge id='E1'></net>", encoding="utf-8")
    assert any("Malformed XML" in err for err in validate_sumo_net(malformed))

    wrong_root = tmp_path / "wrong.net.xml"
    wrong_root.write_text("<routes/>", encoding="utf-8")
    assert any("Expected root tag <net>" in err for err in validate_sumo_net(wrong_root))


@pytest.mark.sumo
@pytest.mark.unit
def test_net_xml_rejects_out_of_bounds_coordinates(tmp_path: Path) -> None:
    """Ensure out-of-range WGS84 coordinates in `<location origBoundary>` are flagged."""
    bad_net = tmp_path / "bad_coords.net.xml"
    bad_net.write_text(
        """<net version="1.16">
  <location netOffset="0,0" convBoundary="0,0,100,100" origBoundary="200.0,16.9,205.0,95.0" projParameter="+proj=utm"/>
  <edge id="E1" from="J1" to="J2">
    <lane id="E1_0" index="0" speed="13.89" length="100.0" shape="0,0 100,0"/>
  </edge>
  <tlLogic id="J2" type="static" programID="0" offset="0">
    <phase duration="30" state="G"/>
  </tlLogic>
  <junction id="J1" type="dead_end" x="0" y="0" incLanes=""/>
  <junction id="J2" type="traffic_light" x="100" y="0" incLanes="E1_0"/>
</net>""",
        encoding="utf-8",
    )
    errors = validate_sumo_net(bad_net)
    assert any("longitude out of [-180, 180]" in err for err in errors)
    assert any("latitude out of [-90, 90]" in err for err in errors)


@pytest.mark.sumo
@pytest.mark.unit
def test_net_xml_rejects_broken_junctions_and_invalid_lane_physics(tmp_path: Path) -> None:
    """Ensure edges with unknown junctions and non-positive lane speed/length are rejected."""
    bad_net = tmp_path / "bad_topology.net.xml"
    bad_net.write_text(
        """<net version="1.16">
  <location netOffset="0,0" convBoundary="0,0,100,100" origBoundary="82.24,16.98,82.25,16.99" projParameter="!"/>
  <edge id="E1" from="J1" to="J_MISSING">
    <lane id="E1_0" index="0" speed="0" length="-5.0" shape="0,0 100,0"/>
  </edge>
  <tlLogic id="J1" type="static" programID="0" offset="0">
    <phase duration="30" state="G"/>
  </tlLogic>
  <junction id="J1" type="traffic_light" x="0" y="0" incLanes="UNKNOWN_LANE_0"/>
</net>""",
        encoding="utf-8",
    )
    errors = validate_sumo_net(bad_net)
    assert any("unknown 'to' junction 'J_MISSING'" in err for err in errors)
    assert any("speed must be > 0" in err for err in errors)
    assert any("length must be > 0" in err for err in errors)
    assert any("unknown lane 'UNKNOWN_LANE_0'" in err for err in errors)


@pytest.mark.sumo
@pytest.mark.unit
def test_net_xml_rejects_invalid_tllogic_phases_and_connection_links(tmp_path: Path) -> None:
    """Ensure mismatched TLS phase state lengths, invalid chars, and bad linkIndex values fail."""
    bad_net = tmp_path / "bad_tls.net.xml"
    bad_net.write_text(
        """<net version="1.16">
  <location netOffset="0,0" convBoundary="0,0,200,100" origBoundary="82.24,16.98,82.25,16.99" projParameter="!"/>
  <edge id="E1" from="J1" to="J2">
    <lane id="E1_0" index="0" speed="13.89" length="95" shape="0,0 95,0"/>
  </edge>
  <edge id="E2" from="J2" to="J3">
    <lane id="E2_0" index="0" speed="13.89" length="95" shape="105,0 200,0"/>
  </edge>
  <tlLogic id="J2" type="static" programID="0" offset="0">
    <phase duration="0" state="GX"/>
    <phase duration="10" state="GrG"/>
  </tlLogic>
  <junction id="J1" type="dead_end" x="0" y="0" incLanes=""/>
  <junction id="J2" type="traffic_light" x="100" y="0" incLanes="E1_0"/>
  <junction id="J3" type="dead_end" x="200" y="0" incLanes="E2_0"/>
  <connection from="E1" to="E2" fromLane="0" toLane="0" tl="J2" linkIndex="4" state="O"/>
</net>""",
        encoding="utf-8",
    )
    errors = validate_sumo_net(bad_net)
    assert any("duration must be > 0" in err for err in errors)
    assert any("invalid signal chars" in err for err in errors)
    assert any("state length 3 != expected 2" in err for err in errors)
    assert any("linkIndex 4 out of range [0, 2)" in err for err in errors)
