"""Unit tests for brands, standalone products, grain styles, and adjectives."""
import pytest
from custom_components.alexa_bring.nlu_parser import NLUParsingEngine

@pytest.fixture
def nlu():
    return NLUParsingEngine()

@pytest.fixture
def catalog():
    return [
        "Pizza", "Mineralwasser", "Butter", "Spaghetti", "Nudeln",
        "Toast", "Brot", "Käse", "Mozzarella", "Parmesan", "Dosentomaten"
    ]

@pytest.fixture
def catalog_sections():
    return {
        "cola": ["Cola", "Getränke & Tabak"],
        "limonade": ["Limonade", "Getränke & Tabak"],
        "energy drink": ["Energy Drink", "Getränke & Tabak"],
        "bier": ["Bier", "Getränke & Tabak"],
        "waschmittel": ["Waschmittel", "Haushalt & Gesundheit"],
        "taschentücher": ["Taschentücher", "Pflege & Gesundheit"],
        "zahnpasta": ["Zahnpasta", "Pflege & Gesundheit"],
        "pizza": ["Pizza", "Fertig- & Tiefkühlprodukte"],
        "toast": ["Toast", "Brot & Gebäck"],
        "käse": ["Käse", "Milch & Käse"],
        "backpulver": ["Backpulver", "Zutaten & Gewürze"],
        "hefe": ["Hefe", "Zutaten & Gewürze"]
    }

def test_standalone_products_exact_preservation(nlu, catalog):
    standalones = [
        "Coca-Cola Zero", "Paulaner Spezi", "Red Bull", "Monster Energy",
        "Club-Mate", "Kinder Bueno", "Ritter Sport", "Mini Babybel"
    ]
    for prod in standalones:
        p = nlu.parse_items(prod, catalog)
        assert len(p) == 1, f"Failed parsing standalone product '{prod}'"
        assert p[0]["name"].lower().replace("-", " ") == prod.lower().replace("-", " ")

def test_brand_and_product_collision_free_preservation(nlu, catalog):
    # Gustavo Gusto Pizza -> Gustavo Gusto Pizza (collision-free, icon resolved downstream)
    p1 = nlu.parse_items("Gustavo Gusto Pizza", catalog)
    assert p1[0]["name"] == "Gustavo Gusto Pizza"
    assert p1[0]["specification"] == ""

    # Pizza Gustavo Gusto -> Pizza Gustavo Gusto
    p2 = nlu.parse_items("Pizza Gustavo Gusto", catalog)
    assert p2[0]["name"] == "Pizza Gustavo Gusto"
    assert p2[0]["specification"] == ""

    # Gerolsteiner Mineralwasser -> Gerolsteiner Mineralwasser
    p3 = nlu.parse_items("Gerolsteiner Mineralwasser", catalog)
    assert p3[0]["name"] == "Gerolsteiner Mineralwasser"
    assert p3[0]["specification"] == ""

    # Kerrygold Butter -> Kerrygold Butter
    p4 = nlu.parse_items("Kerrygold Butter", catalog)
    assert p4[0]["name"] == "Kerrygold Butter"
    assert p4[0]["specification"] == ""

    # Barilla Spaghetti -> Barilla Spaghetti
    p5 = nlu.parse_items("Barilla Spaghetti", catalog)
    assert p5[0]["name"] == "Barilla Spaghetti"
    assert p5[0]["specification"] == ""

    # Dr. Oetker Backmischung -> Dr. Oetker Backmischung
    p6 = nlu.parse_items("Dr. Oetker Backmischung", catalog)
    assert p6[0]["name"] == "Dr. Oetker Backmischung"
    assert p6[0]["specification"] == ""

