"""Validate the public YAML cards and render the static cohort showcase."""
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
import re
import shutil
import sys

import yaml

FIELDS = {'repo', 'title', 'description', 'image', 'image_alt', 'link', 'action', 'credits'}
ACTIONS = {'play': 'Play', 'watch': 'Watch', 'download': 'Download'}
REPO = re.compile(r'sd5913/[A-Za-z0-9_.-]{1,100}')
ASSET = re.compile(r'assets/[a-z0-9][a-z0-9._-]*\.(?:jpe?g|png|webp|avif)')
MAX_IMAGE = 2_000_000

class CardLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(key, deep=deep) for key, _ in node.value]
        if any(not isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):
            raise ValueError("keys must be unique strings")
        return super().construct_mapping(node, deep=deep)

def load_card(path, root):
    if path.is_symlink() or path.stat().st_size > 8192:
        raise ValueError('card must be a regular YAML file under 8 KB')
    for token in yaml.scan(path.read_text(encoding='utf8')):
        if isinstance(token, (yaml.AliasToken, yaml.AnchorToken)):
            raise ValueError('YAML aliases and anchors are not allowed')
    raw = yaml.load(path.read_text(encoding='utf8'), Loader=CardLoader)
    if not isinstance(raw, dict) or not raw.keys() <= FIELDS:
        raise ValueError('use only the documented card fields')
    for field, limit in {'repo': 107, 'title': 82, 'description': 190, 'image': 130,
                         'image_alt': 150, 'link': 400, 'action': 15, 'credits': 170}.items():
        if field not in raw:
            continue
        value = raw[field]
        if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
            raise ValueError(f'{field}: use one line of text, at most {limit} characters')
        raw[field] = value.strip()
    if not REPO.fullmatch(raw.get('repo', '')) or raw['repo'].split('/')[1] in ('.', '..'):
        raise ValueError('repo must be sd5913/<project-repo>')
    if not raw.get('title'):
        raise ValueError('title is required')
    raw.setdefault('description', 'Explore the source and development notes in the team repository.')
    raw.setdefault('action', 'source')
    if raw['action'] == 'source':
        if 'link' in raw:
            raise ValueError('set action: play, watch, or download when supplying link')
    else:
        url = raw.get('link', '')
        parsed = urlsplit(url)
        if (raw['action'] not in ACTIONS or parsed.scheme != 'https' or not parsed.hostname
                or parsed.username is not None or parsed.password is not None or '\\' in url or any(c.isspace() for c in url)):
            raise ValueError('require an HTTPS link and action: play, watch, or download')
    if 'image' in raw:
        if not ASSET.fullmatch(raw['image']):
            raise ValueError('image must be a local JPG, PNG, WebP, or AVIF under assets/')
        img = root / raw['image']
        if img.parent.is_symlink() or img.is_symlink() or not img.is_file() or img.stat().st_size > MAX_IMAGE:
            raise ValueError('image must exist, not be a symlink, and be under 2 MB')
        if 'image_alt' not in raw:
            raise ValueError('include image_alt with a project thumbnail')
    elif 'image_alt' in raw:
        raise ValueError('image_alt is only for a supplied image')
    return raw

def render_card(card):
    e = escape
    title, desc = e(card['title']), e(card['description'])
    art = (f'<img src="{e(card["image"])}" alt="{e(card["image_alt"])}" loading="lazy">'
           if 'image' in card else '<span class="fallback" aria-hidden="true"></span>')
    credit = f'<p class="credit">{e(card["credits"])}</p>' if 'credits' in card else ''
    source = f'https://github.com/{card["repo"]}'
    action = card['action']

    def link(label, url, classes):
        return (f'<a class="{classes}" href="{e(url)}" target="_blank" rel="noopener" '
                f'aria-label="{label}: {title} (opens in a new tab)">'
                f'{label} <span aria-hidden="true">↗</span></a>')

    if action == 'source':
        links = link('Source', source, 'card-link')
    else:
        links = (link(ACTIONS[action], card['link'], 'primary card-link')
                 + link('Source', source, 'secondary'))
    return (f'<li class="project"><figure>{art}</figure>'
            f'<div class="details"><h2>{title}</h2><p>{desc}</p>{credit}'
            f'<div class="links" aria-label="Links for {title}">{links}</div>'
            '</div></li>')

def generate(root, output):
    cards = []
    seen = set()
    for path in sorted((root / 'projects').glob('*.yml')):
        try:
            card = load_card(path, root)
            repo = card['repo'].lower()
            if repo in seen:
                raise ValueError('duplicate repository')
            seen.add(repo)
            cards.append(card)
        except (ValueError, yaml.YAMLError) as exc:
            raise ValueError(f'{path.name}: {exc}') from exc
    if not cards:
        raise ValueError('no project cards found')
    cards.sort(key=lambda card: card['title'].casefold())
    output.mkdir(parents=True, exist_ok=True)
    for card in cards:
        if 'image' in card:
            dest = output / card['image']
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(root / card['image'], dest)
    shutil.copyfile(root / 'style.css', output / 'style.css')
    listing = '\n'.join(render_card(card) for card in cards)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Student projects from SD5913 at PolyU School of Design.">
<title>2026 Student Projects · SD5913</title><link rel="stylesheet" href="style.css"></head>
<body><a class="skip" href="#projects">Skip to projects</a><header><div class="wrap bar">
<a href="https://pfad.ait4x.org/" class="wordmark">sd5913<span>x</span></a>
<span>POLYU SCHOOL OF DESIGN · 2026</span></div></header>
<main class="wrap" id="projects"><p class="eyebrow">PROGRAMMING FOR ARTISTS AND DESIGNERS</p>
<h1>Student<br>projects<span>.</span></h1>
<p class="intro">{len(cards)} team projects from the 2026 cohort. Play a demo, watch a walkthrough, or see how it was made.</p>
<ol class="catalog">{listing}</ol></main>
<footer class="wrap"><a href="https://pfad.ait4x.org/">Back to PFAD</a><a href="https://github.com/sd5913/projects-2026">Contribute a project card</a></footer></body></html>
"""
    (output / 'index.html').write_text(page, encoding='utf8')
    return cards

if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else root / '_site'
    try:
        print(f'Built {len(generate(root, output))} project cards in {output}')
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
