from pathlib import Path

from chronomap.importers import load_geojson, load_gpx, load_kml
from chronomap.scenario import load_scenario

FIXTURES = Path(__file__).parent / "fixtures"


def test_geojson_imports_route_polygon_and_place() -> None:
    imported = load_geojson(FIXTURES / "sample.geojson", start_year=-264, end_year=117)
    assert imported.routes and imported.routes[0].name == "Imported Coast"
    assert len(imported.routes[0].waypoints) == 3
    assert imported.territories and imported.territories[0].name == "Imported Isle"
    assert imported.places and imported.places[0].name == "Ostia"


def test_gpx_imports_track_and_waypoint() -> None:
    imported = load_gpx(FIXTURES / "sample.gpx", start_year=100, end_year=200)
    assert imported.routes[0].name == "Appian Way"
    assert imported.places[0].name == "Roma"
    assert imported.routes[0].waypoints[0].year == 100
    assert imported.routes[0].waypoints[-1].year == 200


def test_kml_imports_linestring_polygon_and_point() -> None:
    imported = load_kml(FIXTURES / "sample.kml", start_year=1, end_year=2)
    assert any(route.name == "Via Appia" for route in imported.routes)
    assert any(territory.name == "Latium" for territory in imported.territories)
    assert any(place.name == "Roma" for place in imported.places)


def test_yaml_scenario_can_import_geojson(tmp_path: Path) -> None:
    geo = tmp_path / "track.geojson"
    geo.write_text((FIXTURES / "sample.geojson").read_text(encoding="utf-8"), encoding="utf-8")
    scenario_path = tmp_path / "scene.yaml"
    scenario_path.write_text(
        "\n".join(
            [
                "title: Import Test",
                "theme: parchment",
                "timeline: {start_year: -10, end_year: 10}",
                "geojson: track.geojson",
            ]
        ),
        encoding="utf-8",
    )
    scenario = load_scenario(scenario_path)
    assert scenario.routes
    assert scenario.places
    assert scenario.territories
