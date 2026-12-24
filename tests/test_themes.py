from chronomap.themes import THEMES, get_theme


def test_three_museum_themes_exist() -> None:
    assert set(THEMES) == {"parchment", "nautical", "satellite-dark"}
    parchment = get_theme("parchment")
    nautical = get_theme("nautical")
    dark = get_theme("satellite-dark")
    assert parchment.hatch and parchment.parchment
    assert nautical.rhumb and nautical.bathymetry
    assert dark.glow_routes and dark.relief
    assert parchment.land != nautical.land != dark.land
