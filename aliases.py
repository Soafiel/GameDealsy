import difflib
import re

ALIASES = {
    "dbd": "dead by daylight", "lol": "league of legends", "tft": "teamfight tactics",
    "cs": "counter-strike", "cs2": "counter-strike 2", "csgo": "counter-strike global offensive",
    "gta": "grand theft auto", "gta5": "grand theft auto v", "gtav": "grand theft auto v",
    "rdr": "red dead redemption", "rdr2": "red dead redemption 2", "cod": "call of duty",
    "wz": "warzone", "bf": "battlefield", "wow": "world of warcraft", "ow": "overwatch",
    "ow2": "overwatch 2", "r6": "rainbow six", "r6s": "rainbow six siege", "tf2": "team fortress 2",
    "l4d": "left 4 dead", "l4d2": "left 4 dead 2", "poe": "path of exile", "ac": "assassin's creed",
    "hl": "half-life", "hl2": "half-life 2", "bg3": "baldur's gate 3", "botw": "breath of the wild",
    "totk": "tears of the kingdom", "sc2": "starcraft 2", "d3": "diablo iii", "d4": "diablo iv",
    "fo4": "fallout 4", "fnv": "fallout new vegas", "nfs": "need for speed", "mc": "minecraft",
    "fh5": "forza horizon 5", "ds3": "dark souls iii", "er": "elden ring", "hk": "hollow knight",
    "rl": "rocket league", "fm": "football manager", "eft": "escape from tarkov",
    "aoe": "age of empires", "aoe2": "age of empires ii", "kcd": "kingdom come deliverance",
    "nms": "no man's sky", "valo": "valorant", "psn": "playstation", "ps": "playstation", "gi": "genshin",
    "cp": "call of duty points", "fc": "ea fc",
    "rp": "riot points", "vp": "valorant points", "vb": "v-bucks", "vbucks": "v-bucks",
}

POPULAR_TITLES = [
    "League of Legends", "Valorant", "Counter-Strike 2", "Cyberpunk 2077",
    "The Witcher 3: Wild Hunt", "Elden Ring", "Red Dead Redemption 2",
    "Grand Theft Auto V", "Baldur's Gate 3", "Minecraft", "Fortnite",
    "Apex Legends", "Overwatch 2", "Rocket League", "EA Sports FC 25",
    "Call of Duty", "World of Warcraft", "Diablo IV", "Path of Exile 2",
    "Genshin Impact", "Honkai: Star Rail", "Zenless Zone Zero", "Roblox",
    "Brawl Stars", "Rainbow Six Siege", "Dead by Daylight", "Helldivers 2",
    "Kingdom Come: Deliverance II", "Hogwarts Legacy", "Starfield",
    "Fallout 4", "Forza Horizon 5", "Hollow Knight", "Terraria",
    "Riot Points", "Valorant Points", "V-Bucks", "Robux",
    "Steam Wallet", "PlayStation Store", "Xbox Game Pass", "Discord Nitro",
]

_WORD_VOCAB = sorted({w.lower() for title in POPULAR_TITLES for w in re.findall(r"[a-zA-Z]{4,}", title)})


def expand(query):
    return re.sub(r"[\w'-]+", lambda m: ALIASES.get(m.group(0).lower(), m.group(0)), query)


def fuzzy_suggestions(query: str, kind: str = "games", limit: int = 3) -> list[str]:
    clean = query.strip()
    if len(clean) < 3:
        return []
    out: list[str] = []
    tokens = re.findall(r"[a-zA-Z0-9'-]+", clean)
    rebuilt = []
    changed = False
    for tok in tokens:
        low = tok.lower()
        if low in ALIASES:
            rebuilt.append(ALIASES[low])
            changed = True
            continue
        if len(low) >= 4 and low not in _WORD_VOCAB:
            matches = difflib.get_close_matches(low, _WORD_VOCAB, n=1, cutoff=0.72)
            if matches:
                rebuilt.append(matches[0])
                changed = True
                continue
        rebuilt.append(tok)
    if changed:
        candidate = " ".join(rebuilt).title()
        if candidate.lower() != clean.lower():
            out.append(candidate)

    for m in difflib.get_close_matches(clean, POPULAR_TITLES, n=limit, cutoff=0.58):
        if m.lower() != clean.lower() and m not in out:
            out.append(m)
    return out[:limit]
