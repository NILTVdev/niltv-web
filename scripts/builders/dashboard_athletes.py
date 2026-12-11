# -*- coding: utf-8 -*-
"""The dashboard's athlete directory, merged into the athlete records that
build-athletes.py reads from the private data folder.

Source: GET <DASHBOARD_API_URL>/api/athlete-directory/website with the header
X-API-Key: <DASHBOARD_API_KEY>. It lists the NIL TV Athletes who belong on the
website:

    {"generated_at": "<iso>",
     "athletes": [{"key", "display_name", "ig_handle", "other_handles",
                   "school", "sport", "year", "campus", "profile_pic_url",
                   "announced_at", "followers"}]}

Where the payload comes from, first match wins:
  1. DASHBOARD_ATHLETES_JSON  a saved payload on disk (the Deploy Prod workflow
                              fetches it in its own step, so the key never
                              reaches the build step)
  2. DASHBOARD_API_URL + DASHBOARD_API_KEY  fetched here. The URL is the API
                              origin (https://api.niltv.com); a URL that already
                              names the endpoint is used as is.
Neither set = no dashboard data and the build is exactly what it was before.

Merge rules (merge() below):
  - Matching is by Instagram handle: the entry's ig_handle and other_handles
    against every handle in a record's socials (handle or profile URL),
    lowercased, without the "@".
  - A matched record keeps everything it has. Its hand-written bio, photos,
    slug and links always win; nothing from the endpoint is copied over it.
    The listing only counts as the athlete being cleared to publish.
  - An entry with no matching record becomes a generated record: name, school,
    sport, class year and Instagram from the endpoint, the profile picture as
    the hero photo when it downloads. Fields with no data are left out.
  - A generated slug comes from display_name (or the handle) and never takes
    an existing slug. When the base slug already belongs to a record or a
    hand-built page, the entry is held back and reported: it is most likely
    the same person under a new handle, and a second page would duplicate
    them. Two new entries with the same name get -2, -3 in announced order.
"""
import io, json, os, re, shutil, tempfile, unicodedata, urllib.request

ENDPOINT = '/api/athlete-directory/website'
TIMEOUT = 20
HERO_POS = '50% 20%'


def norm_handle(h):
    """'@Some.Handle', 'https://www.instagram.com/some.handle/' -> 'some.handle'."""
    h = (h or '').strip().lower()
    m = re.match(r'^(?:https?://)?(?:www\.)?(?:instagram\.com|tiktok\.com)/@?([^/?#]+)', h)
    if m:
        h = m.group(1)
    return h.lstrip('@').strip('/')


def slugify(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def record_handles(a):
    out = set()
    for s in a.get('socials') or []:
        for v in (s.get('handle'), s.get('url')):
            h = norm_handle(v)
            if h:
                out.add(h)
    return out


def entry_handles(e):
    hs = [e.get('ig_handle')] + list(e.get('other_handles') or [])
    return [h for h in (norm_handle(x) for x in hs if isinstance(x, str)) if h]


# ---------------------------------------------------------------- payload
def load(log=print):
    """The endpoint's athlete list, or None when no source is configured or
    the source cannot be read (the build then carries on without it)."""
    path = os.environ.get('DASHBOARD_ATHLETES_JSON')
    url = os.environ.get('DASHBOARD_API_URL')
    key = os.environ.get('DASHBOARD_API_KEY')
    try:
        if path:
            data = json.load(io.open(path, encoding='utf-8'))
            src = 'saved payload'
        elif url and key:
            full = url if 'athlete-directory' in url else url.rstrip('/') + ENDPOINT
            req = urllib.request.Request(full, headers={'X-API-Key': key, 'Accept': 'application/json',
                                                        'User-Agent': 'niltv-web-build'})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = json.loads(r.read().decode('utf-8'))
            src = 'athlete directory API'
        else:
            return None
    except Exception as ex:   # never print the URL or key: the run log is public
        log('dashboard: athlete directory could not be read (%s); building without it' % type(ex).__name__)
        return None
    athletes = data.get('athletes') if isinstance(data, dict) else None
    if not isinstance(athletes, list):
        log('dashboard: athlete directory payload has no "athletes" list; building without it')
        return None
    log('dashboard: %d athletes listed (%s, generated %s)' % (len(athletes), src, data.get('generated_at') or '?'))
    return [e for e in athletes if isinstance(e, dict)]


# ---------------------------------------------------------------- photos
def fetch_photo(url, dest_dir, log=print):
    """Download the profile picture to dest_dir/1.jpg. True when it worked.
    https only (file:// is accepted so tests run offline)."""
    if not url or not re.match(r'^(https|file)://', url):
        return False
    try:
        from PIL import Image, ImageOps
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'niltv-web-build'}), timeout=TIMEOUT) as r:
            raw = r.read()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
        os.makedirs(dest_dir, exist_ok=True)
        im.save(os.path.join(dest_dir, '1.jpg'), 'JPEG', quality=90)
        return True
    except Exception as ex:
        log('dashboard: profile picture could not be fetched (%s)' % type(ex).__name__)
        return False


