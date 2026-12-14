"""Read-only synthetic source adapter and local review ledger."""
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
TEMPLATE = 'completeness-v1'
ACTORS = {'analyst-demo': 'analyst', 'reviewer-demo': 'reviewer', 'viewer-demo': 'viewer'}
CASES = ('TEST-01', 'TEST-02')
DOCS = ('NAME', 'PROOF')

class Refusal(ValueError):
    """Operation not allowed or conflicting."""

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')

def sha(data):
    return hashlib.sha256(data).hexdigest()

def role(actor, expected):
    if ACTORS.get(actor) != expected:
        raise Refusal('Для этой операции не хватает полномочий.')

class Adapter:
    def __init__(self, base):
        self.base = Path(base).resolve(strict=True)
        if not self.base.is_dir():
            raise Refusal('Нет каталога источника.')

    def path(self, parts):
        candidate = self.base
        for part in parts:
            if not isinstance(part, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', part) is None:
                raise Refusal('Недопустимый путь.')
            candidate = candidate / part
            if candidate.is_symlink() or candidate.is_junction():
                raise Refusal('Ссылки на каталоги или файлы не разрешены.')
        if not candidate.resolve().is_relative_to(self.base):
            raise Refusal('Путь за пределами каталога.')
        return candidate

    def bytes(self, candidate, max_bytes=65536):
        if not candidate.is_file():
            raise Refusal('Источник отсутствует или не является файлом.')
        with candidate.open('rb') as f:
            raw = f.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise Refusal('Размер источника выше лимита.')
        return raw

    def read_case(self, actor, case_id):
        role(actor, 'analyst')
        if case_id not in CASES:
            raise Refusal('Такой ID не входит в синтетический набор.')
        registry = self.bytes(self.path(('registry.json',)))
        try:
            reg = json.loads(registry)
            required = reg['cases'][case_id]['required']
            revision = reg['revision']
            if not isinstance(revision, str) or not isinstance(required, list) or not required or not all(isinstance(d,str) and d in DOCS for d in required) or len(set(required)) != len(required):
                raise ValueError('schema')
        except (KeyError, ValueError, TypeError) as e:
            raise Refusal('Реестр не соответствует схеме.') from e
        documents = []
        for doc in sorted(required):
            fn = doc + '.txt'
            candidate = self.path((case_id, fn))
            if candidate.exists():
                raw = self.bytes(candidate)
                documents.append({'kind': doc, 'exists': True, 'source': case_id + '/' + fn, 'sha256': sha(raw)})
            else:
                documents.append({'kind':doc,'exists':False,'source':case_id + '/' + fn,'sha256':None})
        return {'case_id':case_id,'registry':{'source':'registry.json','version':revision,'sha256':sha(registry)},'documents':documents}

class Ledger:
    def __init__(self, db, adapter):
        self.db = Path(db)
        self.adapter = adapter
        with self.session() as c:
            c.execute('CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, template TEXT NOT NULL, case_id TEXT NOT NULL, author TEXT NOT NULL, sourcehash TEXT NOT NULL, draft BLOB NOT NULL, manifest BLOB NOT NULL, state TEXT NOT NULL, UNIQUE(template,case_id))')
            c.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), state TEXT NOT NULL, actor TEXT NOT NULL, evidence TEXT NOT NULL, ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')

    @contextmanager
    def session(self):
        c = sqlite3.connect(self.db)
        try:
            c.row_factory = sqlite3.Row
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def create(self, actor, template, case_id):
        role(actor, 'analyst')
        if template != TEMPLATE:
            raise Refusal('Неизвестный шаблон.')
        source = self.adapter.read_case(actor, case_id)
        sourcehash = sha(canonical(source))
        missing = [d['kind'] for d in source['documents'] if not d['exists']]
        draft = canonical({'schema':'draft-v1','case_id':case_id,'template':template,'sources':source,'missing':missing,'note':('Комплект неполный: ' + ', '.join(missing)) if missing else 'Комплект полный по тестовому реестру.'})
        manifest = canonical({'schema':'manifest-v1','package_version':VERSION,'source_sha256':sourcehash,'draft_sha256':sha(draft),'case_id':case_id,'template':template})
        self.verify(draft, manifest)
        with self.session() as c:
            row = c.execute('SELECT * FROM runs WHERE template=? AND case_id=?', (template,case_id)).fetchone()
            if row:
                if row['sourcehash'] != sourcehash:
                    raise Refusal('Конфликт: источники изменились. Прежний черновик сохранён.')
                return row['id'], False
            run = c.execute('INSERT INTO runs(template,case_id,author,sourcehash,draft,manifest,state) VALUES (?,?,?,?,?,?,?)',(template,case_id,actor,sourcehash,draft,manifest,'draft')).lastrowid
            self.event(c, run, 'draft', actor, sha(manifest))
            return run, True

    @staticmethod
    def event(c,run,state,actor,evidence):
        c.execute('INSERT INTO history(run_id,state,actor,evidence) VALUES (?,?,?,?)',(run,state,actor,evidence))

    @staticmethod
    def verify(draft, manifest):
        d, m = json.loads(draft), json.loads(manifest)
        expected = {'schema':'manifest-v1','package_version':VERSION,'source_sha256':sha(canonical(d['sources'])),'draft_sha256':sha(draft),'case_id':d['case_id'],'template':d['template']}
        if m != expected or d.get('schema') != 'draft-v1':
            raise Refusal('Manifest не соответствует черновику.')
        return True

    @staticmethod
    def find(c, run):
        row = c.execute('SELECT * FROM runs WHERE id=?',(run,)).fetchone()
        if row is None:
            raise Refusal('Результат не найден.')
        return row

    def get(self, actor, run):
        if ACTORS.get(actor) not in ('analyst','reviewer'):
            raise Refusal('История для этой роли недоступна.')
        with self.session() as c:
            row = self.find(c, run)
            if ACTORS[actor] == 'reviewer' and row['state'] == 'draft':
                raise Refusal('Черновик ещё не передан на ревью.')
            data = dict(row)
            self.verify(data['draft'], data['manifest'])
            data['history'] = [dict(x) for x in c.execute('SELECT state,actor,evidence,ts FROM history WHERE run_id=? ORDER BY id',(run,))]
            return data

    def list(self, actor):
        if ACTORS.get(actor) not in ('analyst','reviewer'):
            raise Refusal('История для этой роли недоступна.')
        with self.session() as c:
            q = 'SELECT id,case_id,state FROM runs'
            if ACTORS[actor] == 'reviewer':
                q += " WHERE state != 'draft'"
            return [dict(x) for x in c.execute(q + ' ORDER BY id')]

    def submit(self, actor, run):
        role(actor, 'analyst')
        with self.session() as c:
            row = self.find(c, run)
            if row['author'] != actor or row['state'] != 'draft':
                raise Refusal('Передавать можно только свой черновик.')
            self.verify(row['draft'],row['manifest'])
            c.execute("UPDATE runs SET state='in_review' WHERE id=?",(run,))
            self.event(c, run, 'in_review', actor, sha(row['manifest']))

    def review(self, actor, run, expected, verdict, comment):
        role(actor, 'reviewer')
        if verdict not in ('review_pass','changes_requested') or not isinstance(comment,str) or not 1 <= len(comment.strip()) <= 500:
            raise Refusal('Нужны вердикт и комментарий до 500 символов.')
        with self.session() as c:
            row = self.find(c, run)
            self.verify(row['draft'],row['manifest'])
            if row['author'] == actor or row['state'] != 'in_review' or sha(row['manifest']) != expected:
                raise Refusal('Нет независимого ревью этой версии.')
            c.execute('UPDATE runs SET state=? WHERE id=?',(verdict,run))
            self.event(c, run, verdict, actor, canonical({'manifest_sha256':expected,'comment':comment.strip()}).decode())
