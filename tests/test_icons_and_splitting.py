"""Tests for Bring! CDN icons, exact sectionIds, vocab parity, and German NLU splitting."""
import json
import os
import pytest
from custom_components.alexa_bring.nlu_parser import NLUParsingEngine
from custom_components.alexa_bring.const import normalize_bring_icon_id

VALID_BRING_SECTIONS = {
    "Früchte & Gemüse",
    "Brot & Gebäck",
    "Milch & Käse",
    "Fleisch & Fisch",
    "Zutaten & Gewürze",
    "Fertig- & Tiefkühlprodukte",
    "Getreideprodukte",
    "Snacks & Süsswaren",
    "Getränke & Tabak",
    "Haushalt & Gesundheit",
    "Pflege & Gesundheit",
    "Tierbedarf",
    "Baumarkt & Garten",
}

INVALID_ICONS = {
    "Saft",
    "Spezi",
    "Chips",
    "Pralinen",
    "Schokoriegel",
    "Milchschnitte",
    "Nutella",
    "Gummibärchen",
    "Bonbons",
    "Schokolinsen",
    "Hafermilch",
    "Küchenrollen",
    "Toilettenpapier",
    "Spülmaschinentabs",
    "Wasserenthärter",
    "Allzweckreiniger",
    "Desinfektionsmittel",
    "Reinigungsmittel",
    "Stärke",
    "Regeneriersalz",
    "Feldsalat",
    "Rotkohl",
}


@pytest.fixture
def nlu():
    vocab_path = os.path.join(
        os.path.dirname(__file__), "..", "custom_components", "alexa_bring", "bring_vocab.json"
    )
    with open(vocab_path, "r", encoding="utf-8") as f:
        vocab = json.load(f)
    return NLUParsingEngine(vocab)


@pytest.fixture
def realistic_catalog():
    return [
        "Milch", "Joghurt", "Butter", "Käse", "Frischkäse", "Eier", "Wasser", "Bier",
        "Tomaten", "Gurke", "Erbsen", "Spinat", "Pizza", "Salami", "Hackfleisch",
        "Fleisch", "Orangensaft", "Fruchtsaft", "Apfelsaft", "Limonade", "Dosentomaten",
        "Pelati", "Brot", "Brötchen", "Kräuter", "WC-Papier", "Haushaltspapier",
        "Geschirrtabs", "Geschirrsalz", "Schwamm", "Schokolade", "Pommes Chips",
        "Süssigkeiten", "Nougatcreme", "Dip", "Küche", "Kiste",
    ]


@pytest.fixture
def realistic_sections():
    return {
        "milch": ["Milch", "Milch & Käse"],
        "joghurt": ["Joghurt", "Milch & Käse"],
        "frischkäse": ["Frischkäse", "Milch & Käse"],
        "wasser": ["Wasser", "Getränke & Tabak"],
        "bier": ["Bier", "Getränke & Tabak"],
        "orangensaft": ["Orangensaft", "Getränke & Tabak"],
        "apfelsaft": ["Apfelsaft", "Getränke & Tabak"],
        "fruchtsaft": ["Fruchtsaft", "Getränke & Tabak"],
        "limonade": ["Limonade", "Getränke & Tabak"],
        "erbsen": ["Erbsen", "Früchte & Gemüse"],
        "spinat": ["Spinat", "Früchte & Gemüse"],
        "kräuter": ["Kräuter", "Früchte & Gemüse"],
        "tomaten": ["Tomaten", "Früchte & Gemüse"],
        "hackfleisch": ["Hackfleisch", "Fleisch & Fisch"],
        "fleisch": ["Fleisch", "Fleisch & Fisch"],
        "rinderhackfleisch": ["Hackfleisch", "Fleisch & Fisch"],
        "pouletbrüstli": ["Pouletbrüstli", "Fleisch & Fisch"],
        "pizza": ["Pizza", "Fertig- & Tiefkühlprodukte"],
        "gemüse gefroren": ["Gemüse gefroren", "Fertig- & Tiefkühlprodukte"],
        "wc-papier": ["WC-Papier", "Pflege & Gesundheit"],
        "toilettenpapier": ["WC-Papier", "Pflege & Gesundheit"],
        "haushaltspapier": ["Haushaltspapier", "Haushalt & Gesundheit"],
        "küchenrolle": ["Haushaltspapier", "Haushalt & Gesundheit"],
        "geschirrtabs": ["Geschirrtabs", "Haushalt & Gesundheit"],
        "schwamm": ["Schwamm", "Haushalt & Gesundheit"],
        "schokolade": ["Schokolade", "Snacks & Süsswaren"],
        "pommes chips": ["Pommes Chips", "Snacks & Süsswaren"],
        "süssigkeiten": ["Süssigkeiten", "Snacks & Süsswaren"],
        "nougatcreme": ["Nougatcreme", "Snacks & Süsswaren"],
        "dip": ["Dip", "Zutaten & Gewürze"],
        "pelati": ["Pelati", "Zutaten & Gewürze"],
        "dosentomaten": ["Pelati", "Zutaten & Gewürze"],
    }


