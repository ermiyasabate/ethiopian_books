#!/usr/bin/env python3
"""Ethiopian Books & Authors - local editor.
Run this on your PC, add books in admin.html, then publish with publish.bat.
Everything is saved as plain files so GitHub Pages can serve them:
  data/books.json   the catalog
  covers/*.jpg      the cover images"""
import base64, csv, io, json, os, re, shutil, sqlite3, threading, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data', 'books.json')
COVERS = os.path.join(BASE, 'covers')
AUTH = os.path.join(BASE, 'data', 'authors.json')
AUTHDIR = os.path.join(BASE, 'authors')
OLD_DB = os.path.join(BASE, 'artwork', 'books.sqlite')     # from the first version
PAGES = {'index.html', 'admin.html', 'book.html', 'author.html', 'notes.html'}
ASSETS = {'site.css': 'text/css; charset=utf-8', 'site.js': 'application/javascript; charset=utf-8'}
FIELDS = ('title', 'author', 'year', 'genre', 'language', 'description')

def load(path=DATA):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []

def write(books, path=DATA):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(books, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def migrate():
    """One time: copy books and covers from the old SQLite version, if present."""
    if os.path.exists(DATA) or not os.path.exists(OLD_DB):
        return
    c = sqlite3.connect(OLD_DB)
    c.row_factory = sqlite3.Row
    books = []
    os.makedirs(COVERS, exist_ok=True)
    for r in c.execute('SELECT * FROM books ORDER BY id'):
        b = {k: r[k] for k in ('id', 'title', 'author', 'year', 'genre', 'language', 'pages', 'description', 'author_bio', 'cover_file')}
        src = os.path.join(BASE, 'artwork', b['cover_file'] or '')
        if b['cover_file'] and os.path.isfile(src):
            shutil.copy(src, os.path.join(COVERS, b['cover_file']))
        books.append(b)
    c.close()
    write(books)
    print('Moved %d book(s) from the old database into data/books.json' % len(books))

def slug(s):
    s = re.sub(r'[^\w\- ]+', '', s or '', flags=re.ASCII).strip()
    return re.sub(r'\s+', '_', s)[:40]

def to_num(v, cast):
    try:
        return cast(float(v))
    except (TypeError, ValueError):
        return None

def drop_covers(bid, keep=None):
    if os.path.isdir(COVERS):
        for fn in os.listdir(COVERS):
            if fn.startswith('%d-' % bid) and fn.lower().endswith('.jpg') and fn != keep:
                os.remove(os.path.join(COVERS, fn))

def clean_notes(notes):
    out = []
    for n in notes or []:
        t = str(n.get('title') or '').strip()
        if t:
            out.append({'title': t, 'page': str(n.get('page') or '').strip(), 'text': str(n.get('text') or '').strip()})
    return out

def save_notes(bid, notes):
    books = load()
    b = next((x for x in books if x['id'] == bid), None)
    if b is None:
        raise ValueError('Book not found')
    b['notes'] = clean_notes(notes)
    write(books)

def apply(books, d):
    title = str(d.get('title') or '').strip()
    author = str(d.get('author') or '').strip()
    if not title or not author:
        raise ValueError('Book title and author name are required')
    bid = to_num(d.get('id'), int)
    b = next((x for x in books if x['id'] == bid), None) if bid else None
    if b is None:
        b = {'id': max([x['id'] for x in books] + [0]) + 1, 'cover_file': ''}
        books.insert(0, b)
    for k in FIELDS:
        b[k] = str(d.get(k) or '').strip()
    b['title'], b['author'] = title, author
    b['pages'] = to_num(d.get('pages'), int)
    b.pop('rating', None)
    if 'author_bio' in d:
        b['author_bio'] = str(d.get('author_bio') or '').strip()
    if 'notes' in d:
        b['notes'] = clean_notes(d['notes'])
    b.setdefault('notes', [])
    img = d.get('image')
    if img:
        raw = base64.b64decode(img.split(',', 1)[1])
        if not raw.startswith(b'\xff\xd8'):
            raise ValueError('Cover must be a JPEG')
        os.makedirs(COVERS, exist_ok=True)
        name = '%d-%s.jpg' % (b['id'], '-'.join(x for x in (slug(author), slug(title)) if x) or 'book')
        with open(os.path.join(COVERS, name), 'wb') as fh:
            fh.write(raw)
        b['cover_file'] = name
        drop_covers(b['id'], name)
    return b

def save_book(d):
    books = load()
    b = apply(books, d)
    write(books)
    return b['id']

COLS = ['title', 'author', 'year', 'pages', 'genre', 'language', 'description', 'author_bio', 'cover']

def export_csv(template=False):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLS)
    if template:
        w.writerow(['Fiker Eske Mekaber', 'Haddis Alemayehu', '1958', 400, 'Novel', 'Amharic',
                    'A classic Ethiopian love story.', 'Haddis Alemayehu was an Ethiopian novelist and diplomat.', 'fiker.jpg'])
    else:
        for b in load():
            w.writerow([b.get(k) if b.get(k) is not None else '' for k in COLS[:-1]] + [b.get('cover_file') or ''])
    return ('\ufeff' + out.getvalue()).encode('utf-8')      # BOM so Excel reads Amharic correctly