def test_unambiguous_brand_icon_and_section(nlu, catalog_sections):
    # Coca-Cola Zero -> Cola (Getränke & Tabak)
    icon, sec = nlu.resolve_icon_and_section("Coca-Cola Zero", catalog_sections)
    assert icon == "Cola"
    assert sec == "Getränke & Tabak"

    # Paulaner Spezi -> Limonade (Getränke & Tabak)
    icon, sec = nlu.resolve_icon_and_section("Paulaner Spezi", catalog_sections)
    assert icon == "Limonade"
    assert sec == "Getränke & Tabak"

    # Red Bull -> Energy Drink (Getränke & Tabak)
    icon, sec = nlu.resolve_icon_and_section("Red Bull", catalog_sections)
    assert icon == "Energy Drink"
    assert sec == "Getränke & Tabak"

    # Augustiner -> Bier (Getränke & Tabak)
    icon, sec = nlu.resolve_icon_and_section("Augustiner", catalog_sections)
    assert icon == "Bier"
    assert sec == "Getränke & Tabak"

    # Persil -> Waschmittel (Haushalt & Gesundheit)
    icon, sec = nlu.resolve_icon_and_section("Persil", catalog_sections)
    assert icon == "Waschmittel"
    assert sec == "Haushalt & Gesundheit"

def test_baking_mixes_and_ingredients_icon_and_section(nlu, catalog_sections):
    # Dr. Oetker Backmischung -> Backpulver (Zutaten & Gewürze)
    icon, sec = nlu.resolve_icon_and_section("Dr. Oetker Backmischung", catalog_sections)
    assert icon == "Backpulver"
    assert sec == "Zutaten & Gewürze"

    # Backmischung -> Backpulver (Zutaten & Gewürze)
    icon, sec = nlu.resolve_icon_and_section("Backmischung", catalog_sections)
    assert icon == "Backpulver"
    assert sec == "Zutaten & Gewürze"

    # Kuchenbackmischung -> Backpulver (Zutaten & Gewürze)
    icon, sec = nlu.resolve_icon_and_section("Kuchenbackmischung", catalog_sections)
    assert icon == "Backpulver"
    assert sec == "Zutaten & Gewürze"

    # Dr. Oetker Hefe -> Hefe (Zutaten & Gewürze)
    icon, sec = nlu.resolve_icon_and_section("Dr. Oetker Hefe", catalog_sections)
    assert icon == "Hefe"
    assert sec == "Zutaten & Gewürze"

    # Fallback without catalog_sections passed
    icon, sec = nlu.resolve_icon_and_section("Dr. Oetker Backmischung")
    assert icon == "Backpulver"
    assert sec == "Zutaten & Gewürze"

def test_grain_styles_and_diets(nlu, catalog):
    # Vollkorntoast -> Vollkorntoast
    p1 = nlu.parse_items("Vollkorntoast", catalog)
    assert p1[0]["name"] == "Vollkorntoast"
    assert p1[0]["specification"] == ""

    # Toast Vollkorn -> Vollkorntoast
    p2 = nlu.parse_items("Toast Vollkorn", catalog)
    assert p2[0]["name"] == "Vollkorntoast"
    assert p2[0]["specification"] == ""

    # Dinkelbrot -> Dinkelbrot
    p3 = nlu.parse_items("Dinkelbrot", catalog)
    assert p3[0]["name"] == "Dinkelbrot"
    assert p3[0]["specification"] == ""

    # Glutenfreie Nudeln -> Glutenfreie Nudeln
    p4 = nlu.parse_items("glutenfreie Nudeln", catalog)
    assert p4[0]["name"] == "Glutenfreie Nudeln"
    assert p4[0]["specification"] == ""

