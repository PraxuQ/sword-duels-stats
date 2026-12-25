"""Sword Duels: Live-Statistik als Discord-Embed.

Postet einmal ein Embed und bearbeitet danach immer dieselbe Nachricht.
Braucht nur Python 3.8+, keine weiteren Pakete.

Umgebungsvariablen:
  WEBHOOK_URL       Webhook des Discord-Channels (geheim halten!)
  MESSAGE_ID        optional: ID einer schon vom Webhook geposteten Nachricht
  INTERVAL_SECONDS  optional: Abstand der Updates, Standard 300, mindestens 60
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# Fester Name: Roblox liefert "[Title Unavailable]", solange das Spiel nicht eingestuft ist.
GAME_NAME = "Sword Duels"
UNIVERSE_ID = 10794470864
GROUP_ID = 355845642

GAMES_API = os.getenv("GAMES_API", "https://games.roblox.com")
GROUPS_API = os.getenv("GROUPS_API", "https://groups.roblox.com")
THUMBS_API = os.getenv("THUMBS_API", "https://thumbnails.roblox.com")

STATE_FILE = Path(__file__).with_name("game_stats_message.txt")


def request(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json",
        "User-Agent": "SwordDuelsStats/1.0",
    })
    with urllib.request.urlopen(req, timeout=20) as res:
        raw = res.read()
    return json.loads(raw) if raw else None


def optional(func):
    """Nebenwerte dürfen fehlen, ohne dass das ganze Update ausfällt."""
    try:
        return func()
    except (OSError, ValueError, KeyError, IndexError, TypeError) as err:
        print(f"Nebenwert fehlt: {type(err).__name__}", flush=True)
        return None


def number(value):
    return "–" if value is None else f"{value:,}"


def build_embed():
    game = request(f"{GAMES_API}/v1/games?universeIds={UNIVERSE_ID}")["data"][0]
    votes = optional(lambda: request(
        f"{GAMES_API}/v1/games/votes?universeIds={UNIVERSE_ID}")["data"][0])
    members = optional(lambda: request(
        f"{GROUPS_API}/v1/groups/{GROUP_ID}")["memberCount"])
    icon = optional(lambda: request(
        f"{THUMBS_API}/v1/games/icons?universeIds={UNIVERSE_ID}"
        "&size=256x256&format=Png")["data"][0]["imageUrl"])

    rating = "–"
    if votes:
        total = votes["upVotes"] + votes["downVotes"]
        if total:
            rating = f"{votes['upVotes'] / total:.0%} ({number(votes['upVotes'])})"

    fields = [
        ("Playing now", number(game.get("playing"))),
        ("Visits", number(game.get("visits"))),
        ("Favorites", number(game.get("favoritedCount"))),
        ("Likes", rating),
        ("Group members", number(members)),
    ]
    embed = {
        "title": f"{GAME_NAME} | Game Stats",
        "url": f"https://www.roblox.com/games/{game['rootPlaceId']}",
        "color": 0xD7263D,
        "fields": [{"name": n, "value": v, "inline": True} for n, v in fields],
        "footer": {"text": "Last update"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if icon:
        embed["thumbnail"] = {"url": icon}
    return embed


def link_buttons(game_url):
    return [{"type": 1, "components": [
        {"type": 2, "style": 5, "label": f"Play {GAME_NAME}",
         "url": game_url},
        {"type": 2, "style": 5, "label": "Join our Group",
         "url": f"https://www.roblox.com/communities/{GROUP_ID}"},
    ]}]


def load_message_id():
    if STATE_FILE.exists():
        return STATE_FILE.read_text().strip() or None
    return os.getenv("MESSAGE_ID") or None


def publish(webhook, message_id, embed):
    body = {
        "embeds": [embed],
        "components": link_buttons(embed["url"]),
        "allowed_mentions": {"parse": []},
    }
    if message_id:
        try:
            request(f"{webhook}/messages/{message_id}?with_components=true", "PATCH", body)
            return message_id
        except urllib.error.HTTPError as err:
            # 10008 = Nachricht gelöscht. Alles andere nicht neu posten.
            if err.code != 404 or b"10008" not in err.read():
                raise
    message_id = request(f"{webhook}?wait=true&with_components=true", "POST", body)["id"]
    STATE_FILE.write_text(message_id)
    print(f"Neue Nachricht gepostet: {message_id}", flush=True)
    return message_id


def main():
    webhook = os.getenv("WEBHOOK_URL", "").strip().split("?")[0].rstrip("/")
    if not webhook:
        sys.exit("WEBHOOK_URL fehlt.")
    interval = max(60, int(os.getenv("INTERVAL_SECONDS", "300")))
    message_id = load_message_id()
    run_once = os.getenv("RUN_ONCE") == "1"
    failures = 0
    while True:
        wait = interval
        try:
            message_id = publish(webhook, message_id, build_embed())
            print("Aktualisiert.", flush=True)
            if run_once:
                return
        except urllib.error.HTTPError as err:
            # Keine URL ausgeben, sie enthält das Webhook-Geheimnis.
            print(f"HTTP-Fehler {err.code}, neuer Versuch folgt.", flush=True)
            if err.code == 429:
                wait = max(interval, 600)
        except (OSError, ValueError, KeyError, IndexError) as err:
            print(f"Fehler {type(err).__name__}, neuer Versuch folgt.", flush=True)
        if run_once:
            failures += 1
            if failures >= 3:
                sys.exit("Drei Versuche fehlgeschlagen.")
            wait = 15
        time.sleep(wait)


if __name__ == "__main__":
    main()
