"""Publish public TechnikWeber updates. Keep the delivery ledger off main."""
import base64
import json
import os
import re
import subprocess
import urllib.request
import xml.etree.ElementTree as ET

REPOS = ('OpenShortWave AXLink AXLink-TNC Rapport360 uv-k1-k5v3-aprs-firmware '
         'PenBridge BladePilot bench-tools myKiCadLibrary').split()
STATE = 'repos/TechnikWeber/.github/contents/delivered.json'
BRANCH = 'discord-feed-state'
BLOG = '1588206928922812496'
RELEASE = '1588206930353061968'


def github(path, body=None):
    cmd = ['gh', 'api', path]
    if body:
        cmd += ['--method', 'PUT', '--input', '-']
    return json.loads(subprocess.check_output(cmd, input=json.dumps(body).encode() if body else None))


def updates():
    items = {}
    for repo in REPOS:
        for release in github(f'repos/TechnikWeber/{repo}/releases?per_page=30'):
            if release['draft'] or not release['published_at']:
                continue
            kind = 'Pre-release' if release['prerelease'] else 'Release'
            items['release-'+str(release['id'])] = (RELEASE, f"{kind} · {repo} {release['tag_name']}", release['html_url'])
    with urllib.request.urlopen('https://technikweber.github.io/feed.xml', timeout=20) as response:
        entries = ET.parse(response).findall('{*}entry')
    if not entries:
        raise RuntimeError('Empty blog feed')
    for entry in entries:
        link = entry.find('{*}link').get('href')
        if not link.lower().startswith('https://technikweber.github.io/'):
            raise ValueError('Unexpected blog URL')
        items[entry.findtext('{*}id')] = (BLOG, 'New blog post (DE) · '+entry.findtext('{*}title'), link)
    return items


def publish(role, title, url):
    hook = os.environ['DISCORD_WEBHOOK']
    if not re.fullmatch(r'https://discord.com/api/webhooks/\d+/[\w.-]+', hook):
        raise ValueError('Invalid webhook')
    message = dict(content=f'<@&{role}> **{title[:250]}**\n<{url}>',
                   allowed_mentions={'parse': [], 'roles': [role]})
    req = urllib.request.Request(hook+'?wait=true', json.dumps(message).encode(),
                                 {'Content-Type':'application/json','User-Agent':'TechnikWeber announcements'})
    with urllib.request.urlopen(req, timeout=20) as response:
        if json.load(response)['channel_id'] != '1588200837048565780':
            raise RuntimeError('Unexpected channel')


def main():
    state = github(STATE+'?ref='+BRANCH)
    ledger = json.loads(base64.b64decode(state['content']))
    items = updates()
    seen = set(ledger['seen'])
    pending = sorted(set(items)-seen)
    print(len(items), 'items checked,', len(pending), 'unseen')
    def save():
        data = json.dumps({'initialized': True, 'seen': sorted(seen)}, indent=2)
        result = github(STATE, dict(branch=BRANCH, sha=state['sha'], message='Record Discord delivery state',
                                    content=base64.b64encode(data.encode()).decode()))
        state['sha'] = result['content']['sha']
    if not ledger['initialized']:
        seen.update(items)
        save()
        print('Baseline saved without publishing')
        return
    for key in pending:
        publish(*items[key])
        seen.add(key)
        save()
        print('Delivered', key)


if __name__ == '__main__':
    main()