def test_multiplier_x_and_mal_splitting(nlu, realistic_catalog):
    items = nlu.parse_items("2x Milch und 3x Joghurt", realistic_catalog)
    assert items == [
        {"name": "Milch", "specification": "2"},
        {"name": "Joghurt", "specification": "3"},
    ]

    items_mal = nlu.parse_items("2 mal Butter", realistic_catalog)
    assert items_mal == [{"name": "Butter", "specification": "2"}]


def test_tk_frozen_prefix_splitting_and_icon_section(nlu, realistic_catalog, realistic_sections):
    items = nlu.parse_items("TK Erbsen und TK Spinat", realistic_catalog)
    assert items == [
        {"name": "TK Erbsen", "specification": ""},
        {"name": "TK Spinat", "specification": ""},
    ]
    assert nlu.resolve_icon_and_section("TK Erbsen", realistic_sections) == (
        "Erbsen",
        "Fertig- & Tiefkühlprodukte",
    )
    assert nlu.resolve_icon_and_section("TK Spinat", realistic_sections) == (
        "Spinat",
        "Fertig- & Tiefkühlprodukte",
    )


def test_sixpack_and_bare_container_units(nlu, realistic_catalog):
    p_pack = nlu.parse_items("6er Pack Wasser und 10er Eier", realistic_catalog)
    assert p_pack == [
        {"name": "Wasser", "specification": "6er Pack"},
        {"name": "10er Eier", "specification": ""},
    ]

    p_kasten = nlu.parse_items("Kasten Bier", realistic_catalog)
    assert p_kasten == [{"name": "Bier", "specification": "1 Kasten"}]

    p_tuete = nlu.parse_items("Tüte Chips", realistic_catalog)
    assert p_tuete == [{"name": "Pommes Chips", "specification": "1 Tüte"}] or p_tuete == [
        {"name": "Chips", "specification": "1 Tüte"}
    ]


def test_brand_and_product_post_modifiers(nlu, realistic_catalog):
    p_brand = nlu.parse_items("Gustavo Gusto Pizza Salami", realistic_catalog)
    assert p_brand == [{"name": "Gustavo Gusto Pizza Salami", "specification": ""}]

    p_prod = nlu.parse_items("Frischkäse Kräuter", realistic_catalog)
    assert p_prod == [{"name": "Frischkäse Kräuter", "specification": ""}]

    # Unrelated consecutive nouns must still split cleanly
    p_split = nlu.parse_items("Milch Butter Käse", realistic_catalog)
    assert [it["name"] for it in p_split] == ["Milch", "Butter", "Käse"]


def test_kuche_stt_typo_only_in_crate_context(nlu, realistic_catalog):
    assert nlu.parse_items("Küche", realistic_catalog) == [{"name": "Küche", "specification": ""}]
    assert nlu.parse_items("2 Küche Bier", realistic_catalog) == [
        {"name": "Bier", "specification": "2 Kiste"}
    ]
    assert nlu.parse_items("Küche Wasser", realistic_catalog) == [
        {"name": "Wasser", "specification": "1 Kiste"}
    ]


def test_passierte_tomaten_and_longest_suffix_icons(nlu, realistic_catalog, realistic_sections):
    assert nlu.parse_items("passierte Tomaten", realistic_catalog) == [
        {"name": "Dosentomaten", "specification": ""}
    ]
    assert nlu.resolve_icon_and_section("Rinderhackfleisch", realistic_sections) == (
        "Hackfleisch",
        "Fleisch & Fisch",
    )
    assert nlu.resolve_icon_and_section("Hohes C Orangensaft", realistic_sections) == (
        "Orangensaft",
        "Getränke & Tabak",
    )
    assert nlu.resolve_icon_and_section("Hähnchenbrustfilet", realistic_sections) == (
        "Pouletbrüstli",
        "Fleisch & Fisch",
    )


