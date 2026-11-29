"""Intelligent NLU Parsing Engine for German Grocery Items."""
from __future__ import annotations

import re
import json
import os
import time
import asyncio
import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

OTA_VOCAB_URL = "https://raw.githubusercontent.com/springer-homelab/alexa-bring-sync/main/bring_vocab.json"
CACHE_EXPIRY_SECONDS = 86400  # 24 hours

class NLUParsingEngine:
    def __init__(self, vocab: dict[str, Any] | None = None) -> None:
        if vocab is None:
            vocab = {}
            
        self.grocery_adjectives = set(vocab.get('grocery_adjectives', [
            'wiener', 'saure', 'saurer', 'saures', 'sauren', 'rote', 'roter', 'rotes', 'roten', 'grüne', 'grüner', 'grünes', 'grünen',
            'frische', 'frischer', 'frisches', 'frischen', 'passierte', 'passierter', 'passiertes', 'passierten',
            'gehackte', 'gehackter', 'gehacktes', 'gehackten', 'getrocknete', 'getrockneter', 'getrocknetes', 'getrockneten',
            'geriebene', 'geriebener', 'geriebenes', 'geriebenen', 'braune', 'brauner', 'braunes', 'braunen',
            'italienische', 'italienischer', 'italienisches', 'italienischen', 'griechische', 'griechischer', 'griechisches', 'griechischen',
            'gemischte', 'gemischter', 'gemischtes', 'gemischten', 'stille', 'stiller', 'stilles', 'stillen',
            'scharfe', 'scharfer', 'scharfes', 'scharfen', 'süße', 'süßer', 'süßes', 'süßen', 'milde', 'milder', 'mildes', 'milden',
            'feine', 'feiner', 'feines', 'feinen', 'grobe', 'grober', 'grobes', 'groben', 'schwarze', 'schwarzer', 'schwarzes', 'schwarzen',
            'weiße', 'weißer', 'weißes', 'weißen', 'helle', 'heller', 'helles', 'hellen', 'dunkle', 'dunkler', 'dunkles', 'dunklen',
            'gefrorene', 'gefrorener', 'gefrorenes', 'gefrorenen', 'tiefgekühlte', 'tiefgekühlter', 'tiefgekühltes', 'tiefgekühlten',
            'bio', 'freiland', 'vegan', 'vegane', 'veganer', 'veganes', 'veganen',
            'vegetarisch', 'vegetarische', 'vegetarischer', 'vegetarisches', 'vegetarischen',
            'pflanzlich', 'pflanzliche', 'pflanzlicher', 'pflanzliches', 'pflanzlichen',
            'laktosefrei', 'laktosefreie', 'laktosefreies', 'laktosefreien', 'glutenfrei', 'glutenfreie', 'glutenfreies', 'glutenfreien',
            'alkoholfrei', 'alkoholfreie', 'alkoholfreier', 'alkoholfreies', 'alkoholfreien',
            'koffeinfrei', 'koffeinfreie', 'koffeinfreier', 'koffeinfreies', 'koffeinfreien',
            'zuckerfrei', 'zuckerfreie', 'zuckerfreier', 'zuckerfreies', 'zuckerfreien',
            'fettarm', 'fettarme', 'fettarmer', 'fettarmes', 'fettarmen',
            'nativ', 'native', 'nativer', 'natives', 'nativen',
            'kaltgepresst', 'kaltgepresste', 'kaltgepresster', 'kaltgepresstes', 'kaltgepressten',
            'regional', 'regionale', 'regionales', 'regionalen', 'asiatische', 'asiatischer', 'asiatischen',
            'tk', 'tiefkühl', 'tiefkuehl', 'tiefgekühlt', 'frisch'
        ]))
        
        self.compound_prefixes = set(vocab.get('compound_prefixes', [
            'oliven', 'sonnenblumen', 'raps', 'kokos', 'mandel', 'soja', 'hafer', 'dinkel',
            'puder', 'vanille', 'back', 'kakao', 'kakaopulver', 'vollmilch', 'zartbitter', 'schoko',
            'mineral', 'erdnuss', 'haselnuss', 'walnuss', 'cashew', 'kräuter', 'knoblauch', 'chili',
            'balsamico', 'weizen', 'roggen', 'mais', 'tiefkühl', 'tk',
            'puten', 'rinder', 'schweine', 'truthahn', 'kalbs', 'lamm', 'geflügel', 'hähnchen', 'hühner', 'fisch', 'lachs', 'thunfisch', 'garnelen',
            'kirsch', 'strauch', 'rispen', 'stauden', 'suppen', 'gewürz', 'koch', 'brat',
            'schafs', 'ziegen', 'hütten', 'mager', 'frisch', 'trocken', 'hart', 'weich', 'voll',
            'apfel', 'orangen', 'trauben', 'multi', 'multivitamin', 'zitronen', 'erdbeer',
            'himbeer', 'blaubeer', 'heidelbeer', 'pfefferminz', 'kamillen', 'fenchel',
            'toiletten', 'klo', 'küchen', 'alu', 'frischhalte', 'gefrier',
            'spül', 'spülmaschinen', 'wasch', 'putz', 'müll'
        ]))
        
        self.dependent_suffixes = set(vocab.get('dependent_suffixes', [
            'aufschnitt', 'geschnetzeltes', 'hackfleisch', 'filet', 'schnitzel', 'kotelett',
            'flocken', 'tabs', 'stäbchen', 'beutel', 'papier', 'paste', 'pulver', 'folie', 'rollen'
        ]))
        
        self.valid_base_compounds = set(vocab.get('valid_base_compounds', [
            'wurstaufschnitt', 'käseaufschnitt', 'salatgurke', 'salatgurken', 'kirschtomaten',
            'kochschinken', 'bratwurst', 'currywurst', 'leberwurst', 'teewurst', 'fleischwurst',
            'bockwurst', 'mettwurst', 'feta käse', 'fetakäse', 'frischkäse', 'frisch käse',
            'schmelzkäse', 'bergkäse', 'hartkäse', 'weichkäse', 'hafermilch', 'mandelmilch',
            'sojamilch', 'kokosmilch', 'vollmilch', 'heumilch', 'schlagsahne', 'sauresahne',
            'kaffeesahne', 'kräuterquark', 'speisequark', 'naturjoghurt', 'fruchtjoghurt',
            'nudelsalat', 'kartoffelsalat', 'eiersalat', 'thunfischsalat', 'gurkensalat',
            'tomatenmark', 'currypaste', 'backpulver', 'vanillezucker', 'puderzucker',
            'vollkornbrot', 'weißbrot', 'toastbrot', 'roggenbrot', 'aufbackbrötchen',
            'staudensellerie', 'pfefferminztee', 'kamillentee', 'fencheltee', 'alufolie',
            'frischhaltefolie', 'küchenrollen', 'backpapier', 'müllbeutel', 'toilettenpapier'
        ]))
        
        self.foreign_terms = set(vocab.get('foreign_terms', [
            'gustavo gusto', 'dr oetker', 'dr. oetker', 'ben and jerrys', 'ben & jerrys', 'haagen dazs',
            'ritter sport', 'ferrero rocher', 'mon cheri', 'mon chéri', 'kinder bueno', 'kinder riegel',
            'kinder country', 'kinder pingui', 'kinder maxi king', 'kinder joy', 'milch schnitte', 'coca cola',
            'coca-cola', 'coke zero', 'pepsi max', 'red bull', 'monster energy', 'paulaner spezi', 'san pellegrino',
            'funny frisch', 'funny-frisch', 'mini babybel', 'fritz kola', 'fritz-kola', 'fritz limo',
            'club mate', 'mio mio', 'mio mio mate', 'fuze tea', 'yogi tea', 'hohes c', 'true fruits',
            'oro di parma', 'coppenrath & wiese', 'coppenrath und wiese', 'head & shoulders', 'head and shoulders',
            'blend-a-med', 'blend a med', 'oral-b', 'oral b',
            'pollo fino', 'creme fraiche', 'crème fraîche', 'sour cream', 'cream cheese',
            'peanut butter', 'curry paste', 'pulled pork', 'ice tea', 'hot dog', 'french dressing',
            'sweet chili', 'sweet sour', 'barbecue sauce', 'bbq sauce', 'maple syrup',
            'tortilla chips', 'nacho chips', 'taco shells', 'salsa verde', 'salsa dip',
            'teriyaki sauce', 'sriracha sauce', 'sweet chili sauce', 'garam masala', 'tikka masala',
            'sushi reis', 'basmati reis', 'jasmin reis', 'mie nudeln', 'udon nudeln', 'ramen nudeln',
            'pesto genovese', 'pesto rosso', 'parmigiano reggiano', 'grana padano', 'pecorino romano',
            'prosciutto di parma', 'serrano schinken', 'iberico schinken', 'chicken nuggets', 'chicken wings',
            'ginger ale', 'tonic water', 'cold brew', 'chai latte', 'balsamico essig'
        ]))
        
        self.standalone_products = vocab.get('standalone_products', {
            'coca cola zero': 'Coca-Cola Zero',
            'coca-cola zero': 'Coca-Cola Zero',
            'coke zero': 'Coke Zero',
            'pepsi max': 'Pepsi Max',
            'paulaner spezi': 'Paulaner Spezi',
            'red bull': 'Red Bull',
            'monster energy': 'Monster Energy',
            'fritz kola': 'Fritz-Kola',
            'fritz-kola': 'Fritz-Kola',
            'club mate': 'Club-Mate',
            'mio mio mate': 'Mio Mio Mate',
            'kinder bueno': 'Kinder Bueno',
            'kinder riegel': 'Kinder Riegel',
            'kinder country': 'Kinder Country',
            'kinder pingui': 'Kinder Pingui',
            'kinder maxi king': 'Kinder Maxi King',
            'kinder joy': 'Kinder Joy',
            'kinder schokolade': 'Kinder Schokolade',
            'ferrero rocher': 'Ferrero Rocher',
            'mon cheri': 'Mon Chéri',
            'mon chéri': 'Mon Chéri',
            'ritter sport': 'Ritter Sport',
            'funny frisch': 'Funny-Frisch',
            'funny-frisch': 'Funny-Frisch',
            'mini babybel': 'Mini Babybel'
        })
        
        self.brand_map = vocab.get('brand_map', {
            'coca cola': 'Coca-Cola', 'coca-cola': 'Coca-Cola', 'coke zero': 'Coke Zero', 'coca cola zero': 'Coca-Cola Zero',
            'pepsi max': 'Pepsi Max', 'pepsi': 'Pepsi', 'fanta': 'Fanta', 'sprite': 'Sprite',
            'mezzo mix': 'Mezzo Mix', 'schwip schwap': 'Schwip Schwap', 'paulaner spezi': 'Paulaner Spezi', 'spezi': 'Spezi',
            'bionade': 'Bionade', 'fritz kola': 'Fritz-Kola', 'fritz-kola': 'Fritz-Kola', 'fritz limo': 'Fritz Limo',
            'club mate': 'Club-Mate', 'mio mio': 'Mio Mio', 'mio mio mate': 'Mio Mio Mate',
            'red bull': 'Red Bull', 'monster energy': 'Monster Energy', 'monster': 'Monster', 'rockstar': 'Rockstar', 'effect': 'Effect',
            'fuze tea': 'Fuze Tea', 'lipton': 'Lipton', 'arizona': 'AriZona',
            'gerolsteiner': 'Gerolsteiner', 'volvic': 'Volvic', 'vittel': 'Vittel', 'evian': 'Evian',
            'san pellegrino': 'San Pellegrino', 'adelholzener': 'Adelholzener', 'rhönsprudel': 'RhönSprudel',
            'apollinaris': 'Apollinaris', 'black forest': 'Black Forest',
            'hohes c': 'Hohes C', 'granini': 'Granini', 'valensina': 'Valensina', 'pfanner': 'Pfanner',
            'amecke': 'Amecke', 'innocent': 'Innocent', 'true fruits': 'True Fruits', 'rauch': 'Rauch',
            'krombacher': 'Krombacher', 'bitburger': 'Bitburger', 'warsteiner': 'Warsteiner',
            'becks': "Beck's", "beck's": "Beck's", 'paulaner': 'Paulaner', 'erdinger': 'Erdinger',
            'franziskaner': 'Franziskaner', 'augustiner': 'Augustiner', 'tegernseer': 'Tegernseer',
            'rothaus': 'Rothaus', 'heineken': 'Heineken', 'corona': 'Corona', 'desperados': 'Desperados',
            'astra': 'Astra', 'jever': 'Jever', 'veltins': 'Veltins', 'hasseröder': 'Hasseröder',
            'oettinger': 'Oettinger', 'schöfferhofer': 'Schöfferhofer', 'guinness': 'Guinness', 'flensburger': 'Flensburger',
            'tchibo': 'Tchibo', 'jacobs': 'Jacobs', 'dallmayr': 'Dallmayr', 'lavazza': 'Lavazza',
            'segafredo': 'Segafredo', 'melitta': 'Melitta', 'nespresso': 'Nespresso', 'senseo': 'Senseo',
            'dolce gusto': 'Dolce Gusto', 'teekanne': 'Teekanne', 'messmer': 'Meßmer', 'meßmer': 'Meßmer',
            'yogi tea': 'Yogi Tea', 'kaba': 'Kaba', 'nesquik': 'Nesquik', 'ovomaltine': 'Ovomaltine',
            'oatly': 'Oatly', 'alpro': 'Alpro', 'bärenmarke': 'Bärenmarke', 'weihenstephan': 'Weihenstephan',
            'landliebe': 'Landliebe', 'müllermilch': 'Müllermilch',
            'gustavo gusto': 'Gustavo Gusto', 'gusto gustavo': 'Gustavo Gusto', 'gustavo': 'Gustavo Gusto',
            'dr oetker': 'Dr. Oetker', 'dr. oetker': 'Dr. Oetker', 'doktor oetker': 'Dr. Oetker',
            'wagner': 'Wagner', 'original wagner': 'Original Wagner',
            'frosta': 'Frosta', 'iglo': 'Iglo', 'mccain': 'McCain', 'coppenrath & wiese': 'Coppenrath & Wiese',
            'coppenrath und wiese': 'Coppenrath & Wiese',
            'ben and jerrys': "Ben & Jerry's", 'ben und jerrys': "Ben & Jerry's", 'ben & jerrys': "Ben & Jerry's",
            'haagen dazs': 'Häagen-Dazs', 'häagen dazs': 'Häagen-Dazs',
            'magnum': 'Magnum', 'cornetto': 'Cornetto', 'langnese': 'Langnese',
            'ritter sport': 'Ritter Sport', 'milka': 'Milka', 'lindt': 'Lindt',
            'ferrero rocher': 'Ferrero Rocher', 'mon cheri': 'Mon Chéri', 'mon chéri': 'Mon Chéri',
            'kinder bueno': 'Kinder Bueno', 'kinder riegel': 'Kinder Riegel', 'kinder country': 'Kinder Country',
            'kinder pingui': 'Kinder Pingui', 'kinder maxi king': 'Kinder Maxi King', 'kinder schokolade': 'Kinder Schokolade',
            'kinder joy': 'Kinder Joy', 'raffaello': 'Raffaello', 'giotto': 'Giotto', 'giottos': 'Giotto',
            'nutella': 'Nutella', 'duplo': 'Duplo', 'hanuta': 'Hanuta', 'toffifee': 'Toffifee', 'knoppers': 'Knoppers',
            'haribo': 'Haribo', 'katjes': 'Katjes', 'trolli': 'Trolli', 'nimm 2': 'Nimm 2',
            'chio': 'Chio', 'funny frisch': 'Funny-Frisch', 'funny-frisch': 'Funny-Frisch', 'pringles': 'Pringles',
            'lorenz': 'Lorenz', 'ültje': 'Ültje', 'ueltje': 'Ültje',
            'leibniz': 'Leibniz', 'bahlsen': 'Bahlsen', 'prinzenrolle': 'Prinzenrolle', 'prinzen rolle': 'Prinzenrolle',
            'oreo': 'Oreo', 'kitkat': 'KitKat', 'kit kat': 'KitKat', 'twix': 'Twix', 'snickers': 'Snickers',
            'mars': 'Mars', 'bounty': 'Bounty', 'milky way': 'Milky Way', 'm&ms': 'M&Ms', 'm&m': 'M&Ms',
            'milch schnitte': 'Milchschnitte', 'milchschnitte': 'Milchschnitte',
            'philadelphia': 'Philadelphia', 'almette': 'Almette', 'miree': 'Miree', 'bresso': 'Bresso',
            'exquisa': 'Exquisa', 'brunch': 'Brunch', 'kerrygold': 'Kerrygold', 'rama': 'Rama',
            'becel': 'Becel', 'meggle': 'Meggle', 'lätta': 'Lätta', 'laetta': 'Lätta',
            'leerdammer': 'Leerdammer', 'babybel': 'Babybel', 'mini babybel': 'Mini Babybel',
            'kiri': 'Kiri', 'zott': 'Zott', 'zottarella': 'Zottarella', 'monte': 'Monte',
            'ehrmann': 'Ehrmann', 'grand dessert': 'Grand Dessert', 'danone': 'Danone',
            'activia': 'Activia', 'actimel': 'Actimel', 'fruchtzwerge': 'Fruchtzwerge', 'froop': 'Froop',
            'barilla': 'Barilla', 'de cecco': 'De Cecco', 'buitoni': 'Buitoni', 'miracoli': 'Mirácoli', 'mirácoli': 'Mirácoli',
            'maggi': 'Maggi', 'knorr': 'Knorr', 'thomy': 'Thomy', 'heinz': 'Heinz', 'kraft': 'Kraft',
            'kühne': 'Kühne', 'hengstenberg': 'Hengstenberg', 'bonduelle': 'Bonduelle', 'erasco': 'Erasco',
            'birkel': 'Birkel', 'mutti': 'Mutti', 'oro di parma': 'Oro di Parma', 'saupiquet': 'Saupiquet', 'appel': 'Appel',
            'tempo': 'Tempo', 'zewa': 'Zewa', 'hakle': 'Hakle', 'ariel': 'Ariel', 'persil': 'Persil',
            'spee': 'Spee', 'lenor': 'Lenor', 'perwoll': 'Perwoll', 'frosch': 'Frosch', 'pril': 'Pril',
            'fairy': 'Fairy', 'somat': 'Somat', 'finish': 'Finish', 'calgon': 'Calgon',
            'meister proper': 'Meister Proper', 'bref': 'Bref', 'cillit bang': 'Cillit Bang', 'domestos': 'Domestos',
            'viss': 'Viss', 'sagrotan': 'Sagrotan', 'nivea': 'Nivea', 'dove': 'Dove', 'palmolive': 'Palmolive',
            'garnier': 'Garnier', 'head & shoulders': 'Head & Shoulders', 'head and shoulders': 'Head & Shoulders',
            'schauma': 'Schauma', 'colgate': 'Colgate', 'blend-a-med': 'Blend-a-med', 'blend a med': 'Blend-a-med',
            'sensodyne': 'Sensodyne', 'elmex': 'Elmex', 'aronal': 'Aronal', 'oral-b': 'Oral-B', 'oral b': 'Oral-B',
            'gillette': 'Gillette', 'wilkinson': 'Wilkinson', 'pampers': 'Pampers'
        })
        
        self.unambiguous_brand_categories = vocab.get('unambiguous_brand_categories', {
            'augustiner': ('Bier', 'Augustiner'), 'krombacher': ('Bier', 'Krombacher'), 'bitburger': ('Bier', 'Bitburger'),
            'warsteiner': ('Bier', 'Warsteiner'), 'becks': ('Bier', "Beck's"), "beck's": ('Bier', "Beck's"),
            'erdinger': ('Bier', 'Erdinger'), 'franziskaner': ('Bier', 'Franziskaner'), 'tegernseer': ('Bier', 'Tegernseer'),
            'rothaus': ('Bier', 'Rothaus'), 'heineken': ('Bier', 'Heineken'), 'corona': ('Bier', 'Corona'),
            'desperados': ('Bier', 'Desperados'), 'astra': ('Bier', 'Astra'), 'jever': ('Bier', 'Jever'),
            'veltins': ('Bier', 'Veltins'), 'hasseröder': ('Bier', 'Hasseröder'), 'oettinger': ('Bier', 'Oettinger'),
            'schöfferhofer': ('Bier', 'Schöfferhofer'), 'flensburger': ('Bier', 'Flensburger'), 'guinness': ('Bier', 'Guinness'),
            'gerolsteiner': ('Mineralwasser', 'Gerolsteiner'), 'volvic': ('Wasser', 'Volvic'), 'vittel': ('Wasser', 'Vittel'),
            'evian': ('Wasser', 'Evian'), 'san pellegrino': ('Mineralwasser', 'San Pellegrino'),
            'adelholzener': ('Mineralwasser', 'Adelholzener'), 'rhönsprudel': ('Mineralwasser', 'RhönSprudel'),
            'apollinaris': ('Mineralwasser', 'Apollinaris'), 'black forest': ('Wasser', 'Black Forest'),
            'coca cola': ('Cola', 'Coca-Cola'), 'coca-cola': ('Cola', 'Coca-Cola'), 'coke zero': ('Cola', 'Coke Zero'),
            'coca cola zero': ('Cola', 'Coca-Cola Zero'), 'pepsi': ('Cola', 'Pepsi'), 'pepsi max': ('Cola', 'Pepsi Max'),
            'fanta': ('Limonade', 'Fanta'), 'sprite': ('Limonade', 'Sprite'), 'mezzo mix': ('Limonade', 'Mezzo Mix'),
            'schwip schwap': ('Limonade', 'Schwip Schwap'), 'paulaner spezi': ('Limonade', 'Paulaner Spezi'),
            'bionade': ('Limonade', 'Bionade'), 'fritz kola': ('Cola', 'Fritz-Kola'), 'fritz-kola': ('Cola', 'Fritz-Kola'),
            'fritz limo': ('Limonade', 'Fritz Limo'), 'club mate': ('Eistee', 'Club-Mate'), 'mio mio mate': ('Eistee', 'Mio Mio Mate'),
            'red bull': ('Energy Drink', 'Red Bull'), 'monster energy': ('Energy Drink', 'Monster Energy'),
            'monster': ('Energy Drink', 'Monster'), 'rockstar': ('Energy Drink', 'Rockstar'), 'effect': ('Energy Drink', 'Effect'),
            'hohes c': ('Fruchtsaft', 'Hohes C'), 'granini': ('Fruchtsaft', 'Granini'), 'valensina': ('Fruchtsaft', 'Valensina'),
            'amecke': ('Fruchtsaft', 'Amecke'), 'innocent': ('Smoothie', 'Innocent'), 'true fruits': ('Smoothie', 'True Fruits'),
            'lavazza': ('Kaffee', 'Lavazza'), 'dallmayr': ('Kaffee', 'Dallmayr'), 'melitta': ('Kaffee', 'Melitta'),
            'tchibo': ('Kaffee', 'Tchibo'), 'segafredo': ('Kaffee', 'Segafredo'), 'nespresso': ('Kaffeekapseln', 'Nespresso'),
            'senseo': ('Kaffeepads', 'Senseo'), 'dolce gusto': ('Kaffeekapseln', 'Dolce Gusto'),
            'teekanne': ('Tee', 'Teekanne'), 'messmer': ('Tee', 'Meßmer'), 'meßmer': ('Tee', 'Meßmer'),
            'yogi tea': ('Tee', 'Yogi Tea'), 'oatly': ('Milch', 'Oatly'),
            'ritter sport': ('Schokolade', 'Ritter Sport'), 'milka': ('Schokolade', 'Milka'), 'lindt': ('Schokolade', 'Lindt'),
            'ferrero rocher': ('Schokolade', 'Ferrero Rocher'), 'mon cheri': ('Schokolade', 'Mon Chéri'), 'mon chéri': ('Schokolade', 'Mon Chéri'),
            'kinder bueno': ('Schokolade', 'Kinder Bueno'), 'kinder riegel': ('Schokolade', 'Kinder Riegel'),
            'kinder country': ('Schokolade', 'Kinder Country'), 'kinder pingui': ('Dessert', 'Kinder Pingui'),
            'kinder maxi king': ('Dessert', 'Kinder Maxi King'), 'kinder schokolade': ('Schokolade', 'Kinder Schokolade'),
            'raffaello': ('Schokolade', 'Raffaello'), 'giotto': ('Schokolade', 'Giotto'), 'nutella': ('Nougatcreme', ''),
            'duplo': ('Schokolade', 'Duplo'), 'hanuta': ('Waffeln', 'Hanuta'), 'toffifee': ('Schokolade', 'Toffifee'),
            'knoppers': ('Waffeln', 'Knoppers'), 'haribo': ('Süssigkeiten', 'Haribo'), 'katjes': ('Süssigkeiten', 'Katjes'),
            'trolli': ('Süssigkeiten', 'Trolli'), 'nimm 2': ('Süssigkeiten', 'Nimm 2'), 'pringles': ('Pommes Chips', 'Pringles'),
            'funny frisch': ('Pommes Chips', 'Funny-Frisch'), 'funny-frisch': ('Pommes Chips', 'Funny-Frisch'), 'chio': ('Pommes Chips', 'Chio'),
            'prinzenrolle': ('Kekse', 'Prinzenrolle'), 'oreo': ('Kekse', 'Oreo'), 'kitkat': ('Schokolade', 'KitKat'),
            'twix': ('Schokolade', 'Twix'), 'snickers': ('Schokolade', 'Snickers'), 'mars': ('Schokolade', 'Mars'),
            'bounty': ('Schokolade', 'Bounty'), 'm&ms': ('Süssigkeiten', 'M&Ms'),
            'tempo': ('Taschentücher', 'Tempo'), 'zewa': ('Haushaltspapier', 'Zewa'), 'hakle': ('WC-Papier', 'Hakle'),
            'pampers': ('Windeln', 'Pampers'), 'persil': ('Waschmittel', 'Persil'), 'ariel': ('Waschmittel', 'Ariel'),
            'spee': ('Waschmittel', 'Spee'), 'perwoll': ('Waschmittel', 'Perwoll'), 'lenor': ('Weichspüler', 'Lenor'),
            'pril': ('Spülmittel', 'Pril'), 'fairy': ('Spülmittel', 'Fairy'), 'somat': ('Geschirrtabs', 'Somat'),
            'finish': ('Geschirrtabs', 'Finish'), 'calgon': ('Waschmittel', 'Calgon'),
            'meister proper': ('Putzmittel', 'Meister Proper'), 'sagrotan': ('Putzmittel', 'Sagrotan'),
            'head & shoulders': ('Shampoo', 'Head & Shoulders'), 'schauma': ('Shampoo', 'Schauma'),
            'colgate': ('Zahnpasta', 'Colgate'), 'blend-a-med': ('Zahnpasta', 'Blend-a-med'),
            'sensodyne': ('Zahnpasta', 'Sensodyne'), 'elmex': ('Zahnpasta', 'Elmex'), 'gillette': ('Rasierklingen', 'Gillette')
        })
        
        self.bring_canonical_synonyms = vocab.get('bring_canonical_synonyms', {
            'geriebener käse': ('Käse', 'gerieben'), 'geriebener kase': ('Käse', 'gerieben'),
            'käse gerieben': ('Käse', 'gerieben'), 'kase gerieben': ('Käse', 'gerieben'),
            'streukäse': ('Käse', 'gerieben'), 'gratinkäse': ('Käse', 'gerieben'),
            'geriebener gouda': ('Käse', 'Gouda gerieben'), 'geriebener mozzarella': ('Mozzarella', 'gerieben'),
            'geriebener parmesan': ('Parmesan', 'gerieben'), 'toastbrot': ('Toast', ''),
            'spülmaschinentabs': ('Geschirrtabs', ''), 'geschirrspültabs': ('Geschirrtabs', ''),
            'spülmaschinensalz': ('Geschirrsalz', ''), 'regeneriersalz': ('Geschirrsalz', ''),
            'müllbeutel': ('Müllsäcke', ''), 'mülltüten': ('Müllsäcke', ''),
            'paniermehl': ('Semmelbrösel', ''), 'gehackte tomaten': ('Dosentomaten', ''),
            'passierte tomaten': ('Dosentomaten', ''),
            'stückige tomaten': ('Dosentomaten', ''), 'pelati': ('Dosentomaten', ''),
            'schlagsahne': ('Sahne', ''), 'schmand': ('Sauerrahm', ''),
            'topfen': ('Quark', ''), 'karfiol': ('Blumenkohl', ''), 'faschiertes': ('Hackfleisch', ''),
            'paradeiser': ('Tomaten', ''), 'erdäpfel': ('Kartoffeln', ''), 'erdaepfel': ('Kartoffeln', ''),
            'schlagobers': ('Sahne', ''), 'marillen': ('Aprikosen', ''), 'marille': ('Aprikosen', ''),
            'champignons': ('Pilze', ''), 'schwämme': ('Pilze', ''), 'schwammerl': ('Pilze', ''),
            'semmeln': ('Brötchen', ''), 'semmel': ('Brötchen', ''),
            'pommes': ('Pommes Frites', ''),
            'klopapier': ('Toilettenpapier', '')
        })
        
        self.cat_head_nouns = vocab.get('cat_head_nouns', {
            'kekse': 'Kekse', 'keks': 'Kekse', 'cookies': 'Kekse', 'cookie': 'Kekse',
            'joghurt': 'Joghurt', 'joghurts': 'Joghurt', 'skyr': 'Joghurt', 'milch': 'Milch', 'butter': 'Butter',
            'brot': 'Brot', 'brote': 'Brot', 'brötchen': 'Brötchen', 'broetchen': 'Brötchen', 'semmeln': 'Brötchen', 'wecken': 'Brötchen',
            'mehl': 'Mehl', 'nudeln': 'Nudeln', 'spaghetti': 'Spaghetti', 'penne': 'Penne',
            'käse': 'Käse', 'kase': 'Käse', 'schokolade': 'Schokolade', 'chips': 'Pommes Chips',
            'saft': 'Fruchtsaft', 'säfte': 'Fruchtsaft', 'saefte': 'Fruchtsaft',
            'orangensaft': 'Orangensaft', 'apfelsaft': 'Apfelsaft', 'apfelschorle': 'Apfelsaft',
            'tee': 'Tee', 'tees': 'Tee',
            'öl': 'Öl', 'oel': 'Öl', 'speiseöl': 'Öl', 'speiseoel': 'Öl',
            'marmelade': 'Konfitüre', 'konfitüre': 'Konfitüre', 'konfituere': 'Konfitüre',
            'müsli': 'Müesli', 'muesli': 'Müesli', 'essig': 'Essig', 'senf': 'Senf', 'ketchup': 'Ketchup',
            'hummus': 'Dip',
            'quark': 'Quark', 'sahne': 'Rahm', 'schlagsahne': 'Rahm', 'reis': 'Reis',
            'hackfleisch': 'Hackfleisch', 'fleisch': 'Fleisch',
            'wurst': 'Wurst', 'würstchen': 'Wurst', 'wuerstchen': 'Wurst', 'schinken': 'Schinken',
            'aufschnitt': 'Aufschnitt',
            'brezel': 'Brezeln', 'brezeln': 'Brezeln',
            'geschnetzeltes': 'Rindsgeschnetzeltes', 'geschnetzelte': 'Rindsgeschnetzeltes',
            'suppe': 'Suppe', 'suppen': 'Suppe', 'sauce': 'Tomatensauce', 'soße': 'Tomatensauce', 'sosse': 'Tomatensauce',
            'backerbsen': 'Suppe', 'croutons': 'Suppe', 'maultaschen': 'Nudeln', 'taschen': 'Nudeln',
            'eis': 'Glacé', 'glace': 'Glacé', 'glacé': 'Glacé', 'speiseeis': 'Glacé', 'eiscreme': 'Glacé', 'wassereis': 'Glacé', 'stieleis': 'Glacé',
            'vanilleeis': 'Glacé', 'schokoeis': 'Glacé', 'erdbeereis': 'Glacé',
            'nuss': 'Nüsse', 'nüsse': 'Nüsse', 'nuesse': 'Nüsse',
            'walnuss': 'Baumnüsse', 'walnüsse': 'Baumnüsse', 'walnuesse': 'Baumnüsse',
            'haselnuss': 'Haselnüsse', 'haselnüsse': 'Haselnüsse', 'haselnuesse': 'Haselnüsse',
            'erdnuss': 'Erdnüsse', 'erdnüsse': 'Erdnüsse', 'erdnuesse': 'Erdnüsse',
            'cashew': 'Nüsse', 'cashews': 'Nüsse', 'cashewnuss': 'Nüsse', 'cashewnüsse': 'Nüsse',
            'paranuss': 'Nüsse', 'paranüsse': 'Nüsse', 'pekannuss': 'Nüsse', 'pekannüsse': 'Nüsse',
            'macadamia': 'Nüsse', 'macadamianuss': 'Nüsse', 'macadamianüsse': 'Nüsse',
            'pinienkerne': 'Pinienkerne',
            'beeren': 'Beeren', 'beere': 'Beeren', 'erdbeeren': 'Erdbeeren', 'erdbeere': 'Erdbeeren',
            'himbeeren': 'Himbeeren', 'himbeere': 'Himbeeren', 'heidelbeeren': 'Heidelbeeren', 'heidelbeere': 'Heidelbeeren',
            'blaubeeren': 'Heidelbeeren', 'blaubeere': 'Heidelbeeren', 'brombeeren': 'Brombeeren', 'brombeere': 'Brombeeren',
            'äpfel': 'Äpfel', 'apfel': 'Äpfel', 'birnen': 'Birnen', 'birne': 'Birnen',
            'bananen': 'Bananen', 'banane': 'Bananen', 'trauben': 'Trauben', 'weintrauben': 'Trauben',
            'tomaten': 'Tomaten', 'tomate': 'Tomaten', 'gurken': 'Gurke', 'gurke': 'Gurke',
            'karotten': 'Karotten', 'karotte': 'Karotten', 'möhren': 'Karotten', 'moehren': 'Karotten', 'möhre': 'Karotten',
            'zwiebeln': 'Zwiebeln', 'zwiebel': 'Zwiebeln', 'kartoffeln': 'Kartoffeln', 'kartoffel': 'Kartoffeln',
            'paprika': 'Peperoni', 'peperoni': 'Peperoni', 'chili': 'Peperoncini',
            'zucchini': 'Zucchetti', 'aubergine': 'Aubergine', 'auberginen': 'Aubergine',
            'salat': 'Salat', 'pilze': 'Pilze', 'pilz': 'Pilze', 'champignons': 'Pilze',
            'hähnchen': 'Poulet', 'haehnchen': 'Poulet', 'hühnchen': 'Poulet', 'hähnchenbrust': 'Pouletbrüstli',
            'hähnchenbrustfilet': 'Pouletbrüstli', 'putenbrustfilet': 'Pouletbrüstli', 'brustfilet': 'Pouletbrüstli',
            'putenbrust': 'Pouletbrüstli', 'schnitzel': 'Schnitzel', 'steak': 'Steak', 'lachs': 'Lachs', 'thunfisch': 'Thunfisch',
            'fisch': 'Fisch', 'garnelen': 'Garnelen', 'fischstäbchen': 'Fischstäbli',
            'croissant': 'Gipfeli', 'croissants': 'Gipfeli', 'plätzchen': 'Guetzli', 'plaetzchen': 'Guetzli',
            'toilettenpapier': 'WC-Papier', 'klopapier': 'WC-Papier',
            'müllsäcke': 'Abfallsäcke', 'müllbeutel': 'Abfallsäcke', 'mülltüten': 'Abfallsäcke',
            'küchenrolle': 'Haushaltspapier', 'kuechenrolle': 'Haushaltspapier',
            'taschentücher': 'Taschentücher', 'taschentuecher': 'Taschentücher',
            'zahnpasta': 'Zahnpasta', 'zahnbürste': 'Zahnbürsten', 'zahnbürsten': 'Zahnbürsten',
            'duschgel': 'Duschmittel', 'shampoo': 'Shampoo', 'seife': 'Seife',
            'flaschenbürste': 'Schwamm', 'spülbürste': 'Schwamm', 'klobürste': 'Schwamm',
            'spülmittel': 'Spülmittel', 'waschmittel': 'Waschmittel', 'geschirrtabs': 'Geschirrtabs',
            'putzmittel': 'Putzmittel', 'weichspüler': 'Weichspüler',
            'hundefutter': 'Hundefutter', 'katzenfutter': 'Katzenfutter', 'vogelfutter': 'Vogelfutter',
            'katzenstreu': 'Katzenstreu', 'hundeleckerli': 'Hundesnack', 'katzenleckerli': 'Katzensnack',
            'schrauben': 'Schrauben', 'nägel': 'Nägel', 'batterien': 'Batterien', 'batterie': 'Batterien',
            'blumenerde': 'Blumenerde', 'pflanzen': 'Pflanzen', 'blumen': 'Blumen',
            'backmischung': 'Backpulver', 'backmischungen': 'Backpulver',
            'kuchenmischung': 'Backpulver', 'kuchenmischungen': 'Backpulver',
            'brotbackmischung': 'Brot', 'brotmischung': 'Brot',
            'backpulver': 'Backpulver', 'vanillezucker': 'Backpulver', 'vanillinzucker': 'Backpulver',
            'natron': 'Backpulver', 'puderzucker': 'Puderzucker',
            'hefe': 'Hefe', 'trockenhefe': 'Hefe',
            'kuchen': 'Kuchen', 'torte': 'Torte', 'torten': 'Torte',
            'muffins': 'Muffins', 'muffin': 'Muffins',
            'glasur': 'Backpulver', 'kuchenglasur': 'Backpulver', 'schokoglasur': 'Backpulver',
            'streusel': 'Backpulver', 'zuckerstreusel': 'Backpulver', 'schokostreusel': 'Backpulver',
            'pudding': 'Dessert', 'puddingpulver': 'Dessert'
        })
        
        self.compound_protected_items = set(vocab.get('compound_protected_items', [
            'kräuterbutter', 'kraeuterbutter', 'frischkäse', 'frischkase', 'tomatenmark',
            'hackfleisch', 'kochschinken', 'bratwurst', 'currywurst', 'leberwurst',
            'apfelsaft', 'orangensaft', 'olivenöl', 'olivenoel', 'sauerkraut', 'rotkohl',
            'kartoffelsalat', 'nudelsalat', 'eiersalat', 'fleischsalat', 'backpulver',
            'vanillezucker', 'puderzucker', 'roggenbrot', 'vollkornbrot', 'toastbrot',
            'backmischung', 'backmischungen', 'kuchenbackmischung', 'brotbackmischung',
            'kuchenmischung', 'brotmischung', 'puddingpulver', 'kuchenglasur', 'schokoglasur',
            'walnuss', 'walnüsse', 'walnuesse', 'haselnuss', 'haselnüsse', 'erdnuss', 'erdnüsse',
            'cashewnuss', 'cashewnüsse', 'paranuss', 'paranüsse', 'vanilleeis', 'schokoeis',
            'erdbeereis', 'speiseeis', 'eiscreme'
        ]))
        
        self.brand_pairs = {k for k in self.brand_map.keys() if ' ' in k}

        self.units_list = [
            'kg', 'kilo', 'kilogramm', 'g', 'gramm', 'l', 'liter', 'ml', 'milliliter', 'cl', 'dl',
            'qm', 'quadratmeter', 'meter', 'm', 'zentimeter', 'centimeter', 'cm', 'millimeter', 'mm', 'zoll',
            'packung', 'packungen', 'pkg', 'pack', 'packs', 'pck', 'paket', 'pakete',
            'stk', 'stück', 'flasche', 'flaschen', 'dose', 'dosen', 'bund', 'bunt',
            'beutel', 'glas', 'gläser', 'scheibe', 'scheiben', 'kasten', 'kästen', 'kiste', 'kisten',
            'tüte', 'tüten', 'becher', 'zehe', 'zehen', 'knolle', 'knollen', 'tafel', 'tafeln',
            'tube', 'tuben', 'kartusche', 'kartuschen', 'stange', 'stangen', 'zweig', 'zweige',
            'rolle', 'rollen', 'karton', 'kartons', 'portion', 'portionen', 'paar',
            'schale', 'schalen', 'netz', 'netze', 'steige', 'steigen', 'sack', 'säcke',
            'eimer', 'kanister', 'bogen', 'blatt', 'latte', 'latten', 'leiste', 'leisten',
            'brett', 'bretter', 'platte', 'platten', '%', 'prozent'
        ]
        self.units_pattern = '|'.join(sorted(self.units_list, key=len, reverse=True))

        self.noun_units = {
            'kiste': 'Kiste', 'kisten': 'Kisten', 'kasten': 'Kasten', 'kästen': 'Kästen',
            'bund': 'Bund', 'bunt': 'Bund', 'packung': 'Packung', 'packungen': 'Packungen',
            'pkg': 'Pkg.', 'pack': 'Pack', 'packs': 'Packs', 'pck': 'Pck.', 'paket': 'Paket', 'pakete': 'Pakete',
            'flasche': 'Flasche', 'flaschen': 'Flaschen', 'dose': 'Dose', 'dosen': 'Dosen',
            'beutel': 'Beutel', 'glas': 'Glas', 'gläser': 'Gläser', 'scheibe': 'Scheibe', 'scheiben': 'Scheiben',
            'tüte': 'Tüte', 'tüten': 'Tüten', 'becher': 'Becher', 'zehe': 'Zehe', 'zehen': 'Zehen',
            'knolle': 'Knolle', 'knollen': 'Knollen', 'tafel': 'Tafel', 'tafeln': 'Tafeln',
            'tube': 'Tube', 'tuben': 'Tuben', 'kartusche': 'Kartusche', 'kartuschen': 'Kartuschen',
            'stange': 'Stange', 'stangen': 'Stangen', 'zweig': 'Zweig', 'zweige': 'Zweige',
            'rolle': 'Rolle', 'rollen': 'Rollen', 'karton': 'Karton', 'kartons': 'Kartons',
            'portion': 'Portion', 'portionen': 'Portionen', 'paar': 'Paar',
            'schale': 'Schale', 'schalen': 'Schalen', 'netz': 'Netz', 'netze': 'Netze',
            'steige': 'Steige', 'steigen': 'Steigen', 'sack': 'Sack', 'säcke': 'Säcke',
            'eimer': 'Eimer', 'kanister': 'Kanister', 'stück': 'Stück', 'stk': 'Stück', 'zoll': 'Zoll'
        }
        
        self.beverage_brands = {
            'fanta', 'sprite', 'cola', 'coca cola', 'coca-cola', 'coke zero', 'coca cola zero',
            'pepsi', 'pepsi max', 'spezi', 'mezzo mix', 'schwip schwap', 'paulaner spezi',
            'bionade', 'fritz kola', 'fritz-kola', 'fritz limo', 'club mate', 'mio mio', 'mio mio mate',
            'red bull', 'monster energy', 'monster', 'rockstar', 'effect',
            'gerolsteiner', 'volvic', 'vittel', 'evian', 'san pellegrino', 'adelholzener', 'apollinaris', 'rhönsprudel',
            'hohes c', 'granini', 'valensina', 'innocent', 'true fruits', 'pfanner', 'amecke',
            'krombacher', 'bitburger', 'warsteiner', 'becks', 'paulaner', 'erdinger', 'augustiner', 'tegernseer'
        }
        
        self.beverage_nouns = {
            'limonade', 'limo', 'cola', 'spezi', 'bier', 'pils', 'weizen', 'helles', 'dunkles',
            'wasser', 'mineralwasser', 'sprudel', 'saft', 'eistee', 'energy drink', 'energydrink',
            'getränk', 'kasten', 'kiste', 'flasche', 'flaschen', 'dose', 'dosen', 'sixpack', 'träger', 'alkoholfreies bier'
        }
        
        self.grain_style_prefixes = ['vollkorn', 'dinkel', 'roggen', 'weizen', 'hartweizen', 'glutenfrei', 'glutenfreie', 'glutenfreies']
        self.known_grain_nouns = {
            'spaghetti', 'nudeln', 'penne', 'brot', 'toast', 'mehl', 'reis', 'grieß', 'haferflocken', 'brötchen', 'kekse', 'waffeln', 'teig', 'wraps'
        }
        self.bare_container_units = set(vocab.get('bare_container_units', [
            'kasten', 'kästen', 'kiste', 'kisten', 'packung', 'packungen', 'paket', 'pakete',
            'flasche', 'flaschen', 'dose', 'dosen', 'bund', 'beutel', 'tüte', 'tüten',
            'becher', 'tafel', 'tafeln', 'tube', 'tuben', 'rolle', 'rollen',
            'karton', 'schale', 'netz', 'sack', 'sixpack', 'träger'
        ]))
        self.variant_post_modifiers = set(vocab.get('variant_post_modifiers', [
            'salami', 'margherita', 'prosciutto', 'diavola', 'funghi', 'tonno', 'hawaii',
            'speziale', 'speciale', 'natur', 'vanille', 'schoko', 'erdbeer', 'himbeer',
            'kirsch', 'stracciatella', 'alpenmilch', 'vollmilch', 'zartbitter', 'marzipan',
            'haselnuss', 'nougat', 'kräuter', 'knoblauch', 'paprika', 'chili', 'klassik',
            'classic', 'zero', 'light', 'medium', 'still', 'ungesüßt', 'barista', 'mild',
            'würzig', 'jung', 'mittelalt', 'alt', 'fein', 'grob', 'extra', 'sensitive'
        ]))
        self.product_post_modifiers = vocab.get('product_post_modifiers', {
            'frischkäse': {'kräuter', 'knoblauch', 'natur', 'schnittlauch', 'paprika', 'chili', 'fein', 'grob', 'mild', 'light'},
            'frischkase': {'kräuter', 'knoblauch', 'natur', 'schnittlauch', 'paprika', 'chili', 'fein', 'grob', 'mild', 'light'},
            'quark': {'kräuter', 'natur', 'mager', 'vanille'},
            'speisequark': {'kräuter', 'natur', 'mager', 'vanille'},
            'joghurt': {'natur', 'vanille', 'schoko', 'erdbeer', 'himbeer', 'kirsch', 'stracciatella', 'mild', 'griechisch'},
            'skyr': {'natur', 'vanille', 'erdbeer', 'himbeer', 'kirsch'},
            'wasser': {'still', 'medium', 'classic', 'klassik', 'spritzig', 'naturell'},
            'mineralwasser': {'still', 'medium', 'classic', 'klassik', 'spritzig', 'naturell'},
            'pizza': {'salami', 'margherita', 'prosciutto', 'diavola', 'funghi', 'tonno', 'hawaii', 'speziale', 'speciale', 'thunfisch', 'schinken', 'käse', 'mozzarella'},
            'schokolade': {'alpenmilch', 'vollmilch', 'zartbitter', 'nuss', 'haselnuss', 'nougat', 'marzipan', 'weiß', 'weisse'},
            'milch': {'barista', 'ungesüßt', 'fettarm', 'frisch', 'haltbar'},
            'hafermilch': {'barista', 'ungesüßt', 'fettarm', 'frisch', 'haltbar'},
            'sojamilch': {'barista', 'ungesüßt', 'vanille'},
            'mandelmilch': {'barista', 'ungesüßt', 'vanille'},
            'käse': {'jung', 'mittelalt', 'alt', 'mild', 'würzig', 'gerieben', 'scheiben'},
            'gouda': {'jung', 'mittelalt', 'alt', 'mild', 'würzig', 'gerieben', 'scheiben'},
            'emmentaler': {'jung', 'mittelalt', 'alt', 'mild', 'würzig', 'gerieben', 'scheiben'},
        })

    async def async_update_vocab(self, session, cache_dir: str):
        """Fetch updated vocab from GitHub if cache is older than 24 hours."""
        cache_file = os.path.join(cache_dir, "bring_vocab_cache.json")
        
        bundled_vocab_file = os.path.join(os.path.dirname(__file__), "bring_vocab.json")
        bundled_vocab = None
        if os.path.exists(bundled_vocab_file):
            try:
                def _load_bundled():
                    with open(bundled_vocab_file, 'r', encoding='utf-8') as f:
                        return json.load(f)
                bundled_vocab = await asyncio.to_thread(_load_bundled)
            except Exception as e:
                _LOGGER.warning("Could not read bundled vocab: %s", str(e))

        current_ver = (bundled_vocab or {}).get("schema_version", 1)

        # Check cache age
        if os.path.exists(cache_file):
            file_age = time.time() - os.path.getmtime(cache_file)
            if file_age < CACHE_EXPIRY_SECONDS:
                _LOGGER.debug("Vocab cache is fresh enough. Loading from cache.")
                try:
                    def _load_vocab():
                        with open(cache_file, 'r', encoding='utf-8') as f:
                            return json.load(f)
                    cached_vocab = await asyncio.to_thread(_load_vocab)
                    if cached_vocab.get("schema_version", 0) >= current_ver:
                        self.__init__(cached_vocab)
                        return
                except Exception as e:
                    _LOGGER.warning("Could not read vocab cache: %s", str(e))

        if bundled_vocab and not os.path.exists(cache_file):
            self.__init__(bundled_vocab)

        # Fetch from GitHub
        _LOGGER.info("Fetching updated Bring! vocab from GitHub OTA...")
        try:
            async with session.get(OTA_VOCAB_URL) as resp:
                if resp.status == 200:
                    new_vocab = await resp.json(content_type=None)
                    if new_vocab and isinstance(new_vocab, dict):
                        remote_ver = new_vocab.get("schema_version", 0)
                        if remote_ver >= current_ver:
                            def _save_vocab():
                                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                                with open(cache_file, 'w', encoding='utf-8') as f:
                                    json.dump(new_vocab, f, ensure_ascii=False)
                            await asyncio.to_thread(_save_vocab)
                            self.__init__(new_vocab)
                            _LOGGER.info("Successfully updated Bring! vocab OTA (v%s).", remote_ver)
                        else:
                            _LOGGER.info("Remote OTA vocab is older (v%s) than local (v%s). Keeping local.", remote_ver, current_ver)
                            if bundled_vocab:
                                self.__init__(bundled_vocab)
                    else:
                        _LOGGER.warning("Invalid JSON structure fetched from OTA.")
                else:
                    _LOGGER.warning("Failed to fetch vocab OTA (HTTP %s). Using defaults.", resp.status)
        except Exception as e:
            _LOGGER.warning("Error fetching vocab OTA: %s. Using defaults.", str(e))

    def _stem_german(self, word: str) -> str:
        w = word.lower().strip()
        w = w.replace('ä', 'a').replace('ö', 'o').replace('ü', 'u').replace('ß', 'ss')
        if w in {
            'eisen', 'kissen', 'besen', 'boden', 'laden', 'kuchen', 'knochen', 'magen',
            'garten', 'wagen', 'regen', 'bogen', 'ofen', 'hafen', 'rahmen', 'samen',
            'schaden', 'tropfen', 'felsen', 'streifen', 'zeichen', 'rasen', 'erbsen'
        }:
            return w
        if w in {
            'butter', 'zucker', 'wasser', 'pfeffer', 'pulver', 'teer', 'eimer', 'teller',
            'becher', 'meister', 'kater', 'ingwer', 'hummer', 'lobster'
        }:
            return w
        if len(w) >= 4:
            w = re.sub(r'(?:en|ern|er|e|s|n)$', '', w)
        return w

    def _generate_number_variants(self, word: str) -> list[str]:
        w = word.lower().strip()
        variants = [w]

        # Specific stem rules
        if w.endswith('nüsse') or w.endswith('nuesse'):
            base = w[:-5] if w.endswith('nüsse') else w[:-6]
            variants.append(f"{base}nuss")
        elif w.endswith('nuss'):
            base = w[:-4]
            variants.extend([f"{base}nüsse", f"{base}nuesse"])

        if w.endswith('äpfel') or w.endswith('aepfel'):
            base = w[:-5] if w.endswith('äpfel') else w[:-6]
            variants.append(f"{base}apfel")
        elif w.endswith('apfel'):
            base = w[:-5]
            variants.extend([f"{base}äpfel", f"{base}aepfel"])

        if w.endswith('nägel') or w.endswith('naegel'):
            base = w[:-5] if w.endswith('nägel') else w[:-6]
            variants.append(f"{base}nagel")
        elif w.endswith('nagel'):
            base = w[:-5]
            variants.extend([f"{base}nägel", f"{base}naegel"])

        if w.endswith('taschentücher') or w.endswith('taschentuecher'):
            variants.append("taschentuch")
        elif w.endswith('taschentuch'):
            variants.extend(["taschentücher", "taschentuecher"])

        if w.endswith('müllsäcke') or w.endswith('muellsaecke'):
            variants.append("müllsack")
        elif w.endswith('müllsack') or w.endswith('muellsack'):
            variants.extend(["müllsäcke", "muellsaecke"])

        if w.endswith('eier'):
            variants.append(w[:-2])
        elif w.endswith('ei') and len(w) <= 4:
            variants.append(f"{w}er")

        # Invariant mass food nouns and non-plural root nouns that should NOT take plural inflections (+en, +n, +e)
        uninflected_food_nouns = {
            'eis', 'reis', 'tee', 'kaffee', 'fleisch', 'obst', 'gemüse', 'gemuese',
            'mehl', 'salz', 'zucker', 'käse', 'kaese', 'butter', 'quark', 'senf',
            'öl', 'oel', 'essig', 'honig', 'pfeffer', 'brot'
        }
        non_plural_en = {
            'eisen', 'kissen', 'besen', 'boden', 'laden', 'kuchen', 'knochen', 'magen',
            'garten', 'wagen', 'regen', 'bogen', 'ofen', 'hafen', 'rahmen', 'samen',
            'schaden', 'tropfen', 'felsen', 'streifen', 'zeichen', 'rasen', 'erbsen'
        }

        # General plural/singular inflections
        if w in uninflected_food_nouns or w in non_plural_en:
            pass
        elif w.endswith('en'):
            variants.append(w[:-1])
            variants.append(w[:-2])
        elif w.endswith('n'):
            variants.append(w[:-1])
        else:
            variants.append(f"{w}n")
            variants.append(f"{w}en")

        if w not in uninflected_food_nouns and w not in non_plural_en:
            if w.endswith('s'):
                variants.append(w[:-1])
            else:
                variants.append(f"{w}s")

            if w.endswith('e'):
                variants.append(w[:-1])
            else:
                variants.append(f"{w}e")

        seen = set()
        res = []
        for v in variants:
            v_clean = v.strip()
            if v_clean and v_clean not in seen:
                seen.add(v_clean)
                res.append(v_clean)
        return res


    def normalize_spoken_german(self, text: str) -> str:
        t = text.strip()
        t = re.sub(r'\bnull\b', '0', t, flags=re.IGNORECASE)

        fraction_map = [
            (r'\banderthalb\b|\beineinhalb\b|\bein\s+einhalb\b', '1.5'),
            (r'\bzweieinhalb\b|\bzwei\s+einhalb\b', '2.5'),
            (r'\bdreieinhalb\b|\bdrei\s+einhalb\b', '3.5'),
            (r'\bviereinhalb\b|\bvier\s+einhalb\b', '4.5'),
            (r'\bfünfeinhalb\b|\bfünf\s+einhalb\b', '5.5'),
            (r'\bdreiviertel\b|\bdrei\s*viertel\b', '0.75'),
            (r'(?:\bein\s+)?halbes\s+dutzend\b', '6'), (r'(?:\bein\s+)?dutzend\b', '12'),
            (r'(?:\bein\s+)?halbes\s+pfund\b', '250g'), (r'(?:\bein\s+)?pfund\b', '500g'),
            (r'(?:\bein\s+)?halbes\b|(?:\bein\s+)?halber\b|(?:\bein\s+)?halb\b|(?:\beine\s+)?halbe\b', '0.5'),
            (r'(?:\bein\s+)?viertel\b', '0.25')
        ]
        for pattern, val in fraction_map:
            t = re.sub(pattern, val, t, flags=re.IGNORECASE)

        hundred_prefixes = {'ein': 100, 'zwei': 200, 'drei': 300, 'vier': 400, 'fünf': 500, 'sechs': 600, 'sieben': 700, 'acht': 800, 'neun': 900}
        for h_name, h_val in hundred_prefixes.items():
            t = re.sub(rf'\b{h_name}\s*hundert', f'{h_val} ', t, flags=re.IGNORECASE)
        t = re.sub(r'\bhundert\b', '100 ', t, flags=re.IGNORECASE)
        t = re.sub(r'\btausend\b', '1000 ', t, flags=re.IGNORECASE)

        ones = {'ein': 1, 'zwei': 2, 'drei': 3, 'vier': 4, 'fünf': 5, 'sechs': 6, 'sieben': 7, 'acht': 8, 'neun': 9}
        tens = {'zwanzig': 20, 'dreißig': 30, 'vierzig': 40, 'fünfzig': 50, 'sechzig': 60, 'siebzig': 70, 'achtzig': 80, 'neunzig': 90}
        for one_k, one_v in ones.items():
            for ten_k, ten_v in tens.items():
                compound = f"{one_k}und{ten_k}"
                total = one_v + ten_v
                t = re.sub(rf'\b{compound}\b', str(total), t, flags=re.IGNORECASE)

        word_to_num = {
            'zwanzig': '20', 'dreißig': '30', 'vierzig': '40', 'fünfzig': '50', 'sechzig': '60', 'siebzig': '70', 'achtzig': '80', 'neunzig': '90',
            'dreizehn': '13', 'vierzehn': '14', 'fünfzehn': '15', 'sechzehn': '16', 'siebzehn': '17', 'achtzehn': '18', 'neunzehn': '19',
            'zwölf': '12', 'elf': '11', 'zehn': '10', 'neun': '9', 'acht': '8', 'sieben': '7', 'sechs': '6', 'fünf': '5', 'vier': '4', 'drei': '3', 'zwei': '2',
            'eins': '1', 'eine': '1', 'einen': '1', 'einem': '1', 'einer': '1', 'ein': '1'
        }
        for w, n in word_to_num.items():
            t = re.sub(rf'\b{w}\b', str(n), t, flags=re.IGNORECASE)

        t = re.sub(r'\b(\d{1,4}00)\s+(\d{1,2})\b', lambda m: str(int(m.group(1)) + int(m.group(2))), t)
        t = re.sub(r'(?<=\d)\s*(?:komma|punkt|,)\s*(?=\d)', '.', t, flags=re.IGNORECASE)
        t = re.sub(r'\b(\d+(?:[.,]\d+)?)\s*(?:x|mal)\s+(?=[a-zA-ZäöüÄÖÜß])', r'\1 ', t, flags=re.IGNORECASE)

        t = re.sub(r'\bdoktor\s+oetker\b', 'Dr. Oetker', t, flags=re.IGNORECASE)
        t = re.sub(r'\bdr\s+oetker\b', 'Dr. Oetker', t, flags=re.IGNORECASE)
        t = re.sub(r'\bgusto\s+gustavo\b', 'Gustavo Gusto', t, flags=re.IGNORECASE)
        t = re.sub(r'\bgustavo\s+pizza\b', 'Gustavo Gusto Pizza', t, flags=re.IGNORECASE)
        t = re.sub(r'\bben\s+(?:und|and|&)\s+jerrys\b', 'Ben and Jerrys', t, flags=re.IGNORECASE)
        t = re.sub(r'\bhäagen\s+dazs\b|\bhaagen\s+dazs\b', 'Haagen Dazs', t, flags=re.IGNORECASE)
        t = re.sub(r'\bmilch\s+schnitte\b', 'Milchschnitte', t, flags=re.IGNORECASE)

        return t.strip()

    def strip_command_phrases(self, text: str) -> str:
        t = text.strip()
        for qp in [
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:änder(?:e)?|korrigier(?:e)?|erhöh(?:e)?|setz(?:e)?|pass(?:e)?)\s+(?:(?:die\s+)?(?:menge|anzahl)\s*(?:von|der)?\s+)?(.+?)\s+(?:auf|zu|in|an)\s+(\d+(?:[.,]\d+)?(?:\s*[a-zA-ZäöüÄÖÜß]+)?)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?mach\s+(\d+(?:[.,]\d+)?(?:\s*[a-zA-ZäöüÄÖÜß]+)?)\s+(.+?)\s+draus$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?mach\s+aus\s+(.+?)\s+(\d+(?:[.,]\d+)?(?:\s*[a-zA-ZäöüÄÖÜß]+)?)$',
        ]:
            qm = re.match(qp, t, re.IGNORECASE)
            if qm:
                g1, g2 = qm.group(1).strip(), qm.group(2).strip()
                if re.match(r'^\d', g1):
                    qty, item = g1, g2
                else:
                    item, qty = g1, g2
                item = re.sub(r'^(?:die|das|der|den|dem|meine|unsere)\s+', '', item, flags=re.IGNORECASE).strip()
                return f"{qty} {item}"

        patterns = [
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:lösch(?:e)?|entfern(?:e)?|streich(?:e)?)\s+(.+?)\s+(?:von|aus|von\s+der|von\s+den|von\s+unserer|von\s+meiner)\s+(?:der|meiner|unserer|den|die)?\s*(?:einkaufsliste|einkaufszettel|liste|zettel|bring(?:\s*liste)?)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:nimm|tu)\s+(.+?)\s+(?:von|aus)\s+(?:der|den|meiner|unserer)\s+(?:einkaufsliste|liste|zettel)(?:\s*runter)?$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:lösch(?:e)?|entfern(?:e)?|streich(?:e)?)\s+(.+)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(.+?)\s+(?:von|aus)\s+(?:der|den|meiner|unserer)\s+(?:einkaufsliste|liste|zettel)\s+(?:löschen|entfernen|streichen|runternehmen)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(.+?)\s+(?:löschen|entfernen|streichen|abhaken)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(.+?)\s+(?:auf|zu|zur|in|an)\s+(?:die|meine|unsere|den|der|das|meinen|unseren)?\s*(?:einkaufsliste|einkaufszettel|liste|zettel|bring(?:\s*liste)?)\s*(?:schreiben|setzen|packen|hinzufügen|draufpacken|draufsetzen|drauftun)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(.+?)\s+(?:hinzufügen|dazuschreiben|draufpacken|draufsetzen)$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:setz(?:e)?|pack(?:e)?|schreib(?:e)?|füg(?:e)?|für|tu|pack)\s+(?:bitte\s+)?(?:noch\s+)?(.+?)\s+(?:auf|zu|zur|in|an|der)\s+(?:die|meine|unsere|den|der|das|meinen|unseren)?\s*(?:einkaufsliste|einkaufszettel|liste|zettel|bring(?:\s*liste)?)(?:\s*hinzu|\s*drauf)?$',
            r'^(?:alexa,?\s*)?(?:bitte\s*)?(?:wir\s+brauchen\s+noch|kauf\s+bitte|kauf(?:en)?|besorg(?:e)?)\s+(.+)$',
            r'^(?:alexa,?\s*)?(?:sag|sage|frage|öffne)\s+(?:meinem?\s+)?(?:einkaufszettel|einkaufsliste|bring|liste)(?::|\s+)?\s*(.+)$',
            r'^(?:setz(?:e)?|pack(?:e)?|schreib(?:e)?|füg(?:e)?|für|tu)\s+(?:bitte\s+)?(?:noch\s+)?(.+?)(?:\s+(?:auf|zu|zur|in|der)\s+(?:die|den|meine|unsere|der|das|meinen)\s+(?:einkaufsliste|liste|zettel))?$'
        ]
        for p in patterns:
            m = re.match(p, t, re.IGNORECASE)
            if m:
                t = m.group(1)
                break
        t = re.sub(r'^(?:alexa,?\s*)?(?:noch|bitte|mal|eben|schnell)\s+', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\s+(?:auf|zu|zur|in|an|der|den|die|das|meine|unsere|meinen)?\s*(?:die|meine|unsere|den|der|das|meinen)?\s*(?:einkaufsliste|einkaufszettel|liste|zettel|bring(?:\s*liste)?)(?:\s*hinzu|\s*drauf|\s*ab)?$', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\s+(?:zur|zu|auf|an|für|hinzu|drauf|runter|weg|bitte|danke|noch|löschen|entfernen|streichen|schreiben|packen|setzen)$', '', t, flags=re.IGNORECASE)
        return t.strip()

    def format_specification(self, spec_str: str) -> str:
        if not spec_str:
            return ''
        s = spec_str.strip()
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:kilo(?:gramm)?|kg)\b', r'\1kg', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:gramm|g)\b', r'\1g', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:milliliter|ml)\b', r'\1ml', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:liter|l)\b', r'\1l', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:meter|m)\b', r'\1m', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:zentimeter|centimeter|cm)\b', r'\1cm', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:millimeter|mm)\b', r'\1mm', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:quadratmeter|qm)\b', r'\1qm', s, flags=re.IGNORECASE)
        s = re.sub(r'(\d+(?:\.\d+)?)\s*prozent\b', r'\1%', s, flags=re.IGNORECASE)

        words = s.split()
        formatted_words = []
        for w in words:
            w_low = w.lower()
            if w_low in self.noun_units:
                formatted_words.append(self.noun_units[w_low])
            else:
                formatted_words.append(w)
        return " ".join(formatted_words)

    def extract_specification(self, text: str) -> tuple[str, str]:
        t = text.strip()
        t = re.sub(r'^(?:die|das|der|den|dem|des|ein|eine|einen|einem|einer)\s+', '', t, flags=re.IGNORECASE).strip()

        pattern_er_pack = r'^\s*(\d+er\s+pack(?:ung(?:en)?|s)?)\s+(?:von\s+(?:den|der|dem|meinen)?\s*)?([a-zA-ZäöüÄÖÜß].+)$'
        m_er = re.match(pattern_er_pack, t, re.IGNORECASE)
        if m_er:
            spec = re.sub(r'pack', 'Pack', m_er.group(1).strip(), flags=re.IGNORECASE)
            name = re.sub(r'^(?:die|das|der|den|dem|des|ein|eine|einen|einem|einer)\s+', '', m_er.group(2).strip(), flags=re.IGNORECASE).strip()
            return name, spec

        pattern_unit = rf'^\s*(\d+(?:[.,]\d+)?\s*(?:{self.units_pattern}))\s+(?:von\s+(?:den|der|dem|meinen)?\s*)?(.+)$'
        m = re.match(pattern_unit, t, re.IGNORECASE)
        if m:
            spec = self.format_specification(m.group(1).strip())
            name = re.sub(r'^(?:die|das|der|den|dem|des|ein|eine|einen|einem|einer)\s+', '', m.group(2).strip(), flags=re.IGNORECASE).strip()
            return name, spec

        pattern_plain = r'^\s*(\d+(?:[.,]\d+)?)\s+(?:von\s+(?:den|der|dem)?\s*)?([a-zA-ZäöüÄÖÜß].+)$'
        m = re.match(pattern_plain, t, re.IGNORECASE)
        if m:
            spec = m.group(1).strip()
            name = re.sub(r'^(?:die|das|der|den|dem|des|ein|eine|einen|einem|einer)\s+', '', m.group(2).strip(), flags=re.IGNORECASE).strip()
            return name, spec

        pattern_end_unit = rf'^(.+?)\s+(\d+(?:[.,]\d+)?\s*(?:{self.units_pattern}))$'
        m = re.match(pattern_end_unit, t, re.IGNORECASE)
        if m:
            name = m.group(1).strip()
            spec = self.format_specification(m.group(2).strip())
            return name, spec

        pattern_end_plain = r'^([a-zA-ZäöüÄÖÜß\s\.\&\-\']+?)\s+(\d+(?:[.,]\d+)?)$'
        m = re.match(pattern_end_plain, t, re.IGNORECASE)
        if m:
            name = m.group(1).strip()
            spec = m.group(2).strip()
            return name, spec

        return t, ''

    def decompose_grain_style(self, q_low: str, existing_spec: str = '') -> tuple[str, str]:
        return q_low, existing_spec

    def decompose_compound_item(self, word: str, existing_spec: str = '') -> tuple[str, str]:
        w_low = word.lower().strip()
        if (
            w_low in self.compound_protected_items
            or ' ' in w_low
            or w_low.endswith('backmischung')
            or w_low.endswith('backmischungen')
            or w_low.endswith('nuss')
            or w_low.endswith('nüsse')
            or w_low.endswith('nuesse')
            or (w_low.endswith('eis') and not (w_low.endswith('reis') or w_low.endswith('fleisch') or w_low.endswith('speis')))
            or w_low.endswith('sauce')
            or w_low.endswith('soße')
            or w_low.endswith('sosse')
        ):
            return word, existing_spec

        for suffix, target_cat in sorted(self.cat_head_nouns.items(), key=lambda x: len(x[0]), reverse=True):
            if w_low.endswith(suffix) and len(w_low) > len(suffix) + 2:
                prefix = w_low[:-len(suffix)].strip()
                if prefix.endswith('en') and len(prefix) > 4:
                    prefix_clean = prefix[:-1]
                elif prefix.endswith('s') and len(prefix) > 4:
                    prefix_clean = prefix[:-1]
                else:
                    prefix_clean = prefix

                brand_match = self.brand_map.get(prefix) or self.brand_map.get(prefix_clean)
                spec_add = brand_match if brand_match else prefix_clean.capitalize()
                spec = f"{existing_spec} {spec_add}".strip() if existing_spec else spec_add
                return target_cat, spec

        return word, existing_spec

    def extract_brand_item(self, query_name: str, existing_spec: str = '') -> tuple[str, str]:
        q_low = query_name.lower().strip()

        m_gerieben = re.match(r'^geriebene[rnse]?\s+(.+)$', q_low)
        if m_gerieben:
            item_part = m_gerieben.group(1).strip()
            cheese_types = {'gouda', 'emmentaler', 'cheddar', 'bergkäse', 'edamer', 'tilsiter', 'butterkäse', 'manchego', 'pecorino'}
            if item_part in ['käse', 'kase']:
                spec = f"{existing_spec} gerieben".strip() if existing_spec else "gerieben"
                return 'Käse', spec
            elif item_part in cheese_types:
                spec_text = f"{item_part.capitalize()} gerieben"
                spec = f"{existing_spec} {spec_text}".strip() if existing_spec else spec_text
                return 'Käse', spec
            elif item_part in ['mozzarella', 'parmesan']:
                spec = f"{existing_spec} gerieben".strip() if existing_spec else "gerieben"
                return item_part.capitalize(), spec
            else:
                spec = f"{existing_spec} gerieben".strip() if existing_spec else "gerieben"
                return item_part.capitalize(), spec

        if q_low in self.bring_canonical_synonyms:
            canon_name, canon_spec = self.bring_canonical_synonyms[q_low]
            combined_spec = f"{existing_spec} {canon_spec}".strip() if existing_spec else canon_spec
            return canon_name, combined_spec

        matched_brand = False
        cur_name = query_name
        cur_spec = existing_spec
        for brand_key in sorted(self.brand_map.keys(), key=len, reverse=True):
            brand_display = self.brand_map[brand_key]
            if q_low.startswith(brand_key):
                remainder = q_low[len(brand_key):].strip()
                if remainder and len(remainder) >= 2:
                    cur_name = " ".join([w.capitalize() for w in remainder.split()])
                    cur_spec = f"{existing_spec} {brand_display}".strip() if existing_spec else brand_display
                    matched_brand = True
                    break
            elif q_low.endswith(brand_key):
                noun_part = q_low[:-len(brand_key)].strip()
                if noun_part and len(noun_part) >= 2:
                    cur_name = " ".join([w.capitalize() for w in noun_part.split()])
                    cur_spec = f"{existing_spec} {brand_display}".strip() if existing_spec else brand_display
                    matched_brand = True
                    break

        if not matched_brand and q_low in self.unambiguous_brand_categories:
            cat_name, brand_display = self.unambiguous_brand_categories[q_low]
            combined_spec = f"{existing_spec} {brand_display}".strip() if existing_spec else brand_display
            return cat_name, combined_spec

        if not matched_brand and q_low in self.brand_map:
            return self.brand_map[q_low], existing_spec

        n_low = cur_name.lower().strip()
        if n_low in self.bring_canonical_synonyms:
            canon_name, canon_spec = self.bring_canonical_synonyms[n_low]
            combined_spec = f"{cur_spec} {canon_spec}".strip() if cur_spec else canon_spec
            return canon_name, combined_spec

        decomp_rest, decomp_spec = self.decompose_grain_style(n_low, cur_spec)
        if decomp_rest != n_low:
            cap_name = " ".join([w.capitalize() for w in decomp_rest.split()])
            return cap_name, decomp_spec

        comp_name, comp_spec = self.decompose_compound_item(n_low, cur_spec)
        if comp_name.lower() != n_low:
            return comp_name, comp_spec

        return cur_name, cur_spec

    def is_brand_token(self, token: str) -> bool:
        tok = token.lower().strip()
        return any(k == tok or k.startswith(tok + ' ') for k in self.brand_map.keys()) or tok in self.unambiguous_brand_categories or tok in ['cola', 'fanta', 'sprite', 'spezi', 'bier', 'wasser']

    def is_brand_extension(self, words: list[str], i: int) -> tuple[int, str]:
        consumed, phrase = self._match_base_brand_extension(words, i)
        if consumed > 0 and i + consumed < len(words):
            extra_tok = words[i + consumed].lower().strip()
            if (
                extra_tok in self.variant_post_modifiers
                and not self.is_brand_token(extra_tok)
                and not re.match(r'^\d', extra_tok)
                and extra_tok not in self.units_list
            ):
                return consumed + 1, f"{phrase} {words[i + consumed]}"
        return consumed, phrase

    def _match_base_brand_extension(self, words: list[str], i: int) -> tuple[int, str]:
        w_low = words[i].lower().strip()

        if i + 4 < len(words):
            tri = f"{w_low} {words[i+1].lower()} {words[i+2].lower()}"
            next_tok = words[i+4].lower().strip()
            if tri in self.brand_map and words[i+3].lower() in self.grocery_adjectives and not self.is_brand_token(words[i+4]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                return 5, f"{words[i]} {words[i+1]} {words[i+2]} {words[i+3]} {words[i+4]}"

        if i + 3 < len(words):
            tri = f"{w_low} {words[i+1].lower()} {words[i+2].lower()}"
            next_tok = words[i+3].lower().strip()
            if tri in self.brand_map and not self.is_brand_token(words[i+3]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                return 4, f"{words[i]} {words[i+1]} {words[i+2]} {words[i+3]}"

        if i + 3 < len(words):
            pair = f"{w_low} {words[i+1].lower()}"
            next_tok = words[i+3].lower().strip()
            if pair in self.brand_map and words[i+2].lower() in self.grocery_adjectives and not self.is_brand_token(words[i+3]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                return 4, f"{words[i]} {words[i+1]} {words[i+2]} {words[i+3]}"

        if i + 2 < len(words):
            pair = f"{w_low} {words[i+1].lower()}"
            next_tok = words[i+2].lower().strip()
            if pair in self.brand_map and not self.is_brand_token(words[i+2]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                return 3, f"{words[i]} {words[i+1]} {words[i+2]}"

        if i + 2 < len(words):
            next_tok = words[i+2].lower().strip()
            if w_low in self.brand_map and words[i+1].lower() in self.grocery_adjectives and not self.is_brand_token(words[i+2]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                return 3, f"{words[i]} {words[i+1]} {words[i+2]}"

        if i + 1 < len(words):
            next_tok = words[i+1].lower().strip()
            if w_low in self.brand_map and not self.is_brand_token(words[i+1]) and not re.match(r'^\d', next_tok) and next_tok not in self.units_list:
                if w_low in self.beverage_brands:
                    if next_tok in self.beverage_nouns or next_tok in self.units_list:
                        return 2, f"{words[i]} {words[i+1]}"
                else:
                    return 2, f"{words[i]} {words[i+1]}"

        if i + 2 < len(words):
            tri = f"{w_low} {words[i+1].lower()} {words[i+2].lower()}"
            if tri in self.standalone_products or tri in self.brand_map:
                return 3, f"{words[i]} {words[i+1]} {words[i+2]}"

        if i + 1 < len(words):
            pair = f"{w_low} {words[i+1].lower()}"
            if pair in self.standalone_products or pair in self.brand_map:
                return 2, f"{words[i]} {words[i+1]}"

        return 0, ""

    def is_multiword_pair(self, w1: str, w2: str, catalog_names: list[str]) -> bool:
        low1, low2 = w1.lower().strip(), w2.lower().strip()
        full_space = f"{low1} {low2}"
        full_compound = f"{low1}{low2}"

        for cat in catalog_names:
            clow = cat.lower()
            if clow == full_space or clow == full_compound:
                return True

        if full_space in self.foreign_terms or full_compound in self.foreign_terms or full_space in self.brand_pairs or full_compound in self.brand_pairs:
            return True

        if full_compound in self.valid_base_compounds or full_space in self.valid_base_compounds:
            return True

        if re.match(r'^\d+er$', low1):
            return True

        if low1 in self.grocery_adjectives:
            return True

        if low2 in self.dependent_suffixes:
            return True

        if low1 in self.product_post_modifiers and low2 in self.product_post_modifiers[low1]:
            return True

        is_distinct = any(cat.lower() == low2 or cat.lower().replace(" ", "") == low2 for cat in catalog_names)
        if low1 in self.compound_prefixes and not is_distinct:
            if full_compound in self.valid_base_compounds or low2 in self.dependent_suffixes:
                return True
            if low1 in {'puten', 'rinder', 'schweine', 'hähnchen', 'hafer', 'mandel', 'soja', 'kokos', 'vanille', 'puder', 'back'}:
                return True

        return False

    def split_compound_of_known_items(self, word: str, catalog_names: list[str]) -> list[str]:
        w_low = word.lower().strip()
        for cat in catalog_names:
            clow = cat.lower()
            if clow == w_low or clow.replace(" ", "") == w_low:
                return [word]
        if w_low in self.valid_base_compounds or w_low.replace(" ", "") in self.valid_base_compounds:
            return [word]
        if w_low in self.compound_protected_items or w_low.replace(" ", "") in self.compound_protected_items:
            return [word]
        if w_low in self.foreign_terms or w_low.replace(" ", "") in self.foreign_terms or w_low in self.brand_pairs or w_low.replace(" ", "") in self.brand_pairs:
            return [word]

        for cat1 in catalog_names:
            c1_low = cat1.lower()
            if len(c1_low) >= 3 and w_low.startswith(c1_low):
                remainder = w_low[len(c1_low):].strip()
                for cat2 in catalog_names:
                    c2_low = cat2.lower()
                    if remainder == c2_low:
                        return [cat1, cat2]
                if remainder in self.cat_head_nouns:
                    return [word]
        return [word]

    def smart_split_consecutive(self, text: str, catalog_names: list[str]) -> list[str]:
        t = text.strip()
        words = t.split()
        if len(words) <= 1:
            return self.split_compound_of_known_items(t, catalog_names)

        low = t.lower()
        for cat in catalog_names:
            clow = cat.lower()
            if clow == low or clow == low.replace(" ", ""):
                return [t]
        if low in self.foreign_terms or low.replace(" ", "") in self.foreign_terms or low in self.brand_map or low in self.standalone_products:
            return [t]

        for b in self.brand_map.keys():
            if (low.startswith(b + ' ') and low[len(b)+1:].strip() in [c.lower() for c in catalog_names]) or \
               (low.endswith(' ' + b) and low[:-len(b)-1].strip() in [c.lower() for c in catalog_names]):
                return [t]

        for gp in self.grain_style_prefixes:
            if (low.startswith(gp) and low[len(gp):].strip() in self.known_grain_nouns) or \
               (low.endswith(gp) and low[:-len(gp)].strip() in self.known_grain_nouns):
                return [t]

        results = []
        i = 0
        while i < len(words):
            w = words[i]
            w_low = w.lower()

            if re.match(rf'^\d+(?:[.,]\d+)?(?:{self.units_pattern})$', w_low):
                if i + 1 < len(words):
                    rem_phrase = " ".join(words[i+1:])
                    rem_phrase = re.sub(r'^(?:von\s+(?:den|der|dem|des|meinen|meiner|die|das)?\s*)', '', rem_phrase, flags=re.IGNORECASE).strip()
                    sub_parsed = self.smart_split_consecutive(rem_phrase, catalog_names)
                    if sub_parsed:
                        results.append(f"{w} {sub_parsed[0]}")
                        results.extend(sub_parsed[1:])
                    else:
                        results.append(w)
                    break

            if re.match(r'^\d+(?:[.,]\d+)?$', w_low):
                if i + 2 < len(words) and words[i+1].lower() in self.units_list:
                    rem_phrase = " ".join(words[i+2:])
                    rem_phrase = re.sub(r'^(?:von\s+(?:den|der|dem|des|meinen|meiner|die|das)?\s*)', '', rem_phrase, flags=re.IGNORECASE).strip()
                    sub_parsed = self.smart_split_consecutive(rem_phrase, catalog_names)
                    if sub_parsed:
                        results.append(f"{w} {words[i+1]} {sub_parsed[0]}")
                        results.extend(sub_parsed[1:])
                    else:
                        results.append(f"{w} {words[i+1]}")
                    break
                elif i + 1 < len(words):
                    rem_phrase = " ".join(words[i+1:])
                    rem_phrase = re.sub(r'^(?:von\s+(?:den|der|dem|des|meinen|meiner|die|das)?\s*)', '', rem_phrase, flags=re.IGNORECASE).strip()
                    sub_parsed = self.smart_split_consecutive(rem_phrase, catalog_names)
                    if sub_parsed:
                        results.append(f"{w} {sub_parsed[0]}")
                        results.extend(sub_parsed[1:])
                    else:
                        results.append(f"{w}")
                    break

            if (
                i + 2 < len(words)
                and re.match(r'^\d+er$', w_low)
                and words[i + 1].lower() in {'pack', 'packs', 'packung', 'packungen'}
            ):
                rem_phrase = " ".join(words[i + 2:])
                rem_phrase = re.sub(r'^(?:von\s+(?:den|der|dem|des|meinen|meiner|die|das)?\s*)', '', rem_phrase, flags=re.IGNORECASE).strip()
                sub_parsed = self.smart_split_consecutive(rem_phrase, catalog_names)
                if sub_parsed:
                    results.append(f"{w} {words[i+1]} {sub_parsed[0]}")
                    results.extend(sub_parsed[1:])
                    break

            if (
                i + 1 < len(words)
                and w_low in self.bare_container_units
                and not re.match(r'^\d', words[i + 1].lower())
                and words[i + 1].lower() not in self.units_list
            ):
                rem_phrase = " ".join(words[i + 1:])
                rem_phrase = re.sub(r'^(?:von\s+(?:den|der|dem|des|meinen|meiner|die|das)?\s*)', '', rem_phrase, flags=re.IGNORECASE).strip()
                sub_parsed = self.smart_split_consecutive(rem_phrase, catalog_names)
                if sub_parsed:
                    results.append(f"1 {w} {sub_parsed[0]}")
                    results.extend(sub_parsed[1:])
                    break

            consumed, brand_phrase = self.is_brand_extension(words, i)
            if consumed > 0:
                rem = words[i+consumed:]
                if len(rem) >= 2 and re.match(r'^\d+(?:[.,]\d+)?$', rem[0].lower()) and rem[1].lower() in self.units_list:
                    results.append(f"{brand_phrase} {rem[0]} {rem[1]}")
                    i += consumed + 2
                    continue
                results.append(brand_phrase)
                i += consumed
                continue

            if i + 1 < len(words):
                next_w = words[i + 1]
                if self.is_multiword_pair(w, next_w, catalog_names):
                    results.append(f"{w} {next_w}")
                    i += 2
                    continue

            rem = words[i+1:]
            if len(rem) >= 2 and re.match(r'^\d+(?:[.,]\d+)?$', rem[0].lower()) and rem[1].lower() in self.units_list:
                results.append(f"{w} {rem[0]} {rem[1]}")
                i += 3
                continue
            if len(rem) == 1 and re.match(r'^\d+(?:[.,]\d+)?$', rem[0].lower()):
                results.append(f"{w} {rem[0]}")
                i += 2
                continue

            results.append(w)
            i += 1

        return results

    def match_catalog_name(self, query_name: str, catalog_names: list[str]) -> str:
        q_clean = query_name.strip()
        q_low = q_clean.lower()
        q_compound = q_low.replace(" ", "")
        q_stem = self._stem_german(q_low)

        # 1. Exact case-insensitive match in catalog
        for cat in catalog_names:
            if cat.lower() == q_low:
                return cat

        # 2. Exact match ignoring spaces
        for cat in catalog_names:
            if cat.lower().replace(" ", "") == q_compound:
                return cat

        # 3. Known head noun or standalone product protection
        # Do not allow fuzzy stemming to corrupt a recognized grocery noun (e.g. 'eis' -> 'Eisen')
        if q_low in self.cat_head_nouns:
            return q_clean.capitalize()

        if q_low in self.standalone_products:
            return self.standalone_products[q_low]
        if q_low.replace('-', ' ') in self.standalone_products:
            return self.standalone_products[q_low.replace('-', ' ')]

        # 4. Number variants (singular/plural) in catalog
        for v in self._generate_number_variants(q_low):
            for cat in catalog_names:
                if cat.lower() == v:
                    return cat

        # 5. Stem matching only if stem length >= 4 and single word
        if len(q_stem) >= 4 and " " not in q_low:
            for cat in catalog_names:
                c_stem = self._stem_german(cat)
                if c_stem == q_stem:
                    return cat

        if q_low in self.foreign_terms or q_compound in self.foreign_terms:
            words = [w.capitalize() for w in q_clean.split()]
            return " ".join(words)

        words = q_clean.split()
        if len(words) == 2:
            w1_low = words[0].lower()
            w2_low = words[1].lower()
            if w1_low == 'tk':
                return f"TK {words[1].capitalize()}"
            if w1_low in self.product_post_modifiers and w2_low in self.product_post_modifiers[w1_low]:
                return f"{words[0].capitalize()} {words[1].capitalize()}"
            if re.match(r'^\d+er$', w1_low):
                return f"{words[0]} {words[1].capitalize()}"
            if w1_low in self.brand_map or w2_low in self.brand_map or self.is_brand_token(w1_low) or self.is_brand_token(w2_low):
                b1 = self.brand_map.get(w1_low, words[0].capitalize())
                b2 = self.brand_map.get(w2_low, words[1].capitalize())
                return f"{b1} {b2}"
            if w2_low in self.grain_style_prefixes and w1_low in self.known_grain_nouns:
                return f"{w2_low.capitalize()}{w1_low}"
            if w1_low in self.grocery_adjectives:
                return f"{words[0].capitalize()} {words[1].capitalize()}"
            return f"{words[0].capitalize()}{words[1].lower()}"

        res_words = ["TK" if w.lower() == "tk" else w.capitalize() for w in words]
        return " ".join(res_words)

    def is_valid_grocery_item(self, name: str, catalog_names: list[str]) -> bool:
        n_clean = name.strip()
        n_low = n_clean.lower()
        if not n_clean or len(n_clean) < 2:
            return False
        if any(cat.lower() == n_low for cat in catalog_names):
            return True
        german_stopwords = {
            'in', 'an', 'auf', 'aus', 'bei', 'mit', 'nach', 'seit', 'von', 'zu', 'über', 'unter', 'vor', 'zwischen',
            'der', 'die', 'das', 'den', 'dem', 'des', 'ein', 'eine', 'einen', 'einem', 'einer', 'eines',
            'wie', 'was', 'wo', 'wann', 'warum', 'wieso', 'weshalb', 'wer', 'wen', 'wem', 'wessen', 'welche', 'welcher', 'welches', 'welchen',
            'ist', 'sind', 'war', 'waren', 'wird', 'werden', 'hat', 'haben', 'hatte', 'hatten',
            'ich', 'du', 'er', 'sie', 'es', 'wir', 'ihr', 'meiner', 'meinem', 'meinen', 'meine', 'unserer', 'unserem', 'unsere',
            'noch', 'schon', 'nicht', 'kein', 'keine', 'keinen', 'viel', 'viele', 'alles', 'nichts', 'etwas',
            'grad', 'minuten', 'sekunden', 'stunden', 'uhr', 'timer', 'wecker', 'danke', 'bitte', 'ja', 'nein', 'nee', 'mal', 'eben', 'lang', 'brauchen'
        }
        if n_low in german_stopwords:
            return False
        return True

    def resolve_category_heuristic(self, text: str) -> tuple[str | None, str | None]:
        """Comprehensive semantic heuristic fallback across all 13 Bring! categories."""
        if not text or not isinstance(text, str):
            return None, None
        t = text.lower().strip()

        # 1. Tierbedarf (Icon: Hundefutter / Katzenfutter / Katzenstreu)
        tier_words = [
            'hund', 'hunde', 'katz', 'katzen', 'tierfutter', 'tiernahrung',
            'fischfutter', 'vogelfutter', 'nager', 'kaninchen', 'meerschweinchen',
            'hamster', 'streu', 'katzenstreu', 'leckerli', 'kauknochen', 'kratzbaum'
        ]
        if any(w in t for w in tier_words):
            icon = 'Katzenfutter' if ('katz' in t or 'streu' in t) else 'Hundefutter'
            return icon, 'Tierbedarf'

        # 2. Baumarkt & Garten (Icon: Schrauben / Blumenerde)
        baumarkt_garden = [
            'garten', 'pflanz', 'blume', 'blumenerde', 'dünger', 'duenger', 'samen', 'saat',
            'rasen', 'rasenmäher', 'rasenmaeher', 'hecke', 'grill', 'holzkohle', 'kohle',
            'anzünder', 'anzuender', 'topf', 'töpfe', 'toepfe', 'kübel', 'kuebel', 'gießkanne',
            'giesskanne', 'schlauch', 'spaten', 'rechen', 'harke', 'sonnenschirm', 'schaufel',
            'astschere', 'gartenschere', 'unkraut'
        ]
        if any(w in t for w in baumarkt_garden):
            return 'Blumenerde', 'Baumarkt & Garten'

        baumarkt_tools = [
            'werkzeug', 'schraub', 'nagel', 'nägel', 'naegel', 'dübel', 'duebel', 'bohr',
            'hammer', 'zange', 'säge', 'saege', 'pinsel', 'lack', 'farbe', 'farben', 'farb',
            'kleber', 'leim', 'kabel', 'kabelbinder', 'stecker', 'akku', 'draht', 'seil',
            'kette', 'holz', 'brett', 'bretter', 'latte', 'latten', 'leiste', 'leisten',
            'rohr', 'dichtung', 'isolier', 'klebeband', 'panzertape', 'metall', 'eisen',
            'stahl', 'gips', 'mörtel', 'moertel', 'zement', 'silikon', 'acryl', 'spachtel',
            'schleif', 'schleifpapier', 'leiter', 'tritt', 'kelle'
        ]
        if any(w in t for w in baumarkt_tools):
            return 'Schrauben', 'Baumarkt & Garten'

        # 3. Haushalt & Gesundheit (Icon: Putzmittel / Waschmittel / Spülmittel / Schwamm / Abfallsäcke / Haushaltspapier)
        if any(w in t for w in ['flaschenbürste', 'flaschenbuerste', 'spülbürste', 'spuelbuerste', 'klobürste', 'klobuerste', 'schuhbürste', 'schuhbuerste']):
            return 'Schwamm', 'Haushalt & Gesundheit'

        haushalt_cleaning = [
            'putz', 'reiniger', 'entkalker', 'abfluss', 'bleiche', 'chlor',
            'schwamm', 'schwämme', 'schwaemme', 'lappen', 'putzlappen', 'putztuch',
            'wischtuch', 'microfaser', 'mikrofaser', 'staubtuch', 'besen', 'mopp', 'eimer',
            'alufolie', 'frischhaltefolie', 'backpapier', 'muffinformen', 'pergament',
            'strohhalm', 'strohhalme', 'trinkhalm', 'kerze', 'kerzen', 'teelicht', 'teelichter',
            'glühbirne', 'gluehbirne', 'led', 'streichhölzer', 'streichhoelzer', 'feuerzeug',
            'zahnstocher', 'serviette', 'servietten'
        ]
        if any(w in t for w in haushalt_cleaning):
            return 'Putzmittel', 'Haushalt & Gesundheit'

        if any(w in t for w in ['wasch', 'wäsche', 'waesche', 'weichspül', 'weichspuel', 'waschpulver', 'waschmittel', 'flecken']):
            return 'Waschmittel', 'Haushalt & Gesundheit'

        if any(w in t for w in ['spül', 'spuel', 'spülmittel', 'spülbalsam', 'geschirrtabs', 'klarspüler', 'klarspueler', 'spülsalz', 'regeneriersalz']):
            return 'Spülmittel', 'Haushalt & Gesundheit'

        if any(w in t for w in ['müll', 'muell', 'abfall', 'müllsack', 'müllsäcke', 'muellsaecke', 'müllbeutel', 'mülltüte', 'muelltute', 'kehricht', 'gefrierbeutel', 'zipperbeutel']):
            return 'Abfallsäcke', 'Haushalt & Gesundheit'

        if any(w in t for w in ['küchenrolle', 'kuechenrolle', 'haushaltspapier', 'zewa']):
            return 'Haushaltspapier', 'Haushalt & Gesundheit'

        # 4. Pflege & Gesundheit (Icon: Duschmittel / Seife / Zahnpasta / Shampoo / WC-Papier / Taschentücher)
        if any(w in t for w in ['toilettenpapier', 'wc-papier', 'klopapier']):
            return 'WC-Papier', 'Pflege & Gesundheit'

        if any(w in t for w in ['taschentuch', 'taschentücher', 'taschentuecher', 'tempo', 'kosmetiktücher', 'kosmetiktuecher']):
            return 'Taschentücher', 'Pflege & Gesundheit'

        if any(w in t for w in ['zahn', 'zahnpasta', 'zahncreme', 'zahnbürste', 'zahnbuerste', 'mundspülung', 'mundspuelung', 'zahnseide']):
            return 'Zahnpasta', 'Pflege & Gesundheit'

        if any(w in t for w in ['shampoo', 'haar', 'conditioner', 'spülung', 'spuelung', 'haarkur', 'haarwachs', 'haargel', 'haarspray', 'haarfarbe']):
            return 'Shampoo', 'Pflege & Gesundheit'

        if any(w in t for w in ['rasier', 'rasierer', 'klingen', 'rasierklingen', 'rasierschaum', 'rasiergel', 'aftershave']):
            return 'Rasierer', 'Pflege & Gesundheit'

        care_words = [
            'dusch', 'duschgel', 'seife', 'seifen', 'deo', 'deodorant', 'parfum', 'parfüm',
            'creme', 'lotion', 'bodylotion', 'hautcreme', 'tagescreme', 'nachtcreme',
            'feuchtigkeitscreme', 'sonnenmilch', 'sonnencreme', 'after sun', 'lippenpflege', 'labello',
            'binde', 'binden', 'tampon', 'tampons', 'slipeinlage', 'slipeinlagen', 'menstruation',
            'windel', 'windeln', 'pampers', 'feuchttücher', 'feuchttuecher', 'wattestäbchen',
            'wattepads', 'watterondellen', 'kosmetik', 'makeup', 'make-up', 'mascara', 'wimperntusche',
            'lippenstift', 'nagellack', 'nagellackentferner', 'feile', 'nagelfeile', 'pinzette',
            'pflaster', 'verband', 'mullbinde', 'kompresse', 'apotheke', 'medikament', 'tablette',
            'tabletten', 'kapsel', 'kapseln', 'tropfen', 'schmerzmittel', 'aspirin', 'ibuprofen',
            'paracetamol', 'nasenspray', 'hustensaft', 'hustenbonbons', 'halsbonbons', 'vitamine',
            'zink', 'magnesium', 'kondom', 'kondome', 'gleitgel'
        ]
        if any(w in t for w in care_words):
            return 'Duschmittel', 'Pflege & Gesundheit'

        # 5. Getränke & Tabak (Icon: Wasser / Fruchtsaft / Apfelsaft / Orangensaft / Bier / Limonade / Rotwein / Tee / Kaffee)
        if any(w in t for w in ['bier', 'pils', 'weizen', 'radler', 'export', 'helles', 'lager', 'craft beer']):
            return 'Bier', 'Getränke & Tabak'
        if any(w in t for w in ['wein', 'rotwein', 'weißwein', 'weisswein', 'rosewein', 'glühwein', 'sekt', 'prosecco', 'champagner', 'cava']):
            return 'Rotwein', 'Getränke & Tabak'
        if any(w in t for w in ['tee', 'kamillentee', 'pfefferminztee', 'früchtetee', 'fruechtetee', 'grüntee', 'schwarztee']):
            return 'Tee', 'Getränke & Tabak'
        if any(w in t for w in ['kaffee', 'espresso', 'cappuccino', 'bohnenkaffee', 'filterkaffee', 'kaffeepads', 'kaffeekapseln']):
            return 'Kaffee', 'Getränke & Tabak'
        if 'apfelschorle' in t or 'apfelsaft' in t:
            return 'Apfelsaft', 'Getränke & Tabak'
        if 'orangensaft' in t:
            return 'Orangensaft', 'Getränke & Tabak'
        if any(w in t for w in ['saft', 'säfte', 'saefte', 'schorle', 'multivitamin', 'nektar']):
            return 'Fruchtsaft', 'Getränke & Tabak'
        if any(w in t for w in ['cola', 'limo', 'limonade', 'fanta', 'sprite', 'spezi', 'eistee', 'energy', 'energydrink']):
            return 'Limonade', 'Getränke & Tabak'
        beverage_words = [
            'wasser', 'sprudel', 'mineralwasser', 'schnaps', 'likör', 'likoer', 'korn', 'vodka',
            'wodka', 'rum', 'gin', 'whisky', 'whiskey', 'brandy', 'cognac', 'ouzo', 'tequila',
            'sirup', 'brause', 'tonic', 'ginger ale', 'kakao', 'getränk', 'getraenk'
        ]
        if any(w in t for w in beverage_words):
            return 'Wasser', 'Getränke & Tabak'

        # 6. Fertig- & Tiefkühlprodukte (Icon: Pizza / Pommes Frites / Glacé / Fischstäbli)
        if any(w in t for w in ['eis', 'eiscreme', 'speiseeis', 'glace', 'glacé', 'wassereis', 'stieleis', 'magnum', 'cornetto']):
            if not any(t.endswith(ex) for ex in ['reis', 'fleisch', 'speis', 'kreis', 'gleis']):
                return 'Glacé', 'Fertig- & Tiefkühlprodukte'

        if any(w in t for w in ['pommes', 'frites', 'kroketten', 'wedges']):
            return 'Pommes Frites', 'Fertig- & Tiefkühlprodukte'

        if any(w in t for w in ['fischstäb', 'fischstaeb', 'chicken wings', 'nuggets']):
            return 'Fischstäbli', 'Fertig- & Tiefkühlprodukte'

        tk_words = [
            'pizza', 'pizzen', 'flammkuchen', 'tiefkühl', 'tiefkuehl', 'tk', 'gefroren',
            'fertiggericht', 'fertiggerichte', 'lasagne', 'knödel', 'knoedel', 'kloß', 'kloesse',
            'frühlingsrolle', 'fruehlingsrolle', 'frühlingsrollen', 'fruehlingsrollen'
        ]
        if any(w in t for w in tk_words):
            return 'Pizza', 'Fertig- & Tiefkühlprodukte'

        # 7. Fleisch & Fisch (Icon: Fleisch / Fisch / Wurst / Poulet)
        fish_words = [
            'fisch', 'lachs', 'thunfisch', 'forelle', 'kabeljau', 'seelachs', 'dorade',
            'zander', 'hering', 'makrele', 'sardine', 'sardinen', 'sardellen', 'garnele',
            'garnelen', 'shrimp', 'shrimps', 'krabben', 'muscheln', 'tintenfisch', 'calamari', 'meeresfrüchte'
        ]
        if any(w in t for w in fish_words):
            return 'Fisch', 'Fleisch & Fisch'

        if 'geschnetzelt' in t:
            return 'Rindsgeschnetzeltes', 'Fleisch & Fisch'

        if 'aufschnitt' in t:
            return 'Aufschnitt', 'Fleisch & Fisch'

        poulet_words = ['hähnchen', 'haehnchen', 'huhn', 'hühnchen', 'poulet', 'pute', 'putenbrust', 'putenfleisch', 'ente', 'gans', 'geflügel']
        if any(w in t for w in poulet_words):
            return 'Poulet', 'Fleisch & Fisch'

        wurst_words = [
            'wurst', 'würstchen', 'wuerstchen', 'wiener', 'frankfurter', 'bockwurst',
            'bratwurst', 'currywurst', 'leberwurst', 'blutwurst', 'salami', 'schinken',
            'rohschinken', 'kochschinken', 'speck', 'bacon', 'leberkäse'
        ]
        if any(w in t for w in wurst_words):
            return 'Wurst', 'Fleisch & Fisch'

        meat_words = [
            'fleisch', 'hackfleisch', 'hack', 'mett', 'gehacktes', 'steak', 'steaks',
            'schnitzel', 'filet', 'filets', 'braten', 'kotelett', 'gulasch', 'geschnetzeltes',
            'roulade', 'rouladen', 'rippchen', 'spareribs', 'rind', 'rindfleisch', 'schwein',
            'schweinefleisch', 'kalb', 'kalbfleisch', 'lamm', 'lammfleisch'
        ]
        if any(w in t for w in meat_words):
            return 'Fleisch', 'Fleisch & Fisch'

        # 8. Milch & Käse (Icon: Käse / Milch / Butter / Joghurt / Quark / Rahm / Eier)
        cheese_words = [
            'käse', 'kaese', 'schnittkäse', 'hartkäse', 'weichkäse', 'frischkäse', 'frischkase',
            'gouda', 'emmentaler', 'cheddar', 'edamer', 'tilsiter', 'bergkäse', 'parmesan',
            'grana padano', 'pecorino', 'mozzarella', 'burrata', 'feta', 'schafskäse', 'ziegenkäse',
            'mascarpone', 'ricotta', 'camembert', 'brie', 'gorgonzola', 'blauschimmelkäse',
            'raclette', 'fondue', 'reibkäse'
        ]
        if any(w in t for w in cheese_words):
            return 'Käse', 'Milch & Käse'

        if any(w in t for w in ['butter', 'margarine', 'kräuterbutter', 'kraeuterbutter']):
            return 'Butter', 'Milch & Käse'
        if any(w in t for w in ['joghurt', 'jogurt', 'skyr', 'ayran', 'kefir']):
            return 'Joghurt', 'Milch & Käse'
        if any(w in t for w in ['quark', 'speisequark', 'magerquark']):
            return 'Quark', 'Milch & Käse'
        if any(w in t for w in ['sahne', 'schlagsahne', 'kochsahne', 'rahm', 'schmand', 'sauerrahm', 'creme fraiche']):
            return 'Rahm', 'Milch & Käse'
        if any(w in t for w in ['ei', 'eier', 'hühnereier', 'bioeier', 'freilandeier']) and not t.endswith('reis') and not t.endswith('fleisch'):
            if t in ['ei', 'eier'] or 'eier' in t.split() or 'ei' in t.split():
                return 'Eier', 'Milch & Käse'

        milk_words = ['milch', 'vollmilch', 'h-milch', 'weidemilch', 'rohmilch', 'buttermilch']
        if any(w in t for w in milk_words):
            return 'Milch', 'Milch & Käse'

        # 9. Brot & Gebäck (Icon: Brot / Brötchen / Toast / Baguette / Gipfeli)
        if any(w in t for w in ['brötchen', 'broetchen', 'semmel', 'semmeln', 'wecken', 'schrippe', 'schrippen', 'laugenstange', 'laugengebäck']):
            return 'Brötchen', 'Brot & Gebäck'
        if any(w in t for w in ['croissant', 'gipfeli', 'franzbrötchen']):
            return 'Gipfeli', 'Brot & Gebäck'
        if any(w in t for w in ['toast', 'toastbrot', 'sandwichbrot']):
            return 'Toast', 'Brot & Gebäck'
        if any(w in t for w in ['baguette', 'ciabatta', 'fladenbrot', 'pita', 'naan']):
            return 'Baguette', 'Brot & Gebäck'

        bakery_words = [
            'brot', 'weißbrot', 'graubrot', 'vollkornbrot', 'roggenbrot', 'dinkelbrot',
            'mischbrot', 'knäckebrot', 'zwieback', 'blätterteig', 'pizzateig', 'hefeteig'
        ]
        if any(w in t for w in bakery_words):
            return 'Brot', 'Brot & Gebäck'

        # 10. Getreideprodukte (Icon: Nudeln / Reis / Mehl / Spaghetti / Penne / Haferflocken)
        if any(w in t for w in ['reis', 'basmatireis', 'jasminreis', 'milchreis', 'risottoreis', 'wildreis']):
            return 'Reis', 'Getreideprodukte'
        if any(w in t for w in ['mehl', 'weizenmehl', 'dinkelmehl', 'roggenmehl', 'vollkornmehl']):
            return 'Mehl', 'Getreideprodukte'
        if any(w in t for w in ['spaghetti']):
            return 'Spaghetti', 'Getreideprodukte'
        if any(w in t for w in ['penne', 'rigatoni', 'fusilli', 'farfalle', 'tagliatelle']):
            return 'Penne', 'Getreideprodukte'
        if any(w in t for w in ['haferflocken', 'haferkleie', 'müsli', 'muesli', 'müesli', 'granola', 'cornflakes', 'flakes']):
            return 'Haferflocken', 'Getreideprodukte'

        grain_words = ['nudeln', 'pasta', 'grieß', 'griess', 'polenta', 'couscous', 'bulgur', 'quinoa', 'hirse', 'buchweizen', 'tofu', 'gnocchi']
        if any(w in t for w in grain_words):
            return 'Nudeln', 'Getreideprodukte'

        # 11. Snacks & Süsswaren (Icon: Schokolade / Pommes Chips / Guetzli / Dessert)
        if any(w in t for w in ['chip', 'chips', 'kartoffelchips', 'tortilla', 'nachos', 'flips', 'erdnussflips', 'salzstangen', 'popcorn', 'snack']):
            return 'Pommes Chips', 'Snacks & Süsswaren'
        if any(w in t for w in ['keks', 'kekse', 'plätzchen', 'plaetzchen', 'cookie', 'cookies', 'waffel', 'waffeln', 'lebkuchen', 'guetzli']):
            return 'Guetzli', 'Snacks & Süsswaren'
        if any(w in t for w in ['pudding', 'dessert', 'panna cotta', 'muffin', 'muffins', 'donut', 'torte', 'kuchen']):
            return 'Dessert', 'Snacks & Süsswaren'

        snack_words = [
            'schoko', 'schokolade', 'praline', 'pralinen', 'gummi', 'gummibärchen',
            'fruchtgummi', 'bonbon', 'bonbons', 'drops', 'lakritz', 'toffee', 'karamell',
            'marshmallow', 'schokoriegel', 'müsliriegel', 'kaugummi', 'marzipan', 'nutella', 'nougat'
        ]
        if any(w in t for w in snack_words):
            return 'Schokolade', 'Snacks & Süsswaren'

        # 12. Früchte & Gemüse (Icon: Gemüse / Salat / Früchte / Äpfel / Bananen / Tomaten / Beeren)
        if any(w in t for w in ['beere', 'beeren', 'erdbeere', 'himbeere', 'blaubeere', 'heidelbeere', 'brombeere']):
            return 'Beeren', 'Früchte & Gemüse'
        if any(w in t for w in ['apfel', 'äpfel', 'aepfel']):
            return 'Äpfel', 'Früchte & Gemüse'
        if any(w in t for w in ['banane', 'bananen']):
            return 'Bananen', 'Früchte & Gemüse'
        if any(w in t for w in ['tomate', 'tomaten', 'cherrytomaten', 'cocktailtomaten']):
            return 'Tomaten', 'Früchte & Gemüse'
        if any(w in t for w in ['salat', 'kopfsalat', 'eisbergsalat', 'feldsalat', 'rucola']):
            return 'Salat', 'Früchte & Gemüse'

        fruit_veg = [
            'obst', 'früchte', 'fruechte', 'birne', 'birnen', 'orange', 'orangen', 'mandarine',
            'mandarinen', 'clementine', 'zitrone', 'zitronen', 'limette', 'limetten', 'grapefruit',
            'traube', 'trauben', 'weintrauben', 'pfirsich', 'nektarine', 'aprikose', 'pflaume',
            'melone', 'melonen', 'wassermelone', 'ananas', 'mango', 'kiwi', 'avocado', 'feige',
            'dattel', 'gemüse', 'gemuese', 'gurke', 'gurken', 'paprika', 'peperoni', 'chili',
            'zucchini', 'aubergine', 'kohl', 'blumenkohl', 'brokkoli', 'kohlrabi', 'karotte',
            'karotten', 'möhre', 'moehre', 'möhren', 'radieschen', 'sellerie', 'lauch', 'porree',
            'zwiebel', 'zwiebeln', 'knoblauch', 'kartoffel', 'kartoffeln', 'spargel', 'erbsen',
            'bohnen', 'pilz', 'pilze', 'champignons', 'kräuter', 'kraeuter', 'petersilie',
            'basilikum', 'schnittlauch', 'dill', 'ingwer'
        ]
        if any(w in t for w in fruit_veg) and not any(ex in t for ex in ['backerbsen', 'crouton']):
            return 'Gemüse', 'Früchte & Gemüse'

        # 13. Zutaten & Gewürze (Icon: Backpulver / Öl / Essig / Dip / Pasta Sauce / Nüsse / Senf / Ketchup)
        if any(w in t for w in ['hummus', 'humus', 'guacamole', 'tzatziki', 'zaziki', 'aioli', 'ajvar', 'chutney']):
            return 'Dip', 'Zutaten & Gewürze'
        if any(w in t for w in ['nuss', 'nüsse', 'nuesse', 'walnuss', 'haselnuss', 'cashew', 'mandeln', 'paranuss', 'pekannuss', 'macadamia']):
            return 'Nüsse', 'Zutaten & Gewürze'
        if any(w in t for w in ['öl', 'oel', 'olivenöl', 'rapsöl', 'speiseöl']):
            return 'Öl', 'Zutaten & Gewürze'
        if any(w in t for w in ['essig', 'balsamico']):
            return 'Essig', 'Zutaten & Gewürze'
        if any(w in t for w in ['sauce', 'soße', 'sosse', 'pesto', 'dip', 'tomatenmark']):
            if any(tom in t for tom in ['tomat', 'pomodoro', 'sugo']):
                return 'Tomatensauce', 'Zutaten & Gewürze'
            if 'braten' in t:
                return 'Bratensauce', 'Zutaten & Gewürze'
            if 'salat' in t:
                return 'Salatsauce', 'Zutaten & Gewürze'
            return 'Pasta Sauce', 'Zutaten & Gewürze'
        if any(w in t for w in ['ketchup']):
            return 'Ketchup', 'Zutaten & Gewürze'
        if any(w in t for w in ['senf']):
            return 'Senf', 'Zutaten & Gewürze'

        spice_words = [
            'salz', 'pfeffer', 'zucker', 'vanille', 'zimt', 'paprikapulver', 'curry',
            'gewürz', 'gewuerz', 'gewürze', 'brühe', 'bouillon', 'hefe', 'backpulver',
            'natron', 'gelatine', 'glasur', 'streusel', 'backmischung', 'mayo', 'mayonnaise',
            'remoulade', 'chia', 'leinsamen', 'sesam', 'kerne', 'kokosmilch', 'honig', 'marmelade',
            'konfitüre', 'ahornsirup'
        ]
        if any(w in t for w in spice_words) and not any(ex in t for ex in ['brezel', 'stangen', 'chips', 'erdnuss', 'mandeln', 'cashew']):
            return 'Backpulver', 'Zutaten & Gewürze'

        return None, None

    def resolve_icon_and_section(self, item_name: str, catalog_sections: dict[str, Any] | None = None) -> tuple[str | None, str | None]:
        """Resolve the most suitable Bring! catalog icon and category section for an item."""
        if not item_name:
            return None, None

        if catalog_sections is None:
            catalog_sections = {}

        low = item_name.lower().strip()

        fallback_sections = {
            'kekse': 'Snacks & Süsswaren', 'schokolade': 'Snacks & Süsswaren',
            'chips': 'Snacks & Süsswaren', 'pommes chips': 'Snacks & Süsswaren',
            'waffeln': 'Snacks & Süsswaren', 'süssigkeiten': 'Snacks & Süsswaren',
            'nougatcreme': 'Snacks & Süsswaren', 'guetzli': 'Snacks & Süsswaren',
            'plätzchen': 'Snacks & Süsswaren', 'brezeln': 'Snacks & Süsswaren',
            'bier': 'Getränke & Tabak', 'wein': 'Getränke & Tabak', 'rotwein': 'Getränke & Tabak', 'weisswein': 'Getränke & Tabak',
            'cola': 'Getränke & Tabak', 'limonade': 'Getränke & Tabak', 'fruchtsaft': 'Getränke & Tabak',
            'apfelsaft': 'Getränke & Tabak', 'orangensaft': 'Getränke & Tabak', 'smoothie': 'Getränke & Tabak',
            'energy drink': 'Getränke & Tabak', 'wasser': 'Getränke & Tabak',
            'mineralwasser': 'Getränke & Tabak', 'eistee': 'Getränke & Tabak', 'tee': 'Getränke & Tabak',
            'kaffee': 'Zutaten & Gewürze', 'kaffeekapseln': 'Zutaten & Gewürze', 'kaffeepads': 'Zutaten & Gewürze',
            'milch': 'Milch & Käse', 'soya milch': 'Milch & Käse', 'käse': 'Milch & Käse', 'butter': 'Milch & Käse',
            'joghurt': 'Milch & Käse', 'quark': 'Milch & Käse', 'sahne': 'Milch & Käse',
            'rahm': 'Milch & Käse', 'eier': 'Milch & Käse', 'fondue': 'Milch & Käse', 'mozzarella': 'Milch & Käse',
            'fleisch': 'Fleisch & Fisch', 'wurst': 'Fleisch & Fisch', 'fisch': 'Fleisch & Fisch',
            'schinken': 'Fleisch & Fisch', 'hackfleisch': 'Fleisch & Fisch', 'schnitzel': 'Fleisch & Fisch',
            'steak': 'Fleisch & Fisch', 'lachs': 'Fleisch & Fisch', 'thunfisch': 'Fleisch & Fisch',
            'poulet': 'Fleisch & Fisch', 'pouletbrüstli': 'Fleisch & Fisch', 'hähnchen': 'Fleisch & Fisch',
            'rindsgeschnetzeltes': 'Fleisch & Fisch', 'aufschnitt': 'Fleisch & Fisch',
            'brot': 'Brot & Gebäck', 'brötchen': 'Brot & Gebäck', 'toast': 'Brot & Gebäck',
            'baguette': 'Brot & Gebäck', 'gipfeli': 'Brot & Gebäck', 'croissant': 'Brot & Gebäck',
            'muffins': 'Brot & Gebäck', 'kuchen': 'Snacks & Süsswaren', 'torte': 'Snacks & Süsswaren',
            'lebkuchen': 'Snacks & Süsswaren', 'dessert': 'Snacks & Süsswaren',
            'pizza': 'Fertig- & Tiefkühlprodukte', 'pommes': 'Fertig- & Tiefkühlprodukte',
            'pommes frites': 'Fertig- & Tiefkühlprodukte', 'glacé': 'Fertig- & Tiefkühlprodukte',
            'glace': 'Fertig- & Tiefkühlprodukte', 'eis': 'Fertig- & Tiefkühlprodukte',
            'gemüse gefroren': 'Fertig- & Tiefkühlprodukte',
            'fischstäbli': 'Fertig- & Tiefkühlprodukte', 'fischstäbchen': 'Fertig- & Tiefkühlprodukte',
            'nudeln': 'Getreideprodukte', 'reis': 'Getreideprodukte', 'spaghetti': 'Getreideprodukte',
            'penne': 'Getreideprodukte', 'mehl': 'Getreideprodukte', 'haferflocken': 'Getreideprodukte',
            'müesli': 'Getreideprodukte',
            'öl': 'Zutaten & Gewürze', 'essig': 'Zutaten & Gewürze', 'gewürze': 'Zutaten & Gewürze',
            'backpulver': 'Zutaten & Gewürze', 'hefe': 'Zutaten & Gewürze', 'paniermehl': 'Zutaten & Gewürze',
            'baumnüsse': 'Zutaten & Gewürze', 'walnüsse': 'Zutaten & Gewürze', 'haselnüsse': 'Zutaten & Gewürze',
            'nüsse': 'Zutaten & Gewürze', 'senf': 'Zutaten & Gewürze', 'ketchup': 'Zutaten & Gewürze',
            'dip': 'Zutaten & Gewürze', 'pelati': 'Zutaten & Gewürze', 'dosentomaten': 'Zutaten & Gewürze',
            'tomatenmark': 'Zutaten & Gewürze', 'pasta sauce': 'Zutaten & Gewürze', 'tomatensauce': 'Zutaten & Gewürze',
            'bratensauce': 'Zutaten & Gewürze', 'salatsauce': 'Zutaten & Gewürze', 'sauce': 'Zutaten & Gewürze',
            'speisestärke': 'Zutaten & Gewürze', 'konfitüre': 'Snacks & Süsswaren',
            'kräuter': 'Früchte & Gemüse', 'salat': 'Früchte & Gemüse', 'obst': 'Früchte & Gemüse', 'früchte': 'Früchte & Gemüse',
            'gemüse': 'Früchte & Gemüse', 'tomaten': 'Früchte & Gemüse', 'äpfel': 'Früchte & Gemüse',
            'apfel': 'Früchte & Gemüse', 'bananen': 'Früchte & Gemüse', 'beeren': 'Früchte & Gemüse',
            'erdbeeren': 'Früchte & Gemüse', 'kartoffeln': 'Früchte & Gemüse', 'pilze': 'Früchte & Gemüse',
            'karotten': 'Früchte & Gemüse', 'zwiebeln': 'Früchte & Gemüse', 'gurke': 'Früchte & Gemüse',
            'peperoni': 'Früchte & Gemüse', 'paprika': 'Früchte & Gemüse', 'peperoncini': 'Früchte & Gemüse',
            'zucchetti': 'Früchte & Gemüse', 'zucchini': 'Früchte & Gemüse',
            'geschirrtabs': 'Haushalt & Gesundheit', 'geschirrsalz': 'Haushalt & Gesundheit',
            'müllsäcke': 'Haushalt & Gesundheit', 'abfallsäcke': 'Haushalt & Gesundheit',
            'waschmittel': 'Haushalt & Gesundheit', 'spülmittel': 'Haushalt & Gesundheit', 'weichspüler': 'Haushalt & Gesundheit',
            'backpapier': 'Haushalt & Gesundheit', 'schwamm': 'Haushalt & Gesundheit',
            'haushaltspapier': 'Haushalt & Gesundheit', 'küchenrolle': 'Haushalt & Gesundheit', 'putzmittel': 'Haushalt & Gesundheit',
            'taschentücher': 'Pflege & Gesundheit', 'zahnpasta': 'Pflege & Gesundheit',
            'zahnbürsten': 'Pflege & Gesundheit', 'shampoo': 'Pflege & Gesundheit',
            'duschmittel': 'Pflege & Gesundheit', 'seife': 'Pflege & Gesundheit',
            'rasierklingen': 'Pflege & Gesundheit', 'rasierer': 'Pflege & Gesundheit', 'windeln': 'Pflege & Gesundheit',
            'wc-papier': 'Pflege & Gesundheit', 'toilettenpapier': 'Pflege & Gesundheit',
            'hundefutter': 'Tierbedarf', 'katzenfutter': 'Tierbedarf', 'katzenstreu': 'Tierbedarf',
            'hundesnack': 'Tierbedarf', 'katzensnack': 'Tierbedarf', 'vogelfutter': 'Tierbedarf', 'fischfutter': 'Tierbedarf',
            'schrauben': 'Baumarkt & Garten', 'nägel': 'Baumarkt & Garten', 'gartenwerkzeug': 'Baumarkt & Garten',
            'blumenerde': 'Baumarkt & Garten', 'pflanzen': 'Baumarkt & Garten', 'blumen': 'Haushalt & Gesundheit'
        }

        def _get_sec(icon_id: str) -> str:
            if not icon_id:
                return ''
            i_low = icon_id.lower()
            if i_low in catalog_sections:
                val = catalog_sections[i_low]
                return val[1] if isinstance(val, (list, tuple)) else str(val)
            if i_low in fallback_sections:
                return fallback_sections[i_low]
            _, h_sec = self.resolve_category_heuristic(i_low)
            return h_sec or ''

        def _resolve_target(target_name: str) -> tuple[str, str]:
            t_low = target_name.lower()
            if t_low in catalog_sections:
                val = catalog_sections[t_low]
                icon = val[0] if isinstance(val, (list, tuple)) else target_name
                sec = val[1] if isinstance(val, (list, tuple)) else str(val)
                return icon, sec
            if t_low in self.cat_head_nouns:
                head_icon = self.cat_head_nouns[t_low]
                return head_icon, _get_sec(head_icon)
            return target_name, _get_sec(target_name)

        # 1. Exact match in catalog sections
        if low in catalog_sections:
            val = catalog_sections[low]
            icon = val[0] if isinstance(val, (list, tuple)) else item_name
            sec = val[1] if isinstance(val, (list, tuple)) else str(val)
            return icon, sec

        # 1b. Frozen / TK items keep section Fertig- & Tiefkühlprodukte with specific inner icon
        m_tk = re.match(r'^(?:tk|tiefkühl|tiefkuehl|tiefgekühlt(?:e|er|es|en)?)\s+(.+)$', low)
        if m_tk:
            inner = m_tk.group(1).strip()
            if inner and inner != low:
                inner_icon, _ = self.resolve_icon_and_section(inner, catalog_sections)
                return inner_icon or 'Gemüse gefroren', 'Fertig- & Tiefkühlprodukte'

        # 2. Number variants in catalog sections (singular / plural)
        for v in self._generate_number_variants(low):
            if v in catalog_sections:
                val = catalog_sections[v]
                icon = val[0] if isinstance(val, (list, tuple)) else v.capitalize()
                sec = val[1] if isinstance(val, (list, tuple)) else str(val)
                return icon, sec

        # 3. Canonical synonyms
        if low in self.bring_canonical_synonyms:
            canon_name, _ = self.bring_canonical_synonyms[low]
            return _resolve_target(canon_name)
        for v in self._generate_number_variants(low):
            if v in self.bring_canonical_synonyms:
                canon_name, _ = self.bring_canonical_synonyms[v]
                return _resolve_target(canon_name)

        # 4. Direct head nouns match
        if low in self.cat_head_nouns:
            target_cat = self.cat_head_nouns[low]
            return target_cat, _get_sec(target_cat)
        for v in self._generate_number_variants(low):
            if v in self.cat_head_nouns:
                target_cat = self.cat_head_nouns[v]
                return target_cat, _get_sec(target_cat)

        # 5. Unambiguous brand categories
        low_norm = low.replace('-', ' ')
        if low in self.unambiguous_brand_categories:
            cat_icon, _ = self.unambiguous_brand_categories[low]
            return cat_icon, _get_sec(cat_icon)
        if low_norm in self.unambiguous_brand_categories:
            cat_icon, _ = self.unambiguous_brand_categories[low_norm]
            return cat_icon, _get_sec(cat_icon)

        # 6. Longest compound suffix match across cat_head_nouns and catalog_sections
        best_match: tuple[int, int, str, str] | None = None
        for suffix, target_cat in self.cat_head_nouns.items():
            if low.endswith(suffix) and len(low) > len(suffix) + 1:
                if suffix == 'eis' and (low.endswith('reis') or low.endswith('fleisch') or low.endswith('speis') or low.endswith('kreis') or low.endswith('gleis')):
                    continue
                if suffix in ('erbsen', 'erbse') and 'backerbsen' in low:
                    continue
                resolved_cat = target_cat
                if resolved_cat == 'Tomatensauce':
                    if 'braten' in low:
                        resolved_cat = 'Bratensauce'
                    elif 'salat' in low:
                        resolved_cat = 'Salatsauce'
                    elif not any(tom in low for tom in ['tomat', 'pomodoro', 'sugo']):
                        resolved_cat = 'Pasta Sauce'
                candidate = (len(suffix), 1, resolved_cat, _get_sec(resolved_cat))
                if best_match is None or candidate[:2] > best_match[:2]:
                    best_match = candidate

        for cat_k, cat_val in catalog_sections.items():
            if len(cat_k) >= 4 and not cat_k.isdigit() and low.endswith(cat_k) and len(low) > len(cat_k) + 1:
                if cat_k == 'eis' and (low.endswith('reis') or low.endswith('fleisch') or low.endswith('speis') or low.endswith('kreis') or low.endswith('gleis')):
                    continue
                if cat_k in ('erbsen', 'erbse') and 'backerbsen' in low:
                    continue
                icon = cat_val[0] if isinstance(cat_val, (list, tuple)) else cat_k.capitalize()
                sec = cat_val[1] if isinstance(cat_val, (list, tuple)) else str(cat_val)
                candidate = (len(cat_k), 0, icon, sec)
                if best_match is None or candidate[:2] > best_match[:2]:
                    best_match = candidate

        if best_match is not None:
            return best_match[2], best_match[3]

        # 7. Grain style match (e.g. Vollkorntoast -> Toast)
        for prefix in self.grain_style_prefixes:
            if low.startswith(prefix) and len(low) > len(prefix) + 2:
                rest = low[len(prefix):].strip()
                if rest in self.cat_head_nouns:
                    icon = self.cat_head_nouns[rest]
                    return icon, _get_sec(icon)
                if rest in catalog_sections:
                    val = catalog_sections[rest]
                    icon = val[0] if isinstance(val, (list, tuple)) else rest.capitalize()
                    return icon, _get_sec(icon)
                for v in self._generate_number_variants(rest):
                    if v in catalog_sections:
                        val = catalog_sections[v]
                        icon = val[0] if isinstance(val, (list, tuple)) else v.capitalize()
                        return icon, _get_sec(icon)

        # 8. Word boundary match (e.g. Dr. Oetker Backmischung -> Backmischung -> Backpulver)
        words = [w.strip() for w in re.split(r'[\s\-_]+', low) if w.strip()]
        for w in words:
            if w in self.unambiguous_brand_categories:
                cat_icon, _ = self.unambiguous_brand_categories[w]
                return cat_icon, _get_sec(cat_icon)
            if w in self.cat_head_nouns:
                icon = self.cat_head_nouns[w]
                return icon, _get_sec(icon)
            if w in catalog_sections:
                val = catalog_sections[w]
                icon = val[0] if isinstance(val, (list, tuple)) else w.capitalize()
                return icon, _get_sec(icon)
            for v in self._generate_number_variants(w):
                if v in self.cat_head_nouns:
                    icon = self.cat_head_nouns[v]
                    return icon, _get_sec(icon)
                if v in catalog_sections:
                    val = catalog_sections[v]
                    icon = val[0] if isinstance(val, (list, tuple)) else v.capitalize()
                    return icon, _get_sec(icon)
            for suffix, target_cat in sorted(self.cat_head_nouns.items(), key=lambda x: len(x[0]), reverse=True):
                if w.endswith(suffix) and len(w) > len(suffix) + 1:
                    if suffix == 'eis' and (w.endswith('reis') or w.endswith('fleisch') or w.endswith('speis')):
                        continue
                    return target_cat, _get_sec(target_cat)

        # 9. Universal category heuristic fallback across all 13 Bring! categories
        cat_icon, cat_sec = self.resolve_category_heuristic(low)
        if cat_icon and cat_sec:
            return cat_icon, cat_sec
        for w in words:
            cat_icon, cat_sec = self.resolve_category_heuristic(w)
            if cat_icon and cat_sec:
                return cat_icon, cat_sec

        return None, None

    def resolve_removal_target(self, item_name: str, active_item_names: list[str]) -> str:
        """Resolve a spoken item name to a matching active Bring! list item for removal."""
        if not item_name or not active_item_names:
            return item_name
        p_low = item_name.lower().strip()
        # 1. Exact match
        for act in active_item_names:
            if act.lower().strip() == p_low:
                return act
        # 2. Compact / is_item_match
        for act in active_item_names:
            if is_item_match(item_name, act):
                return act
        # 3. Brand match (e.g. "Gustavo Gusto" / "Gustavo" -> "Gustavo Gusto Pizza")
        brand_disp = self.brand_map.get(p_low)
        if brand_disp:
            brand_matches = [act for act in active_item_names if brand_disp.lower() in act.lower()]
            if len(brand_matches) == 1:
                return brand_matches[0]
        # 4. Word subset match (e.g. "Pizza" -> "Gustavo Gusto Pizza" if only one pizza on list)
        word_matches = [act for act in active_item_names if p_low in act.lower().split()]
        if len(word_matches) == 1:
            return word_matches[0]
        return item_name

    def parse_items(self, raw_text: str, catalog_names: list[str]) -> list[dict[str, str]]:
        if not raw_text or not isinstance(raw_text, str):
            return []

        norm = self.normalize_spoken_german(raw_text)
        cleaned = self.strip_command_phrases(norm)
        if not cleaned:
            return []

        common_stt_typos = {
            'bankmischung': 'backmischung',
            'backwäsche': 'backmischung',
            'backwaesche': 'backmischung',
            'bunt': 'bund'
        }
        for typo, repl in common_stt_typos.items():
            cleaned = re.sub(rf'\b{typo}\b', repl, cleaned, flags=re.IGNORECASE)

        # STT drops "auf" in cold-cut compounds: "Schinkenschnitt" -> "Schinkenaufschnitt".
        # Never rewrite on removal, so a wrongly added item can still be deleted by its exact name.
        if detect_operation(raw_text) != 'TO_RECENTLY':
            cleaned = re.sub(
                r'\b(schinken|wurst|käse|kaese|salami|puten|geflügel|gefluegel|fleisch)schnitt\b',
                r'\1aufschnitt',
                cleaned,
                flags=re.IGNORECASE,
            )

        # Only map STT mishearing "Küche" -> "Kiste" in crate/beverage context, never standalone "Küche"
        cleaned = re.sub(r'\b(\d+(?:[.,]\d+)?)\s+küche\b', r'\1 kiste', cleaned, flags=re.IGNORECASE)
        bev_words_pat = '|'.join(sorted(self.beverage_brands | self.beverage_nouns, key=len, reverse=True))
        cleaned = re.sub(rf'\bküche\s+(?=(?:{bev_words_pat})\b)', 'kiste ', cleaned, flags=re.IGNORECASE)

        cleaned_low = cleaned.lower()
        for cat in catalog_names:
            clow = cat.lower()
            if clow == cleaned_low or clow.replace(" ", "") == cleaned_low.replace(" ", ""):
                return [{'name': cat, 'specification': ''}]

        first_split = re.split(r'\s+(?:und|sowie|\+)\s+|,\s*', cleaned, flags=re.IGNORECASE)

        split_pattern = rf'(?<=[a-zA-ZäöüÄÖÜß])\s+(?=\d+(?:[.,]\d+)?\s+(?:(?:{self.units_pattern})\s+)[a-zA-ZäöüÄÖÜß]+|\d+(?:[.,]\d+)?\s+(?!(?:{self.units_pattern})\b)[a-zA-ZäöüÄÖÜß]+)'
        split_regex_smart = re.compile(split_pattern, re.IGNORECASE)

        chunks = []
        for fs in first_split:
            fs = fs.strip()
            if not fs:
                continue
            splits = split_regex_smart.split(fs)
            chunks.extend([s.strip() for s in splits if s.strip()])

        items = []
        for chunk in chunks:
            sub_items = self.smart_split_consecutive(chunk, catalog_names)
            for sub in sub_items:
                name, spec = self.extract_specification(sub)
                if not name:
                    continue
                low_name = name.lower().strip()


                low_name = name.lower().strip()
                catalog_lows = {c.lower() for c in catalog_names}
                if low_name not in catalog_lows and low_name in self.bring_canonical_synonyms:
                    canon_name, canon_spec = self.bring_canonical_synonyms[low_name]
                    final_name = canon_name
                    final_spec = f"{spec} {canon_spec}".strip() if spec else canon_spec
                else:
                    final_name = self.match_catalog_name(name, catalog_names)
                    final_spec = spec
                if self.is_valid_grocery_item(final_name, catalog_names):
                    items.append({'name': final_name, 'specification': final_spec})

        deduped = {}
        for item in items:
            name = item['name']
            spec = item.get('specification', '').strip()
            if name not in deduped:
                deduped[name] = spec
            else:
                existing_spec = deduped[name]
                if not existing_spec and spec:
                    deduped[name] = spec
                elif existing_spec and spec and spec.lower() not in existing_spec.lower():
                    deduped[name] = f"{existing_spec} {spec}".strip()

        return [{'name': k, 'specification': v} for k, v in deduped.items()]

def detect_operation(raw_text: str) -> str:
    """Detect if items should be added or removed."""
    low = raw_text.lower()
    delete_words = [
        'lösch', 'lösche', 'entfern', 'entferne', 'streich', 'streiche',
        'nimm', 'runter', 'weg', 'löschen', 'entfernen', 'streichen',
        'abhak', 'abgehakt', 'erledigt', 'gekauft'
    ]
    for w in delete_words:
        if w in low:
            return 'TO_RECENTLY'
    if ('hak' in low or 'hake' in low) and ('ab' in low or 'weg' in low):
        return 'TO_RECENTLY'
    return 'TO_PURCHASE'

def is_voice_question(raw_text: str) -> bool:
    """Check if the spoken phrase is an inquiry or non-shopping command rather than an intent."""
    raw = raw_text.lower().strip()
    return raw.startswith(('was ', 'wie ', 'wo ', 'wann ', 'warum ', 'wieso ', 'weshalb ', 'wer ', 'welche ', 'ist ', 'sind ', 'gibt ', 'hast ', 'kannst ', 'lies ', 'zeige ', 'öffne ', 'starte ', 'spiel ', 'stelle ', 'stell ')) or raw.endswith('?')

def has_shopping_intent(raw_text: str) -> bool:
    """Check if the phrase contains intent keywords for grocery list operations."""
    raw = raw_text.lower().strip()
    return (
        'einkaufsliste' in raw or 'einkaufszettel' in raw or 'bring liste' in raw or 'bringliste' in raw
        or 'auf die liste' in raw or 'auf den zettel' in raw or 'von der liste' in raw or 'von dem zettel' in raw or 'von meiner liste' in raw
        or any(w in raw for w in ['entfernen', 'entferne', 'löschen', 'lösche', 'streichen', 'streiche', 'abhaken', 'abgehakt', 'erledigt'])
        or raw.startswith(('setze ', 'setz ', 'packe ', 'pack ', 'schreibe ', 'schreib ', 'füge ', 'füg ', 'hake ', 'hak ', 'nimm ', 'lösche ', 'lösch ', 'entferne ', 'entfern ', 'streiche ', 'streich ', 'kaufe ', 'kauf ', 'wir brauchen noch ', 'wir benötigen noch '))
    )

def is_item_match(amazon_summary: str, bring_formatted: str) -> bool:
    """Check if an Amazon todo item matches a Bring formatted item with smart equivalence."""
    a = amazon_summary.strip()
    b = bring_formatted.strip()
    if not a or not b:
        return False

    a_low = a.lower()
    b_low = b.lower()

    # 1. Exact or case-insensitive match
    if a_low == b_low:
        return True

    # 2. Compact string match (ignores whitespace, dashes, parentheses)
    clean_a = re.sub(r'[\s\(\),.\-_/]', '', a_low)
    clean_b = re.sub(r'[\s\(\),.\-_/]', '', b_low)
    if clean_a and clean_a == clean_b:
        return True

    # 3. Word set match (order-independent words)
    words_a = set(re.sub(r'[\(\),.\-_/]', ' ', a_low).split())
    words_b = set(re.sub(r'[\(\),.\-_/]', ' ', b_low).split())
    if words_a and words_a == words_b:
        return True

    # 4. Inverted 2-word compound match (e.g. "Toast Vollkorn" vs "Vollkorntoast")
    words_clean_a = re.sub(r'[\(\),.\-_/]', ' ', a_low).split()
    words_clean_b = re.sub(r'[\(\),.\-_/]', ' ', b_low).split()
    if len(words_clean_a) == 2 and len(words_clean_b) == 1:
        if f"{words_clean_a[1]}{words_clean_a[0]}" == clean_b or f"{words_clean_a[0]}{words_clean_a[1]}" == clean_b:
            return True
    if len(words_clean_b) == 2 and len(words_clean_a) == 1:
        if f"{words_clean_b[1]}{words_clean_b[0]}" == clean_a or f"{words_clean_b[0]}{words_clean_b[1]}" == clean_a:
            return True

    # 5. Specification permutation & compound matching
    # e.g., Bring: "Spaghetti (Vollkorn)" vs Amazon: "Vollkornspaghetti" or "Vollkorn Spaghetti"
    spec_match_b = re.match(r'^(.*?)\s*\((.*?)\)$', b)
    if spec_match_b:
        name = spec_match_b.group(1).strip().lower()
        spec = spec_match_b.group(2).strip().lower()
        variants = {
            f"{spec} {name}",
            f"{name} {spec}",
            f"{spec}{name}",
            f"{name}{spec}",
        }
        clean_variants = {re.sub(r'[\s\-_]', '', v) for v in variants}
        if a_low in variants or clean_a in clean_variants:
            return True

    spec_match_a = re.match(r'^(.*?)\s*\((.*?)\)$', a)
    if spec_match_a:
        name = spec_match_a.group(1).strip().lower()
        spec = spec_match_a.group(2).strip().lower()
        variants = {
            f"{spec} {name}",
            f"{name} {spec}",
            f"{spec}{name}",
            f"{name}{spec}",
        }
        clean_variants = {re.sub(r'[\s\-_]', '', v) for v in variants}
        if b_low in variants or clean_b in clean_variants:
            return True

    return False