def import_csv(raw):
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252')
    lines = text.splitlines()
    if not lines:
        raise ValueError('The file is empty')
    rd = csv.DictReader(io.StringIO(text), delimiter=max(',;\t', key=lines[0].count))
    rd.fieldnames = [(f or '').strip().lower() for f in (rd.fieldnames or [])]
    if 'title' not in rd.fieldnames or 'author' not in rd.fieldnames:
        raise ValueError('The CSV needs "title" and "author" columns. Download the blank template to see the format.')
    books = load()
    made = upd = skip = 0
    for row in rd:
        row = {k: (v or '').strip() for k, v in row.items() if k}
        if not row.get('title') or not row.get('author'):
            skip += 1
            continue
        ex = next((b for b in books if b['title'].lower() == row['title'].lower() and b['author'].lower() == row['author'].lower()), None)
        row['id'] = ex['id'] if ex else None
        b = apply(books, row)
        cv = os.path.basename(row.get('cover', ''))
        if cv and os.path.isfile(os.path.join(COVERS, cv)):
            b['cover_file'] = cv
        if ex: upd += 1
        else: made += 1
    write(books)
    return {'created': made, 'updated': upd, 'skipped': skip}

def save_author(d):
    name = str(d.get('name') or '').strip()
    if not name:
        raise ValueError('Author name is required')
    authors = load(AUTH)
    a = next((x for x in authors if x['name'].lower() == name.lower()), None)
    if a is None:
        a = {'id': max([x['id'] for x in authors] + [0]) + 1, 'name': name, 'image': ''}
        authors.append(a)
    a['bio'] = str(d.get('bio') or '').strip()
    img = d.get('image')
    if img:
        raw = base64.b64decode(img.split(',', 1)[1])
        if not raw.startswith(b'\xff\xd8'):
            raise ValueError('Image must be a JPEG')
        os.makedirs(AUTHDIR, exist_ok=True)
        a['image'] = '%d-%s.jpg' % (a['id'], slug(name) or 'author')
        with open(os.path.join(AUTHDIR, a['image']), 'wb') as fh:
            fh.write(raw)
    write(authors, AUTH)
    return a['id']

def delete_author(aid):
    write([x for x in load(AUTH) if x['id'] != aid], AUTH)
    if os.path.isdir(AUTHDIR):
        for fn in os.listdir(AUTHDIR):
            if fn.startswith('%d-' % aid):
                os.remove(os.path.join(AUTHDIR, fn))

def delete_book(bid):
    write([x for x in load() if x['id'] != bid])
    drop_covers(bid)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype='application/json', extra=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def js(self, code, obj):
        self.reply(code, json.dumps(obj).encode())

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ('', '/'):
            p = '/index.html'
        name = p.lstrip('/')
        if name in PAGES and os.path.isfile(os.path.join(BASE, name)):
            with open(os.path.join(BASE, name), 'rb') as fh:
                return self.reply(200, fh.read(), 'text/html; charset=utf-8')
        if name in ASSETS and os.path.isfile(os.path.join(BASE, name)):
            with open(os.path.join(BASE, name), 'rb') as fh:
                return self.reply(200, fh.read(), ASSETS[name])
        if p == '/data/books.json':
            return self.reply(200, json.dumps(load(), ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')
        if p == '/api/export.csv':
            tpl = 'template' in urlparse(self.path).query
            return self.reply(200, export_csv(tpl), 'text/csv; charset=utf-8',
                              {'Content-Disposition': 'attachment; filename="%s"' % ('books-template.csv' if tpl else 'books.csv')})
        if p == '/data/authors.json':
            return self.reply(200, json.dumps(load(AUTH), ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')
        if p.startswith('/authors/'):
            fn = os.path.basename(unquote(p[len('/authors/'):]))
            path = os.path.join(AUTHDIR, fn)
            if fn.lower().endswith(('.jpg', '.jpeg')) and os.path.isfile(path):
                with open(path, 'rb') as fh:
                    return self.reply(200, fh.read(), 'image/jpeg')
        if p.startswith('/covers/'):
            fn = os.path.basename(unquote(p[len('/covers/'):]))
            path = os.path.join(COVERS, fn)
            if fn.lower().endswith(('.jpg', '.jpeg')) and os.path.isfile(path):
                with open(path, 'rb') as fh:
                    return self.reply(200, fh.read(), 'image/jpeg')
        self.reply(404, b'Not found', 'text/plain')

    def do_POST(self):
        p = urlparse(self.path).path
        nm = re.fullmatch(r'/api/books/(\d+)/notes', p)
        if not nm and p not in ('/api/books', '/api/import', '/api/authors'):
            return self.reply(404, b'')
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n > 25_000_000:
                raise ValueError('Request too large')
            raw = self.rfile.read(n)
            if nm:
                save_notes(int(nm.group(1)), json.loads(raw).get('notes'))
                return self.js(200, {'ok': True})
            self.js(200, import_csv(raw) if p == '/api/import' else {'id': (save_author if p == '/api/authors' else save_book)(json.loads(raw))})
        except Exception as e:
            self.js(400, {'error': str(e)})

    def do_DELETE(self):
        m = re.fullmatch(r'/api/(books|authors)/(\d+)', urlparse(self.path).path)
        if not m:
            return self.reply(404, b'')
        try:
            (delete_book if m.group(1) == 'books' else delete_author)(int(m.group(2)))
            self.js(200, {'ok': True})
        except Exception as e:
            self.js(400, {'error': str(e)})

def main():
    migrate()
    srv = port = None
    for port in range(8000, 8011):
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
            break
        except OSError:
            continue
    if not srv:
        print('Could not find a free port (8000-8010). Close other programs and try again.')
        return
    url = 'http://localhost:%d/' % port
    print('Ethiopian Books & Authors (local editor) is running.\n  Catalog: %s\n  Add books: %sadmin.html\n  Saved in: %s and %s\nWhen you are done, run publish.bat to send changes to GitHub.\nPress Ctrl+C (or close this window) to stop.' % (url, url, DATA, COVERS))
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()
