"""Optional network tools. Only fixed providers receive the requested place or keywords."""

from functools import lru_cache
from pathlib import Path
import re
import time
from xml.etree import ElementTree
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

HOME = Path(".local/weather-city.txt")
HEADERS = {"User-Agent": "DesklineAI/1.0 (https://github.com/Korrizits/Deskline-AI)"}


def fetch(url, **params):
    response = requests.get(url, params=params, headers=HEADERS, timeout=(3, 5))
    response.raise_for_status()
    return response


@lru_cache(maxsize=32)
def locate(city):
    words = city.replace(",", " ").lower().split()
    for n in range(max(1, len(words) - 2), len(words) + 1):
        data = fetch(
            "https://geocoding-api.open-meteo.com/v1/search",
            name=" ".join(words[:n]),
            count=30,
            language="en",
        ).json()
        region = " ".join(words[n:])
        for place in data.get("results", []):
            if not region or region in [
                place.get(k, "").lower() for k in ("admin1", "country", "country_code")
            ]:
                return place
    return None


def conditions(code):
    for codes, name in [
        ([0], "clear"),
        ([1, 2], "partly cloudy"),
        ([3], "overcast"),
        ([45, 48], "foggy"),
        ([51, 53, 55, 56, 57], "drizzling"),
        ([61, 63, 65, 66, 67, 80, 81, 82], "rainy"),
        ([71, 73, 75, 77, 85, 86], "snowy"),
        ([95, 96, 99], "stormy"),
    ]:
        if code in codes:
            return name
    return "mixed conditions"


