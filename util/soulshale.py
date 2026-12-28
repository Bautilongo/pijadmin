import requests
import re as r
import json
import pathlib

from util import util

BASE_DIR = util.get_base_dir()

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

def get_versions():
    """Get unique Minecraft versions from Soulshale releases (keeps first/newest occurrence)"""
    versions = list(dict.fromkeys(
        r.search(r'mc([\d.]+)', tag).group(1) 
        for tag in get_stables().keys() 
        if r.search(r'mc([\d.]+)', tag)
    ))
    return sorted(versions, reverse=True)

def get_lastest_build(version:str, download:bool = False) -> list | None:
    url = lambda tag, asset: f'https://github.com/hthoene/soulshale/releases/download/{tag}/{asset}'
    releases = get_stables()
    release = None
    for tag in releases.keys():
        if f'mc{version}' in tag:
            release = tag
            break
    if not download: 
        return release
    res = requests.get(url(release, 'SHA256SUMS')).text
    res = res.split('\n')
    index = None
    for i, line in enumerate(res):
        if 'windows-x86_64.exe' in line:
            index = i
    return [url(release, 'soulshale-'+'-'.join(str(release).lstrip('v').split('+'))+'-windows-x86_64.exe'), res[index].split()[0]]