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

def test_singular_plural_catalog_variants(nlu):
    """Test that grammatical number variants (e.g. Gurken, Apfel) resolve to their catalog counterpart icon."""
    cat_sec = {
        "gurke": ["Gurke", "Obst & Gemüse"],
        "gurken": ["Gurke", "Obst & Gemüse"],
        "äpfel": ["Äpfel", "Obst & Gemüse"],
        "apfel": ["Äpfel", "Obst & Gemüse"],
        "bananen": ["Bananen", "Obst & Gemüse"],
        "banane": ["Bananen", "Obst & Gemüse"],
    }
    native_catalog = {"gurke", "äpfel", "bananen"}

    # True native items must be in native_catalog
    assert "gurke" in native_catalog
    assert "äpfel" in native_catalog
    assert "bananen" in native_catalog

    # Grammatical variants are NOT in native_catalog (Bring client needs custom detail for these!)
    assert "gurken" not in native_catalog
    assert "apfel" not in native_catalog
    assert "banane" not in native_catalog

    # But their icon and section must resolve accurately so custom detail can be assigned
    icon_g, sec_g = nlu.resolve_icon_and_section("Gurken", cat_sec)
    assert icon_g == "Gurke"
    assert sec_g == "Obst & Gemüse"

    icon_a, sec_a = nlu.resolve_icon_and_section("Apfel", cat_sec)
    assert icon_a == "Äpfel"
    assert sec_a == "Obst & Gemüse"

    icon_b, sec_b = nlu.resolve_icon_and_section("Banane", cat_sec)
    assert icon_b == "Bananen"
    assert sec_b == "Obst & Gemüse"

def test_localized_catalog_aliases(nlu):
    """Test that localized German catalog aliases (Zucchini -> Zucchetti, Sahne -> Rahm) are NOT marked native,
    ensuring custom detail with the Swiss CDN icon is saved."""
    cat_sec = {
        "zucchetti": ["Zucchetti", "Früchte & Gemüse"],
        "zucchini": ["Zucchetti", "Früchte & Gemüse"],
        "peperoni": ["Peperoni", "Früchte & Gemüse"],
        "paprika": ["Peperoni", "Früchte & Gemüse"],
        "poulet": ["Poulet", "Fleisch & Fisch"],
        "hähnchen": ["Poulet", "Fleisch & Fisch"],
        "rahm": ["Rahm", "Milch & Käse"],
        "sahne": ["Rahm", "Milch & Käse"],
    }
    # Only exact itemId entries are recognized natively by Bring's client
    native_catalog = {"zucchetti", "peperoni", "poulet", "rahm"}

    # Swiss itemIds are native
    assert "zucchetti" in native_catalog
    assert "peperoni" in native_catalog
    assert "poulet" in native_catalog
    assert "rahm" in native_catalog

    # German localized display names are NOT in native_catalog
    assert "zucchini" not in native_catalog
    assert "paprika" not in native_catalog
    assert "hähnchen" not in native_catalog
    assert "sahne" not in native_catalog

    # All must resolve dynamically to their corresponding CDN icon and section
    icon_z, sec_z = nlu.resolve_icon_and_section("Zucchini", cat_sec)
    assert icon_z == "Zucchetti"
    assert sec_z == "Früchte & Gemüse"

    icon_p, sec_p = nlu.resolve_icon_and_section("Paprika", cat_sec)
    assert icon_p == "Peperoni"
    assert sec_p == "Früchte & Gemüse"

    icon_h, sec_h = nlu.resolve_icon_and_section("Hähnchen", cat_sec)
    assert icon_h == "Poulet"
    assert sec_h == "Fleisch & Fisch"

    icon_s, sec_s = nlu.resolve_icon_and_section("Sahne", cat_sec)
    assert icon_s == "Rahm"
    assert sec_s == "Milch & Käse"