# ---------------------------------------------------------------- merge
def generated_record(e, slug, photo_dir):
    """A record from endpoint fields only. Keys with no data are left out so
    the page builder hides those parts of the page."""
    handle = norm_handle(e.get('ig_handle'))
    name = (e.get('display_name') or '').strip() or '@' + handle
    a = {
        'slug': slug,
        'name': name,
        'first': name.split()[0] if (e.get('display_name') or '').strip() else name,
        'socials': [{'platform': 'instagram', 'label': 'Instagram', 'handle': '@' + handle,
                     'url': 'https://www.instagram.com/%s/' % handle}],
        'photos': {},
        '_generated': True,
        '_key': e.get('key'),
    }
    for k, src in (('school', 'school'), ('sport', 'sport'), ('class_year', 'year')):
        v = e.get(src)
        if isinstance(v, str) and v.strip():
            a[k] = v.strip()
    campus = (e.get('campus') or '').strip() if isinstance(e.get('campus'), str) else ''
    if campus and campus.lower() != (a.get('school') or '').lower():
        a['campus'] = campus
    if photo_dir:
        a['photos'] = {'src_dir': photo_dir, 'hero': {'file': '1.jpg', 'pos': HERO_POS}, 'wall': []}
    return a


def merge(records, entries, reserved=(), photos=True, log=print):
    """-> (cleared, generated, held)
    cleared    slugs of existing records the endpoint lists
    generated  new records for entries with no matching record
    held       [(entry handle, reason)] for entries that get no page
    `reserved` = slugs already taken outside the records (hand-built pages)."""
    by_handle = {}
    for a in records:
        for h in record_handles(a):
            by_handle.setdefault(h, a)
    taken = {a.get('slug') for a in records if a.get('slug')} | set(reserved)
    cleared, pending, held = set(), [], []
    for e in entries:
        hs = entry_handles(e)
        if not hs:
            held.append(('?', 'no Instagram handle')); continue
        match = next((by_handle[h] for h in hs if h in by_handle), None)
        if match is not None:
            cleared.add(match['slug'])
        else:
            pending.append(e)
    # announced order, then key, so a new arrival never renumbers an older page
    pending.sort(key=lambda e: (e.get('announced_at') or '', str(e.get('key') or ''), entry_handles(e)[0]))
    used, generated = set(), []
    tmp = tempfile.mkdtemp(prefix='niltv-dash-photos-') if photos and pending else None
    if tmp:
        _TMP.append(tmp)
    for e in pending:
        handle = entry_handles(e)[0]
        base = slugify(e.get('display_name')) or slugify(handle)
        if not base:
            held.append((handle, 'no usable name for a slug')); continue
        if base in taken:
            held.append((handle, 'slug %s is already an athlete page; add this handle to that record if it is the same athlete' % base))
            continue
        slug, n = base, 2
        while slug in used:
            slug = '%s-%d' % (base, n); n += 1
        used.add(slug)
        pdir = None
        if tmp:
            d = os.path.join(tmp, slug)
            if fetch_photo(e.get('profile_pic_url'), d, log):
                pdir = d
        generated.append(generated_record(e, slug, pdir))
    return cleared, generated, held


_TMP = []

def cleanup():
    """Remove the downloaded photos once the pages are built."""
    while _TMP:
        shutil.rmtree(_TMP.pop(), ignore_errors=True)