def test_german_grammar_and_adjectives(nlu, catalog):
    # Geriebener Käse -> Käse (gerieben)
    p1 = nlu.parse_items("geriebener Käse", catalog)
    assert p1[0]["name"] == "Käse"
    assert "gerieben" in p1[0]["specification"]

    # Geriebener Gouda -> Käse (Gouda gerieben)
    p2 = nlu.parse_items("geriebener Gouda", catalog)
    assert p2[0]["name"] == "Käse"
    assert "Gouda gerieben" in p2[0]["specification"]

    # Geriebener Mozzarella -> Mozzarella (gerieben)
    p3 = nlu.parse_items("geriebener Mozzarella", catalog)
    assert p3[0]["name"] == "Mozzarella"
    assert "gerieben" in p3[0]["specification"]

    # Gehackte Tomaten -> Dosentomaten
    p4 = nlu.parse_items("gehackte Tomaten", catalog)
    assert p4[0]["name"] == "Dosentomaten"

    # Passierte Tomaten -> Dosentomaten
    p5 = nlu.parse_items("passierte Tomaten", catalog)
    assert p5[0]["name"] == "Dosentomaten"

def test_dual_index_german_catalog_resolution(nlu):
    """German display names correctly resolve to Swiss Bring! catalog icons."""
    cat_sections = {
        "glacé": ["Glacé", "Fertig- & Tiefkühlprodukte"],
        "eis": ["Glacé", "Fertig- & Tiefkühlprodukte"],
        "baumnüsse": ["Baumnüsse", "Zutaten & Gewürze"],
        "walnüsse": ["Baumnüsse", "Zutaten & Gewürze"],
        "poulet": ["Poulet", "Fleisch & Fisch"],
        "hähnchen": ["Poulet", "Fleisch & Fisch"],
        "rahm": ["Rahm", "Milch & Käse"],
        "sahne": ["Rahm", "Milch & Käse"],
        "wc-papier": ["WC-Papier", "Pflege & Gesundheit"],
        "toilettenpapier": ["WC-Papier", "Pflege & Gesundheit"],
        "peperoni": ["Peperoni", "Obst & Gemüse"],
        "paprika": ["Peperoni", "Obst & Gemüse"],
        "zucchetti": ["Zucchetti", "Obst & Gemüse"],
        "zucchini": ["Zucchetti", "Obst & Gemüse"],
        "abfallsäcke": ["Abfallsäcke", "Haushalt"],
        "müllsäcke": ["Abfallsäcke", "Haushalt"],
        "haushaltspapier": ["Haushaltspapier", "Haushalt"],
        "küchenrolle": ["Haushaltspapier", "Haushalt"],
        "fischstäbli": ["Fischstäbli", "Fertig- & Tiefkühlprodukte"],
        "fischstäbchen": ["Fischstäbli", "Fertig- & Tiefkühlprodukte"],
        "erdnüsse": ["Erdnüsse", "Snacks & Süsswaren"],
        "haselnüsse": ["Haselnüsse", "Zutaten & Gewürze"],
        "äpfel": ["Äpfel", "Obst & Gemüse"],
        "karotten": ["Karotten", "Obst & Gemüse"],
        "tomaten": ["Tomaten", "Obst & Gemüse"],
        "zwiebeln": ["Zwiebeln", "Obst & Gemüse"],
        "reis": ["Reis", "Getreideprodukte"],
        "nüsse": ["Nüsse", "Zutaten & Gewürze"],
    }
    assert nlu.resolve_icon_and_section("Eis", cat_sections) == ("Glacé", "Fertig- & Tiefkühlprodukte")
    assert nlu.resolve_icon_and_section("Walnüsse", cat_sections) == ("Baumnüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Sahne", cat_sections) == ("Rahm", "Milch & Käse")
    assert nlu.resolve_icon_and_section("Hähnchen", cat_sections) == ("Poulet", "Fleisch & Fisch")
    assert nlu.resolve_icon_and_section("Toilettenpapier", cat_sections) == ("WC-Papier", "Pflege & Gesundheit")
    assert nlu.resolve_icon_and_section("Paprika", cat_sections) == ("Peperoni", "Obst & Gemüse")
    assert nlu.resolve_icon_and_section("Zucchini", cat_sections) == ("Zucchetti", "Obst & Gemüse")
    assert nlu.resolve_icon_and_section("Müllsäcke", cat_sections) == ("Abfallsäcke", "Haushalt")
    assert nlu.resolve_icon_and_section("Küchenrolle", cat_sections) == ("Haushaltspapier", "Haushalt")
    assert nlu.resolve_icon_and_section("Fischstäbchen", cat_sections) == ("Fischstäbli", "Fertig- & Tiefkühlprodukte")