def test_everyday_household_dairy_and_brand_icons(nlu, realistic_sections):
    cases = {
        "Flaschenbürste": ("Schwamm", "Haushalt & Gesundheit"),
        "Spülbürste": ("Schwamm", "Haushalt & Gesundheit"),
        "Skyr": ("Joghurt", "Milch & Käse"),
        "Hummus": ("Dip", "Zutaten & Gewürze"),
        "Paulaner Spezi": ("Limonade", "Getränke & Tabak"),
        "Pringles": ("Pommes Chips", "Snacks & Süsswaren"),
        "Haribo": ("Süssigkeiten", "Snacks & Süsswaren"),
        "Kinder Bueno": ("Schokolade", "Snacks & Süsswaren"),
        "Nutella": ("Nougatcreme", "Snacks & Süsswaren"),
        "Somat Tabs": ("Geschirrtabs", "Haushalt & Gesundheit"),
        "Zewa Küchenrolle": ("Haushaltspapier", "Haushalt & Gesundheit"),
        "Oatly Hafermilch": ("Milch", "Milch & Käse"),
        "Klopapier": ("WC-Papier", "Pflege & Gesundheit"),
        "Apfelschorle": ("Apfelsaft", "Getränke & Tabak"),
    }
    for item, (exp_icon, exp_sec) in cases.items():
        icon, sec = nlu.resolve_icon_and_section(item, realistic_sections)
        assert icon == exp_icon, f"{item}: expected icon {exp_icon}, got {icon}"
        assert sec == exp_sec, f"{item}: expected section {exp_sec}, got {sec}"
        assert sec in VALID_BRING_SECTIONS
        assert normalize_bring_icon_id(icon)


def test_vocab_files_parity_and_valid_sections():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    root_path = os.path.join(repo_root, "bring_vocab.json")
    comp_path = os.path.join(repo_root, "custom_components", "alexa_bring", "bring_vocab.json")

    with open(root_path, "r", encoding="utf-8") as f:
        v_root = json.load(f)
    with open(comp_path, "r", encoding="utf-8") as f:
        v_comp = json.load(f)

    assert v_root == v_comp

    for k, pair in v_comp.get("unambiguous_brand_categories", {}).items():
        assert pair[0] not in INVALID_ICONS, f"Legacy broken icon in brand map: {k} -> {pair[0]}"
    for k, icon in v_comp.get("cat_head_nouns", {}).items():
        assert icon not in INVALID_ICONS, f"Legacy broken icon in head nouns: {k} -> {icon}"

    engine = NLUParsingEngine(v_comp)
    probe_items = [
        "Flaschenbürste", "Putzmittel", "Waschmittel", "Spülmittel", "Müllsäcke",
        "Klopapier", "Taschentücher", "Zahnpasta", "Shampoo", "Duschgel",
        "Apfelschorle", "Bier", "Rotwein", "Kaffee", "Tee", "Wasser",
        "Skyr", "Hummus", "Käse", "Brötchen", "Pizza", "Hackfleisch",
    ]
    for item in probe_items:
        icon, sec = engine.resolve_icon_and_section(item)
        assert icon and icon not in INVALID_ICONS
        assert sec in VALID_BRING_SECTIONS


def test_stt_dropped_auf_in_aufschnitt(nlu, realistic_catalog):
    for spoken, expected in {
        "Schinkenschnitt": "Schinkenaufschnitt",
        "setze Wurstschnitt auf die Einkaufsliste": "Wurstaufschnitt",
        "Käseschnitt": "Käseaufschnitt",
    }.items():
        items = nlu.parse_items(spoken, realistic_catalog)
        assert [i["name"] for i in items] == [expected]
    assert nlu.parse_items("Schinkenaufschnitt", realistic_catalog)[0]["name"] == "Schinkenaufschnitt"


def test_removal_keeps_exact_misheard_name(nlu, realistic_catalog):
    items = nlu.parse_items("entferne Schinkenschnitt von der Einkaufsliste", realistic_catalog)
    assert [i["name"] for i in items] == ["Schinkenschnitt"]
    items = nlu.parse_items("entferne Schinkenaufschnitt von der Einkaufsliste", realistic_catalog)
    assert [i["name"] for i in items] == ["Schinkenaufschnitt"]
