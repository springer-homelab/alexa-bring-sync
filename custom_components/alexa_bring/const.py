"""Constants for the Alexa-Bring! Sync integration."""

DOMAIN = "alexa_bring"
CONF_LIST_NAME = "list_name"

API_BASE = "https://api.getbring.com/rest"
API_KEY = "cof4Nc6D8saplXjE3h3HXqHH8m7VU2i1Gs0g85Sp"
CLIENT = "android"
APPLICATION = "bring"
COUNTRY = "DE"

# Services
SERVICE_SYNC_TEXT = "sync_spoken_text"
ATTR_SPOKEN_TEXT = "spoken_text"

# Config Flow keys
CONF_MEDIA_PLAYERS = "media_players"
CONF_TODO_LIST = "todo_list"


def normalize_bring_icon_id(icon: str) -> str:
    """Normalize an icon identifier according to Bring!'s CDN specifications."""
    if not icon:
        return icon
    replacements = {
        '\\s': '_',
        ' ': '_',
        '-': '_',
        '!': '',
        'ä': 'ae', 'Ä': 'Ae',
        'ö': 'oe', 'Ö': 'Oe',
        'ü': 'ue', 'Ü': 'Ue',
        'ß': 'ss',
        'é': 'e', 'É': 'E',
        'è': 'e', 'È': 'E',
        'ê': 'e', 'Ê': 'E',
        'á': 'a', 'Á': 'A',
        'à': 'a', 'À': 'A',
    }
    res = icon
    for old, new in replacements.items():
        res = res.replace(old, new)
    return res