def test_singular_plural_lemmatizer_resolution(nlu):
    """Singular inputs resolve to catalog plurals and vice-versa."""
    cat_sections = {
        "walnüsse": ["Baumnüsse", "Zutaten & Gewürze"],
        "haselnüsse": ["Haselnüsse", "Zutaten & Gewürze"],
        "erdnüsse": ["Erdnüsse", "Snacks & Süsswaren"],
        "äpfel": ["Äpfel", "Obst & Gemüse"],
        "karotten": ["Karotten", "Obst & Gemüse"],
        "tomaten": ["Tomaten", "Obst & Gemüse"],
        "zwiebeln": ["Zwiebeln", "Obst & Gemüse"],
    }
    assert nlu.resolve_icon_and_section("Walnuss", cat_sections) == ("Baumnüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Haselnuss", cat_sections) == ("Haselnüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Erdnuss", cat_sections) == ("Erdnüsse", "Snacks & Süsswaren")
    assert nlu.resolve_icon_and_section("Apfel", cat_sections) == ("Äpfel", "Obst & Gemüse")
    assert nlu.resolve_icon_and_section("Karotte", cat_sections) == ("Karotten", "Obst & Gemüse")
    assert nlu.resolve_icon_and_section("Tomate", cat_sections) == ("Tomaten", "Obst & Gemüse")
    assert nlu.resolve_icon_and_section("Zwiebel", cat_sections) == ("Zwiebeln", "Obst & Gemüse")

def test_nuts_and_ice_creams(nlu):
    """Compounds ending in nut or ice cream resolve to canonical icons."""
    assert nlu.resolve_icon_and_section("Vanilleeis") == ("Glacé", "Fertig- & Tiefkühlprodukte")
    assert nlu.resolve_icon_and_section("Schokoeis") == ("Glacé", "Fertig- & Tiefkühlprodukte")
    assert nlu.resolve_icon_and_section("Speiseeis") == ("Glacé", "Fertig- & Tiefkühlprodukte")
    assert nlu.resolve_icon_and_section("Wassereis") == ("Glacé", "Fertig- & Tiefkühlprodukte")

    assert nlu.resolve_icon_and_section("Cashewnüsse") == ("Nüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Cashewnuss") == ("Nüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Paranüsse") == ("Nüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Pekannuss") == ("Nüsse", "Zutaten & Gewürze")
    assert nlu.resolve_icon_and_section("Macadamianüsse") == ("Nüsse", "Zutaten & Gewürze")

def test_compound_suffix_exclusions(nlu):
    """Reis and Fleisch must not be falsely recognized as Eis."""
    assert nlu.resolve_icon_and_section("Basmatireis") == ("Reis", "Getreideprodukte")
    assert nlu.resolve_icon_and_section("Milchreis") == ("Reis", "Getreideprodukte")
    assert nlu.resolve_icon_and_section("Risottoreis") == ("Reis", "Getreideprodukte")
    assert nlu.resolve_icon_and_section("Hackfleisch")[1] == "Fleisch & Fisch"

