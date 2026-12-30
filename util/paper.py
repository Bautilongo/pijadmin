import subprocess
from pathlib import Path
import hashlib
import json
import re
import requests
import sys

from util import util

BASE_DIR = util.get_base_dir()
SERVERS_DIR = BASE_DIR / 'servers'
jar_path = SERVERS_DIR / 'server.jar'
# PaperMC requires a User-Agent that identifies the app and includes a contact URL
HEADERS = {'User-Agent': 'PIJadmin (https://github.com/Bautilongo/pijadmin)'}

def get_versions() -> tuple[list, dict]:
    """Paper versions, plus the channel of those whose latest build isn't stable"""
    r = requests.get('https://fill.papermc.io/v3/projects/paper', headers=HEADERS, timeout=10)
    r.raise_for_status()
    # versions come grouped by family; rc/pre are skipped because new_server() rejects them
    versions = [v for group in r.json()['versions'].values() for v in group if '-' not in v]
    return versions, get_channels()

def get_channels() -> dict:
    # GraphQL returns every version's latest build at once (REST needs one request per version)
    query = '''{ project(key: "paper") { versions(first: 100, orderBy: {direction: DESC}) { edges { node {
        key builds(first: 1, orderBy: {direction: DESC}) { edges { node { channel } } }
    } } } } }'''
    try:
        r = requests.post('https://fill.papermc.io/graphql', json={'query': query}, headers=HEADERS, timeout=10)
        r.raise_for_status()
        return {
            version['node']['key']: build['node']['channel'].lower()
            for version in r.json()['data']['project']['versions']['edges']
            for build in version['node']['builds']['edges']
            if build['node']['channel'] in ('BETA', 'ALPHA')
        }
    except Exception as e:
        # the pills are optional: the version list must still load without them
        print('Could not fetch Paper channels:', e)
        return {}

def get_lastest_build(v:str, *, download:bool=False):
    url = f'https://fill.papermc.io/v3/projects/paper/versions/{v}/builds/latest'
    r = requests.get(url, headers=HEADERS, timeout=10)

    if not r.ok:
        if r.status_code == 502 or r.status_code == 500:
            raise Exception('Paper servers unavailable')
        if r.status_code == 400 or r.status_code == 404:
            raise Exception('invalid version')
        else:
            raise Exception(f'Paper servers responded with {r.status_code}')    

    r_json = r.json()
    download_url = [r_json['downloads']['server:default']['url'], r_json['downloads']['server:default']['checksums']['sha256'], r_json['id']]
        
    if not download:
        return r
    return download_url
