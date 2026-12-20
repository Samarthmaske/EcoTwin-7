"""Day 3 tests validating SUMO `.sumocfg` structure, step-length, output flags, and file paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.sumo_config_validator import discover_sumocfg_files, validate_sumocfg


@pytest.mark.sumo
@pytest.mark.unit
def test_all_repository_sumocfg_files_are_valid(project_root: Path) -> None:
    """Validate the canonical fixture and any teammate `.sumocfg` files present in the repo."""
    configs = discover_sumocfg_files(project_root)
    assert len(configs) >= 1, "Expected at least the QA fixture `.sumocfg` file."

    for config_path in configs:
        if config_path.name.startswith("invalid_"):
            continue
        errors = validate_sumocfg(config_path)
        assert errors == [], f"{config_path} failed validation: {errors}"


@pytest.mark.sumo
@pytest.mark.unit
def test_valid_sumocfg_supports_multiple_route_files(tmp_path: Path) -> None:
    """Verify comma-separated `<route-files>` entries resolve relative to the `.sumocfg` directory."""
    (tmp_path / "city.net.xml").write_text("<net/>", encoding="utf-8")
    (tmp_path / "cars.rou.xml").write_text("<routes/>", encoding="utf-8")
    (tmp_path / "buses.rou.xml").write_text("<routes/>", encoding="utf-8")

    cfg = tmp_path / "multi_route.sumocfg"
    cfg.write_text(
        """<configuration>
  <input>
    <net-file value="city.net.xml"/>
    <route-files value="cars.rou.xml, buses.rou.xml"/>
  </input>
  <time>
    <begin value="0"/>
    <end value="1800"/>
    <step-length value="0.5"/>
  </time>
  <output>
    <emission-output value="out/emissions.xml"/>
  </output>
</configuration>""",
        encoding="utf-8",
    )

    assert validate_sumocfg(cfg) == []


@pytest.mark.sumo
@pytest.mark.unit
def test_sumocfg_rejects_malformed_xml_and_missing_inputs(tmp_path: Path) -> None:
    """Ensure malformed XML and missing `<net-file>` / `<route-files>` are caught."""
    broken = tmp_path / "broken.sumocfg"
    broken.write_text("<configuration><input></configuration>", encoding="utf-8")
    broken_errors = validate_sumocfg(broken)
    assert any("Malformed XML" in err for err in broken_errors)

    missing_refs = tmp_path / "missing_refs.sumocfg"
    missing_refs.write_text(
        """<configuration>
  <input>
    <net-file value="nonexistent.net.xml"/>
  </input>
</configuration>""",
        encoding="utf-8",
    )
    ref_errors = validate_sumocfg(missing_refs)
    assert any("does not exist" in err for err in ref_errors)
    assert any("Missing required <route-files>" in err for err in ref_errors)


@pytest.mark.sumo
@pytest.mark.unit
@pytest.mark.parametrize(
    ("step_length", "end_time", "expected_fragment"),
    [
        ("0", "100", "<step-length> must be in (0.0, 1.0]"),
        ("-0.5", "100", "<step-length> must be in (0.0, 1.0]"),
        ("2.5", "100", "<step-length> must be in (0.0, 1.0]"),
        ("invalid", "100", "is not a valid number"),
        ("1.0", "0", "<end> (0.0) must be greater than <begin> (0.0)"),
    ],
)
def test_sumocfg_rejects_invalid_time_and_step_length(
    tmp_path: Path, step_length: str, end_time: str, expected_fragment: str
) -> None:
    """Ensure invalid `<step-length>` and `<end>`/`<begin>` ranges fail validation."""
    (tmp_path / "grid.net.xml").write_text("<net/>", encoding="utf-8")
    (tmp_path / "grid.rou.xml").write_text("<routes/>", encoding="utf-8")

    cfg = tmp_path / "bad_time.sumocfg"
    cfg.write_text(
        f"""<configuration>
  <input>
    <net-file value="grid.net.xml"/>
    <route-files value="grid.rou.xml"/>
  </input>
  <time>
    <begin value="0"/>
    <end value="{end_time}"/>
    <step-length value="{step_length}"/>
  </time>
</configuration>""",
        encoding="utf-8",
    )

    errors = validate_sumocfg(cfg)
    assert any(expected_fragment in err for err in errors), f"Expected '{expected_fragment}' in {errors}"


@pytest.mark.sumo
@pytest.mark.unit
def test_sumocfg_rejects_empty_output_and_invalid_report_flags(tmp_path: Path) -> None:
    """Ensure empty output targets and non-boolean report flags are flagged."""
    (tmp_path / "grid.net.xml").write_text("<net/>", encoding="utf-8")
    (tmp_path / "grid.rou.xml").write_text("<routes/>", encoding="utf-8")

    cfg = tmp_path / "bad_flags.sumocfg"
    cfg.write_text(
        """<configuration>
  <input>
    <net-file value="grid.net.xml"/>
    <route-files value="grid.rou.xml"/>
  </input>
  <output>
    <emission-output value="   "/>
  </output>
  <report>
    <no-step-log value="maybe"/>
  </report>
</configuration>""",
        encoding="utf-8",
    )

    errors = validate_sumocfg(cfg)
    assert any("<emission-output>" in err for err in errors)
    assert any("<no-step-log>" in err for err in errors)