def test_universal_category_heuristic_fallback(nlu):
    """Unknown items across non-food and niche categories get categorized correctly."""
    # Baumarkt & Garten
    icon, sec = nlu.resolve_icon_and_section("Kabelbinder")
    assert sec == "Baumarkt & Garten"
    assert icon in ["Schrauben", "Gartenwerkzeug"]

    icon, sec = nlu.resolve_icon_and_section("Akkuschrauber")
    assert sec == "Baumarkt & Garten"

    icon, sec = nlu.resolve_icon_and_section("Blumentopferde")
    assert sec == "Baumarkt & Garten"

    # Tierbedarf
    icon, sec = nlu.resolve_icon_and_section("Hundeleckerli")
    assert sec == "Tierbedarf"
    assert icon in ["Hundefutter", "Hundesnack"]

    icon, sec = nlu.resolve_icon_and_section("Katzenklo")
    assert sec == "Tierbedarf"
    assert icon == "Katzenfutter"

    # Haushalt & Gesundheit
    icon, sec = nlu.resolve_icon_and_section("Glasreiniger")
    assert sec == "Haushalt & Gesundheit"
    assert icon == "Putzmittel"

    icon, sec = nlu.resolve_icon_and_section("Entkalker")
    assert sec == "Haushalt & Gesundheit"

    icon, sec = nlu.resolve_icon_and_section("Müllbeutel")
    assert sec == "Haushalt & Gesundheit"
    assert icon in ["Abfallsäcke", "Müllsäcke"]

    # Pflege & Gesundheit
    icon, sec = nlu.resolve_icon_and_section("Zahnbürste")
    assert sec == "Pflege & Gesundheit"
    assert icon in ["Zahnbürsten", "Zahnpasta"]

    icon, sec = nlu.resolve_icon_and_section("Sonnencreme")
    assert sec == "Pflege & Gesundheit"

    icon, sec = nlu.resolve_icon_and_section("Nasenspray")
    assert sec == "Pflege & Gesundheit"

    # Getränke & Tabak
    icon, sec = nlu.resolve_icon_and_section("Apfelschorle")
    assert sec == "Getränke & Tabak"
    assert icon == "Apfelsaft"

    icon, sec = nlu.resolve_icon_and_section("Energydrink")
    assert sec == "Getränke & Tabak"

def test_eis_vs_eisen_and_chips_detail(nlu):
    # 1. Eis must never stem or match to Eisen even if Eisen is in catalog
    cat = ["Chips", "Eisen", "Äpfel"]
    assert nlu._stem_german("eisen") == "eisen"
    assert nlu._stem_german("eis") == "eis"
    assert "eisen" not in nlu._generate_number_variants("eis")
    assert "eis" not in nlu._generate_number_variants("eisen")

    assert nlu.match_catalog_name("eis", cat) == "Eis"
    assert nlu.match_catalog_name("eisen", cat) == "Eisen"
    assert nlu.match_catalog_name("chips", cat) == "Chips"

    parsed = nlu.parse_items("setze chips und eis auf die einkaufsliste", cat)
    assert len(parsed) == 2
    assert parsed[0]["name"] == "Chips"
    assert parsed[1]["name"] == "Eis"

    # 2. Chips icon & section must resolve to Pommes Chips
    cat_sections = {
        "chips": ["Pommes Chips", "Snacks & Süsswaren"],
        "eis": ["Glacé", "Fertig- & Tiefkühlprodukte"],
    }
    icon, sec = nlu.resolve_icon_and_section("Chips", cat_sections)
    assert icon == "Pommes Chips"
    assert sec == "Snacks & Süsswaren"

    icon, sec = nlu.resolve_icon_and_section("Eis", cat_sections)
    assert icon == "Glacé"
    assert sec == "Fertig- & Tiefkühlprodukte"

def test_bring_icon_normalization():
    from custom_components.alexa_bring.const import normalize_bring_icon_id
    assert normalize_bring_icon_id("Pommes Chips") == "Pommes_Chips"
    assert normalize_bring_icon_id("Glacé") == "Glace"
    assert normalize_bring_icon_id("Baumnüsse") == "Baumnuesse"
    assert normalize_bring_icon_id("WC-Papier") == "WC_Papier"
    assert normalize_bring_icon_id("Abfallsäcke") == "Abfallsaecke"
    assert normalize_bring_icon_id("Fischstäbli") == "Fischstaebli"