def weather(text):
    tomorrow = "tomorrow" in text
    match = re.search(r"\b(?:in|for|around|at) (.+)$", text)
    city = re.sub(
        r"\b(?:today|tomorrow|right now|tonight|this afternoon|this morning|please|like)\b",
        "",
        match[1] if match else "",
    ).strip()
    if city in ("", "here", "my area", "my location", "me", "the day"):
        if not HOME.exists():
            return (
                "Tell me a city. Try saying weather in Seattle, or set my weather city to Seattle."
            )
        city = HOME.read_text("utf8").strip()
    if len(city.split()) > 7:
        return "Please say just the city and state."
    place = locate(city)
    if not place:
        return "I could not find that place. Try the city and state."
    return report(
        place["name"],
        place["latitude"],
        place["longitude"],
        tomorrow,
        int(time.monotonic() // 300),
        "snow" in text.split(),
    )


@lru_cache(maxsize=32)
def report(name, latitude, longitude, tomorrow, bucket, snow=False):
    data = fetch(
        "https://api.open-meteo.com/v1/forecast",
        latitude=latitude,
        longitude=longitude,
        timezone="auto",
        current="temperature_2m,weather_code",
        temperature_unit="fahrenheit",
        daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,snowfall_sum",
        forecast_days=2,
    ).json()
    day, now = data["daily"], data["current"]
    i = int(tomorrow)
    intro = (
        f"Tomorrow in {name}, expect {conditions(day['weather_code'][i])} skies."
        if tomorrow
        else f"In {name}, it's {round(now['temperature_2m'])} degrees and {conditions(now['weather_code'])}."
    )
    high, low, chance = (
        day[key][i]
        for key in ("temperature_2m_max", "temperature_2m_min", "precipitation_probability_max")
    )
    if snow:
        amounts = day.get("snowfall_sum", [])
        if len(amounts) >= 2 and all(n is not None for n in amounts[:2]):
            amount = amounts[1] if tomorrow else sum(amounts[:2])
            period = "tomorrow" if tomorrow else "today and tomorrow"
            inches = amount / 2.54
            total = "less than a tenth of an inch" if inches < 0.1 else f"{inches:.1f} inches"
            intro = (
                f"In {name}, expect {total} of snow {period}."
                if amount
                else f"In {name}, no snow is forecast for {period}."
            )
    return f"{intro} High of {round(high)}, low of {round(low)}." + (
        f" The chance of precipitation is {chance} percent." if chance is not None else ""
    )


def headlines(topic):
    params = dict(hl="en-US", gl="US", ceid="US:en")
    url = "https://news.google.com/rss"
    if topic:
        url += "/search"
        params["q"] = topic[:120] + " when:2d"
    feed = ElementTree.fromstring(fetch(url, **params).content)
    items = [item.text for item in feed.findall("./channel/item/title")[:3] if item.text]
    return "From Google News. " + ". ".join(items) if items else "I found no recent headlines."


def search_results(query):
    results = []
    html = fetch("https://html.duckduckgo.com/html/", q=query[:180]).content
    for result in BeautifulSoup(html, "html.parser").select(".result:not(.result--ad)"):
        snippet = result.select_one(".result__snippet")
        source = result.select_one(".result__url")
        if snippet and source:
            host = urlsplit("//" + source.get_text(strip=True)).hostname
            if host:
                pair = (host.removeprefix("www."), snippet.get_text(" ", strip=True)[:350])
                if not any(item[0] == pair[0] for item in results):
                    results.append(pair)
                if len(results) >= 3:
                    break
    return results


def search(query):
    results = search_results(query)
    if results:
        return f"According to {results[0][0]}, {results[0][1]}"
    return wikipedia(query)


def wikipedia(query):
    data = fetch(
        "https://en.wikipedia.org/w/api.php",
        action="query",
        generator="search",
        gsrsearch=query[:180],
        gsrlimit=1,
        prop="extracts",
        exintro=1,
        explaintext=1,
        exsentences=2,
        format="json",
    ).json()
    for page in data.get("query", {}).get("pages", {}).values():
        if page.get("extract"):
            return "From Wikipedia. " + page["extract"][:400]
    return "I did not find a clear result. Try a different search."


def lookup(text, history=()):
    text = re.sub(r"^(?:(?:please|can you|could you|hey deskline|deskline) )+", "", text)
    if text in (
        "tomorrow",
        "and tomorrow",
        "what about tomorrow",
        "how about tomorrow",
        "what about today",
    ):
        if (
            len(history) >= 2
            and history[-1]["content"].startswith(("In ", "Tomorrow in "))
            and "High of" in history[-1]["content"]
        ):
            prior = re.sub(r"\b(today|tomorrow)\b", "", history[-2]["content"])
            text = prior.strip() + (" today" if "today" in text else " tomorrow")
    text = re.sub(
        r"^(?:tell me |check |find out )?(?:what (?:the )?weather (?:is|will be) like|what it's like outside|what the temperature is|how (?:hot|cold) it is)(?: outside)?\b",
        "weather",
        text,
    )
    text = re.sub(
        r"^(?:what's|what is|whats) (?:it like outside|the temperature|the temp|the weather looking like)\b",
        "weather",
        text,
    )
    text = re.sub(
        r"^(?:what's going on in the world|what's happening in the news|what's new in the news)(?: today)?$",
        "latest news",
        text,
    )
    text = re.sub(
        r"^(?:is there (?:going to|gonna) be|are we (?:getting|expecting|going to get|gonna get)|will we get|is it gonna) (?:any |some )?(snows?|rain)(?: soon)?\b",
        lambda m: "weather " + m[1].rstrip("s"),
        text,
    )
    if Path(".local/offline").exists():
        if re.search(
            r"\b(weather|forecast|news|headlines|look up|search|google|online|will it rain)\b", text
        ):
            return "Online tools are disabled on this laptop."
        return
    try:
        if text.startswith("set my weather city to "):
            place = locate(text.removeprefix("set my weather city to "))
            if not place:
                return "I could not find that city."
            city = place["name"] + ", " + place.get("admin1", place.get("country", ""))
            HOME.write_text(city, encoding="utf8")
            return "Weather location set to " + city
        query = re.fullmatch(
            r"(?:search (?:the web |online |the internet )?(?:for )?|look up |google |check online for )(.+)",
            text,
        )
        if query:
            return search(query[1])
        if re.match(
            r"^(?:(?:what's|what is|whats|tell me|give me|check|how is|how's|show me) )?(?:the )?(?:local |current |today's |tomorrow's )?(?:weather|forecast|temperature outside|is it going to rain|is it going to snow|will it rain|will it snow|how cold is it|how hot is it|do i need an umbrella)\b",
            text,
        ):
            return weather(text)
        news = re.fullmatch(
            r"(?:(?:what's|what is|tell me|give me|read me|read) )?(?:the )?(?:latest |today's |top )?(?:news|headlines)(?: (?:about|on|in|for) (.+))?",
            text,
        )
        if news:
            return headlines(news[1])
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ElementTree.ParseError,
    ):
        return "I could not reach that online service. Please try again later."
