import requests
import re as r
import json
import pathlib
from datetime import date
from threading import Lock

from util import util

BASE_DIR = util.get_base_dir()
_versions_lock = Lock()
_versions_cache: tuple[date, list[str], dict[str, str]] | None = None

def get_stables() -> dict:
    res = requests.get(
        'https://api.github.com/repos/hthoene/soulshale/releases',
        params={'per_page': 100},
        headers={
            'User-Agent': 'PIJadmin',
            'Accept': 'application/vnd.github+json'
        },
        timeout=10
    )
    res.raise_for_status()
    # REST has no orderBy parameter, so newest-first is enforced here
    nodes = sorted(res.json(), key=lambda release: release['created_at'], reverse=True)

    releases = {name: url for name, url in [(release['tag_name'], release['html_url']) for release in nodes] if r.match(r'v\d+\.\d+\.\d+', name)}
    if not releases:
        raise Exception('Failed to fetch Soulshale releases')
    return releases

def get_versions() -> tuple[list, dict]:
    """Minecraft versions with a Soulshale release, plus the channel (alpha/beta) of each one's newest release"""
    global _versions_cache
    with _versions_lock:
        today = date.today()
        if _versions_cache is None or _versions_cache[0] != today:
            channels = {}
            for tag in get_stables().keys(): # newest first
                match = r.search(r'mc([\d.]+)', tag)
                if match:
                    channel = r.search(r'-(alpha|beta)', tag)
                    channels.setdefault(match.group(1), channel.group(1) if channel else None)
            versions = sorted(channels, key=lambda v: tuple(map(int, v.split('.'))), reverse=True)
            _versions_cache = (today, versions, {v: c for v, c in channels.items() if c})
        return _versions_cache[1].copy(), _versions_cache[2].copy()

def get_lastest_build(version:str, download:bool = False) -> list | None:
    url = lambda tag, asset: f'https://github.com/hthoene/soulshale/releases/download/{tag}/{asset}'
    releases = get_stables()
    release = None
    for tag in releases.keys():
        # exact match: 'mc26.4' must not pick a 'mc26.4.1' build
        match = r.search(r'mc([\d.]+)', tag)
        if match and match.group(1) == version:
            release = tag
            break
    if not download: 
        return release
    if not release:
        raise Exception('invalid version')
    res = requests.get(url(release, 'SHA256SUMS')).text
    res = res.split('\n')
    index = None
    for i, line in enumerate(res):
        if 'windows-x86_64.exe' in line:
            index = i
    return [url(release, 'soulshale-'+'-'.join(str(release).lstrip('v').split('+'))+'-windows-x86_64.exe'), res[index].split()[0]]