from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import build

ROOT = Path(__file__).parent

class ShowcaseTest(unittest.TestCase):
    def test_all_starter_cards_render(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            cards = build.generate(ROOT, out)
            page = (out / 'index.html').read_text()
            self.assertEqual(len(cards), len(list((ROOT / 'projects').glob('*.yml'))))
            self.assertEqual(page.count('class="project"'), len(cards))
            for card in cards:
                self.assertIn('https://github.com/' + card['repo'], page)
            self.assertIn('href="style.css"', page)

    def test_card_links_and_artwork(self):
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
                self.classes = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                self.classes.extend(attrs.get('class', '').split())
                if tag == 'a':
                    self.links.append(attrs)

        base = dict(repo='sd5913/Demo', title='A & B', description='Demo',
                    image='assets/demo.png', image_alt='Artwork')
        source = 'https://github.com/sd5913/Demo'
        demo = 'https://example.org/demo?a=1&b=2'
        for action in ('source', *build.ACTIONS):
            with self.subTest(action=action):
                card = dict(base, action=action)
                if action != 'source':
                    card['link'] = demo
                parser = Links()
                parser.feed(build.render_card(card))
                expected = [source] if action == 'source' else [demo, source]
                self.assertEqual([link['href'] for link in parser.links], expected)
                self.assertIn('card-link', parser.links[0]['class'].split())
                self.assertEqual(parser.classes.count('card-link'), 1)
                for link in parser.links:
                    self.assertEqual(link['target'], '_blank')
                    self.assertIn('noopener', link['rel'].split())
                    self.assertIn('A & B (opens in a new tab)', link['aria-label'])
                self.assertNotIn('number', parser.classes)

    def test_manifest_and_markup_validation(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            p = root / 'demo.yml'
            p.write_text('repo: sd5913/Demo\ntitle: "<Test>"\n')
            card = build.load_card(p, root)
            self.assertEqual(card['action'], 'source')
            self.assertIn('&lt;Test&gt;', build.render_card(card))
            for bad in [
                'repo: sd5913/Demo\ntitle: Test\naction: play\nlink: javascript:alert(1)\n',
                'repo: sd5913/Demo\ntitle: Test\nimage: ../a.png\n',
                'repo: sd5913/Demo\ntitle: Test\nimage: assets/demo.jpg\n',
                'repo: sd5913/Demo\ntitle: Test\ntitle: Twice\n',
                'repo: outsider/Demo\ntitle: Test\n',
                'repo: sd5913/Demo\ntitle: Test\nstudent_id: 1234\n',
            ]:
                p.write_text(bad)
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    build.load_card(p, root)

if __name__ == '__main__':
    unittest.main()
