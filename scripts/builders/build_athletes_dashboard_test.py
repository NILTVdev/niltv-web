# -*- coding: utf-8 -*-
"""build-athletes.py + the dashboard athlete directory, on synthetic data.

Each case copies the builder into a temp tree, writes a synthetic private
data folder (two records, onboarding, one hand-built page) and runs the
builder as deploy.ps1 does, with the sample payload in
fixtures/athlete-directory.sample.json served from a file:// URL.

    python -m unittest scripts/builders/build_athletes_dashboard_test.py
"""
import filecmp, io, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FIXTURE = os.path.join(HERE, 'fixtures', 'athlete-directory.sample.json')


def write(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def photo(path, color):
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new('RGB', (400, 500), color).save(path, 'JPEG')


def record(slug, name, handle, sport, about):
    return {
        'slug': slug, 'name': name, 'first': name.split()[0], 'school': 'Sample State', 'sport': sport,
        'class_year': 'Senior', 'position': 'Bow', 'hometown': 'Testville',
        'description': '%s competes for Sample State.' % name,
        'socials': [{'platform': 'instagram', 'label': 'Instagram', 'handle': '@' + handle,
                     'url': 'https://www.instagram.com/%s/' % handle}],
        'about': {'paragraphs': [about]},
        'photos': {'src_dir': 'athletes/_photos/' + slug, 'hero': {'file': '1.jpg', 'pos': '50% 10%'}, 'wall': []},
    }


class DashboardMergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='niltv-ath-test-')
        self.priv = os.path.join(self.tmp, 'private')
        data = os.path.join(self.priv, 'athletes', '_data')
        os.makedirs(data)
        recs = [record('pat-published', 'Pat Published', 'pat.published', 'Track', 'Pat runs the 800 for Sample State.'),
                record('testa-held', 'Testa Heldrecord', 'testa_held', 'Lightweight Rowing', 'Hand-written bio sentence for Testa.')]
        write(os.path.join(data, 'athletes.json'), json.dumps(recs))
        write(os.path.join(data, 'onboarding.json'),
              json.dumps({'athletes': {'pat-published': {'status': 'accepted'}, 'testa-held': {'status': 'signed'}}}))
        for r in recs:
            photo(os.path.join(self.priv, r['photos']['src_dir'], '1.jpg'), (90, 60, 30))
        hb = os.path.join(self.priv, 'athletes', 'hand-built-one')
        os.makedirs(hb)
        write(os.path.join(hb, 'index.html'), '<p>hand built</p>')
        # sample payload with a real image behind the one profile picture
        pic = os.path.join(self.tmp, 'pic.jpg')
        photo(pic, (20, 120, 200))
        with io.open(FIXTURE, encoding='utf-8') as f:
            payload = f.read().replace('"__PHOTO__"', json.dumps(pathlib.Path(pic).as_uri()))
        # the folder name makes the file:// URL read as the endpoint itself
        os.makedirs(os.path.join(self.tmp, 'athlete-directory'))
        self.payload = os.path.join(self.tmp, 'athlete-directory', 'website.json')
        write(self.payload, payload)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_build(self, name, **env):
        root = os.path.join(self.tmp, name)
        shutil.copytree(HERE, os.path.join(root, 'scripts', 'builders'))
        os.makedirs(os.path.join(root, 'athletes'))
        shutil.copy(os.path.join(REPO, 'athletes', 'index.html'), os.path.join(root, 'athletes', 'index.html'))
        e = {k: v for k, v in os.environ.items() if not k.startswith(('DASHBOARD_', 'NILTV_'))}
        e.update(NILTV_PRIVATE_DATA=self.priv, NILTV_ATHLETES_REVIEW='0', **env)
        out = subprocess.run([sys.executable, os.path.join(root, 'scripts', 'builders', 'build-athletes.py'), '--require'],
                             env=e, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return os.path.join(root, 'athletes'), out.stdout

    def api(self):
        return dict(DASHBOARD_API_URL=pathlib.Path(self.payload).as_uri(), DASHBOARD_API_KEY='test-key')

    def assertSameTree(self, a, b):
        cmp = filecmp.dircmp(a, b)
        def walk(c):
            self.assertFalse(c.left_only or c.right_only or c.diff_files or c.funny_files,
                             (c.left, c.left_only, c.right_only, c.diff_files))
            _, mismatch, errors = filecmp.cmpfiles(c.left, c.right, c.common_files, shallow=False)
            self.assertFalse(mismatch or errors, (c.left, mismatch, errors))
            for sub in c.subdirs.values():
                walk(sub)
        walk(cmp)

    def read(self, tree, *p):
        with io.open(os.path.join(tree, *p), encoding='utf-8') as f:
            return f.read()

    def test_gate_off_is_byte_identical(self):
        base, _ = self.run_build('base')
        listed, log = self.run_build('listed', **self.api())
        saved, _ = self.run_build('saved', DASHBOARD_ATHLETES_JSON=self.payload)
        self.assertIn('not applied', log)
        self.assertSameTree(base, listed)
        self.assertSameTree(base, saved)
        self.assertEqual(sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d))),
                         ['hand-built-one', 'pat-published'])

    def test_gate_on_builds_and_merges(self):
        tree, log = self.run_build('on', NILTV_ATHLETES_FROM_DASHBOARD='1', **self.api())
        dirs = sorted(d for d in os.listdir(tree) if os.path.isdir(os.path.join(tree, d)))
        self.assertEqual(dirs, ['hand-built-one', 'nova-example', 'only-a-handle', 'pat-published',
                                'sam-twin', 'sam-twin-2', 'testa-held'])
        # a listed record is cleared; its hand-written content wins over the endpoint
        held = self.read(tree, 'testa-held', 'index.html')
        self.assertIn('Hand-written bio sentence for Testa.', held)
        self.assertIn('Lightweight Rowing', held)
        self.assertNotIn('<b>Rowing</b>', held)
        # a published record the endpoint does not list stays published
        self.assertIn('Pat runs the 800', self.read(tree, 'pat-published', 'index.html'))
        # a new athlete: endpoint fields, profile picture, no empty sections
        nova = self.read(tree, 'nova-example', 'index.html')
        self.assertIn('<h1>Nova Example</h1>', nova)
        self.assertIn('Fixture University NIL Student Athlete', nova)
        self.assertIn('<div class="v">Sophomore</div>', nova)
        self.assertIn('<div class="v">Fixture Tech</div>', nova)
        self.assertIn('https://www.instagram.com/nova.example/', nova)
        self.assertTrue(os.path.exists(os.path.join(tree, 'nova-example', 'photos', '1.jpg')))
        self.assertNotIn('id="about"', nova)
        self.assertNotIn('id="feed"', nova)
        self.assertNotIn('1200', nova)   # follower counts never print
        # handle only: no eyebrow, no sport line, no facts, no portrait
        bare = self.read(tree, 'only-a-handle', 'index.html')
        self.assertIn('<h1>@only.a.handle</h1>', bare)
        for gone in ('class="eyebrow"', 'class="sub"', 'class="facts', 'class="frame"', 'og:image', 'id="about"'):
            self.assertNotIn(gone, bare)
        self.assertNotIn(chr(0x2014), nova + bare)   # no em dashes in page copy
        # a name that is already an athlete page is held back, not duplicated
        self.assertIn('no page for @different.person', log)
        # the directory lists every published page, portrait only when there is one
        index = self.read(tree, 'index.html')
        for slug in ('nova-example', 'only-a-handle', 'sam-twin', 'sam-twin-2', 'testa-held', 'pat-published'):
            self.assertIn('href="/athletes/%s/"' % slug, index)
        self.assertNotIn('/athletes/only-a-handle/photos/1.jpg', index)
        self.assertIn('/athletes/nova-example/photos/1.jpg', index)

    def test_unreadable_endpoint_changes_nothing(self):
        base, _ = self.run_build('base')
        broken, log = self.run_build('broken', NILTV_ATHLETES_FROM_DASHBOARD='1',
                                     DASHBOARD_API_URL=pathlib.Path(self.tmp, 'athlete-directory', 'missing.json').as_uri(), DASHBOARD_API_KEY='k')
        self.assertIn('could not be read', log)
        self.assertSameTree(base, broken)


if __name__ == '__main__':
    unittest.main()
