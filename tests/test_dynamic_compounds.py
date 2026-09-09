"""Unit tests for dynamic German compound noun resolution in Bring! sync."""
import pytest
from custom_components.alexa_bring.nlu_parser import NLUParsingEngine
from custom_components.alexa_bring.const import normalize_bring_icon_id

@pytest.fixture
def nlu():
    return NLUParsingEngine()

@pytest.fixture
def catalog_sections():
    # Realistic subset of Bring! catalog sections
    return {
        "brezeln": ["Brezeln", "Snacks & Süsswaren"],
        "brezel": ["Brezeln", "Snacks & Süsswaren"],
        "rindsgeschnetzeltes": ["Rindsgeschnetzeltes", "Fleisch & Fisch"],
        "aufschnitt": ["Aufschnitt", "Fleisch & Fisch"],
        "wurst": ["Wurst", "Fleisch & Fisch"],
        "fleisch": ["Fleisch", "Fleisch & Fisch"],
        "kekse": ["Kekse", "Snacks & Süsswaren"],
        "tomatensauce": ["Tomatensauce", "Zutaten & Gewürze"],
        "bratensauce": ["Bratensauce", "Zutaten & Gewürze"],
        "pasta sauce": ["Pasta Sauce", "Zutaten & Gewürze"],
        "pastasauce": ["Pasta Sauce", "Zutaten & Gewürze"],
        "salatsauce": ["Salatsauce", "Zutaten & Gewürze"],
        "suppe": ["Suppe", "Fertig- & Tiefkühlprodukte"],
        "nudeln": ["Nudeln", "Getreideprodukte"],
        "mehl": ["Mehl", "Getreideprodukte"],
        "toast": ["Toast", "Brot & Gebäck"],
        "joghurt": ["Joghurt", "Milch & Käse"],
        "äpfel": ["Äpfel", "Früchte & Gemüse"],
        "apfel": ["Äpfel", "Früchte & Gemüse"],
        "pommes chips": ["Pommes Chips", "Snacks & Süsswaren"],
        "chips": ["Pommes Chips", "Snacks & Süsswaren"],
    }

def test_brezel_compounds(nlu, catalog_sections):
    """Test that pretzel compounds resolve to Brezeln and NOT to Backmischung/Zutaten."""
    for item in ["Salzbrezeln", "Laugenbrezeln", "Käsebrezeln", "Minibrezeln"]:
        icon, sec = nlu.resolve_icon_and_section(item, catalog_sections)
        assert icon == "Brezeln", f"{item} should resolve to Brezeln icon, got {icon}"
        assert sec == "Snacks & Süsswaren", f"{item} should be in Snacks & Süsswaren, got {sec}"

def test_geschnetzeltes_compounds(nlu, catalog_sections):
    """Test that sliced meat compounds resolve to Rindsgeschnetzeltes (sliced meat) and NOT to whole chicken."""
    for item in ["Hähnchengeschnetzeltes", "Putengeschnetzeltes", "Schweinegeschnetzeltes", "Rindergeschnetzeltes"]:
        icon, sec = nlu.resolve_icon_and_section(item, catalog_sections)
        assert icon == "Rindsgeschnetzeltes", f"{item} should resolve to Rindsgeschnetzeltes, got {icon}"
        assert sec == "Fleisch & Fisch", f"{item} should be in Fleisch & Fisch, got {sec}"

def test_aufschnitt_compounds(nlu, catalog_sections):
    """Test that sliced cold cuts resolve to Aufschnitt and NOT to whole sausage (Wurst)."""
    for item in ["Wurstaufschnitt", "Putenaufschnitt", "Käseaufschnitt", "Schinkenaufschnitt"]:
        icon, sec = nlu.resolve_icon_and_section(item, catalog_sections)
        assert icon == "Aufschnitt", f"{item} should resolve to Aufschnitt, got {icon}"
        assert sec == "Fleisch & Fisch", f"{item} should be in Fleisch & Fisch, got {sec}"

def test_sauce_and_sosse_resolution(nlu, catalog_sections):
    """Test that sauces resolve to valid Bring! CDN icons and never to broken 404 'Sauce'."""
    cases = {
        "Tomatensoße": "Tomatensauce",
        "Tomatensosse": "Tomatensauce",
        "Tomatensauce": "Tomatensauce",
        "Bratensoße": "Bratensauce",
        "Bratensauce": "Bratensauce",
        "Kräutersoße": "Pasta Sauce",
        "Pastasauce": "Pasta Sauce",
    }
    for item, expected_icon in cases.items():
        icon, sec = nlu.resolve_icon_and_section(item, catalog_sections)
        assert icon == expected_icon, f"{item} should resolve to {expected_icon}, got {icon}"
        assert icon != "Sauce", f"{item} must never resolve to broken 404 'Sauce' icon"
        assert sec == "Zutaten & Gewürze"

def test_idiomatic_compounds(nlu, catalog_sections):
    """Test non-compositional culinary idioms."""
    # Backerbsen = soup pearl, not green peas
    icon_b, sec_b = nlu.resolve_icon_and_section("Backerbsen", catalog_sections)
    assert icon_b == "Suppe"
    assert "Gemüse" not in sec_b

    # Croutons = soup/salad topping, not bread
    icon_c, sec_c = nlu.resolve_icon_and_section("Croutons", catalog_sections)
    assert icon_c == "Suppe"

    # Maultaschen = pasta/noodles
    icon_m, sec_m = nlu.resolve_icon_and_section("Maultaschen", catalog_sections)
    assert icon_m == "Nudeln"
    assert sec_m == "Getreideprodukte"

    # Dosenwurst = sausage
    icon_d, sec_d = nlu.resolve_icon_and_section("Dosenwurst", catalog_sections)
    assert icon_d == "Wurst"
    assert sec_d == "Fleisch & Fisch"

def test_dynamic_general_compounds(nlu, catalog_sections):
    """Test that general German grocery compounds decompose dynamically by suffix."""
    compounds = {
        "Nutellakekse": ("Kekse", "Snacks & Süsswaren"),
        "Butterkekse": ("Kekse", "Snacks & Süsswaren"),
        "Dinkelmehl": ("Mehl", "Getreideprodukte"),
        "Roggenmehl": ("Mehl", "Getreideprodukte"),
        "Vollkorntoast": ("Toast", "Brot & Gebäck"),
        "Erdbeerjoghurt": ("Joghurt", "Milch & Käse"),
        "Vanillejoghurt": ("Joghurt", "Milch & Käse"),
    }
    for item, (expected_icon, expected_sec) in compounds.items():
        icon, sec = nlu.resolve_icon_and_section(item, catalog_sections)
        assert icon == expected_icon, f"{item} expected icon {expected_icon}, got {icon}"
        assert sec == expected_sec, f"{item} expected section {expected_sec}, got {sec}"

def test_native_catalog_items(nlu, catalog_sections):
    """Test that native catalog items resolve directly and don't get misidentified."""
    icon, sec = nlu.resolve_icon_and_section("Äpfel", catalog_sections)
    assert icon == "Äpfel"
    assert sec == "Früchte & Gemüse"
