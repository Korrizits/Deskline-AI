"""Optional network tools. Only fixed providers receive the requested place or keywords."""
from functools import lru_cache
from pathlib import Path
import re
from xml.etree import ElementTree
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

HOME = Path('.local/weather-city.txt')
HEADERS = {'User-Agent':'DesklineAI/1.0 (https://github.com/Korrizits/Deskline-AI)'}


def fetch(url, **params):
    response = requests.get(url,params=params,headers=HEADERS,timeout=(3,5))
    response.raise_for_status()
    return response


@lru_cache(maxsize=32)
def locate(city):
    words = city.replace(',',' ').lower().split()
    for n in range(len(words),max(0,len(words)-3),-1):
        data = fetch('https://geocoding-api.open-meteo.com/v1/search',
                     name=' '.join(words[:n]),count=30,language='en').json()
        region = ' '.join(words[n:])
        for place in data.get('results',[]):
            if not region or region in [place.get(k,'').lower() for k in ('admin1','country','country_code')]:
                return place
    return None


def conditions(code):
    for codes,name in [([0],'clear'),([1,2],'partly cloudy'),([3],'overcast'),
                       ([45,48],'foggy'),([51,53,55,56,57],'drizzling'),
                       ([61,63,65,66,67,80,81,82],'rainy'),
                       ([71,73,75,77,85,86],'snowy'),([95,96,99],'stormy')]:
        if code in codes:
            return name
    return 'mixed conditions'


def weather(text):
    tomorrow = 'tomorrow' in text
    match = re.search(r'\b(?:in|for|around|at) (.+)$',text)
    city = re.sub(r'\b(?:today|tomorrow|right now|tonight|this afternoon|this morning|please|like)\b',
                  '',match[1] if match else '').strip()
    if city in ('','here','my area','my location','me','the day'):
        if not HOME.exists():
            return 'Which city? Try saying weather in Seattle, or set my weather city to Seattle.'
        city = HOME.read_text('utf8').strip()
    place = locate(city)
    if not place:
        return 'I could not find that place. Try the city and state.'
    data = fetch('https://api.open-meteo.com/v1/forecast',
                 latitude=place['latitude'],longitude=place['longitude'],timezone='auto',
                 current='temperature_2m,weather_code',temperature_unit='fahrenheit',
                 daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max',
                 forecast_days=2).json()
    day,now = data['daily'],data['current']
    i = int(tomorrow)
    intro = (f"Tomorrow in {place['name']}, expect {conditions(day['weather_code'][i])} skies."
             if tomorrow else f"In {place['name']}, it's {round(now['temperature_2m'])} degrees and {conditions(now['weather_code'])}.")
    high,low,chance = (day[key][i] for key in ('temperature_2m_max','temperature_2m_min','precipitation_probability_max'))
    return f'{intro} High of {round(high)}, low of {round(low)}.' + (
        f' The chance of precipitation is {chance} percent.' if chance is not None else '')


def headlines(topic):
    params = dict(hl='en-US',gl='US',ceid='US:en')
    url = 'https://news.google.com/rss'
    if topic:
        url += '/search'
        params['q'] = topic[:120]+' when:2d'
    feed = ElementTree.fromstring(fetch(url,**params).content)
    items = [item.text for item in feed.findall('./channel/item/title')[:3] if item.text]
    return 'From Google News. '+'. '.join(items) if items else 'I found no recent headlines.'


def search(query):
    html = fetch('https://html.duckduckgo.com/html/',q=query[:180]).content
    for result in BeautifulSoup(html,'html.parser').select('.result:not(.result--ad)'):
        snippet = result.select_one('.result__snippet')
        source = result.select_one('.result__url')
        if snippet and source:
            host = urlsplit('//'+source.get_text(strip=True)).hostname
            if host:
                return f"According to {host.removeprefix('www.')}, {snippet.get_text(' ',strip=True)[:350]}"
    data = fetch('https://en.wikipedia.org/w/api.php',action='query',generator='search',
                 gsrsearch=query[:180],gsrlimit=1,prop='extracts',exintro=1,explaintext=1,
                 exsentences=2,format='json').json()
    for page in data.get('query',{}).get('pages',{}).values():
        if page.get('extract'):
            return 'From Wikipedia. '+page['extract'][:400]
    return 'I did not find a clear result. Try a different search.'


def lookup(text):
    try:
        if text.startswith('set my weather city to '):
            place = locate(text[23:])
            if not place:
                return 'I could not find that city.'
            city = place['name']+', '+place.get('admin1',place.get('country',''))
            HOME.write_text(city,encoding='utf8')
            return 'Weather location set to '+city
        query = re.fullmatch(r'(?:search (?:the web |online |the internet )?(?:for )?|look up |google |check online for )(.+)',text)
        if query:
            return search(query[1])
        if re.search(r'\b(weather|forecast|temperature outside|going to rain|going to snow|will it rain|will it snow|how cold is it|how hot is it)\b',text):
            return weather(text)
        news = re.fullmatch(r"(?:(?:what's|what is|tell me|give me|read me|read) )?(?:the )?(?:latest |today's |top )?(?:news|headlines)(?: (?:about|on|in|for) (.+))?",text)
        if news:
            return headlines(news[1])
    except (requests.RequestException,ValueError,KeyError,TypeError,ElementTree.ParseError):
        return 'I could not reach that online service. Please try again later.'
