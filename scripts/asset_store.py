"""Private SQLite catalog and pinned, read-only production references."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

from .asset_features import SCALARS, VERSION

SCHEMA = 1
LICENSES = ("unknown", "document", "confirmed", "restricted")
DEFAULT_DB = Path(__file__).resolve().parents[1] / "workspace" / "assets.sqlite3"


def pack(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def db_file(filename=None):
    return Path(filename or os.getenv("THEPICAUDIO_ASSET_DB") or DEFAULT_DB).resolve()


def open_db(filename=None, *, readonly=False):
    path = db_file(filename)
    if path.suffix.lower() not in (".sqlite3",".sqlite",".db"):
        raise ValueError("Expected .sqlite3, .sqlite or .db")
    if not readonly:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path.as_uri() + ("?mode=ro" if readonly else "?mode=rwc"),
                         uri=True, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=15000")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0 and not readonly:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if (db.execute("SELECT count(*) FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone()[0]
                    or db.execute("PRAGMA user_version").fetchone()[0]):
                raise ValueError("Refusing to initialize an existing database")
            for statement in TABLES:
                db.execute(statement)
            try:
                db.execute("CREATE VIRTUAL TABLE terms USING fts5(filename,description,tags,category,library,tokenize='unicode61')")
                fts = 1
            except sqlite3.OperationalError as exc:
                if "no such module" not in str(exc):
                    raise
                fts = 0
            db.execute("INSERT INTO config VALUES(?,?)", (SCHEMA,fts))
            db.execute(f"PRAGMA user_version={SCHEMA}")
    elif (version != SCHEMA or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='config'").fetchone()
            or not db.execute("SELECT 1 FROM config WHERE schema_version=?", (SCHEMA,)).fetchone()):
        db.close()
        raise ValueError("Incompatible asset database schema")
    if not readonly:
        db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA trusted_schema=OFF")
    return db


TABLES = [
    "CREATE TABLE config(schema_version INTEGER,fts5 INTEGER)",
    """CREATE TABLE libraries(
        library_id TEXT PRIMARY KEY, name TEXT NOT NULL, root TEXT NOT NULL UNIQUE COLLATE NOCASE,
        vendor TEXT, product TEXT, license_status TEXT NOT NULL, license_info TEXT, document TEXT,
        metadata TEXT, scan_status TEXT DEFAULT 'new', token TEXT, progress TEXT)""",
    """CREATE TABLE content(
        sha256 TEXT PRIMARY KEY, analysis_version INTEGER, profile TEXT, details TEXT,
        duration_s REAL, sample_rate_hz INTEGER, channels INTEGER, format TEXT,
        """ + ",".join(name+" REAL" for name in SCALARS) + ")",
    """CREATE TABLE assets(
        row_id INTEGER PRIMARY KEY, asset_id TEXT UNIQUE NOT NULL,
        library_id TEXT NOT NULL REFERENCES libraries ON DELETE CASCADE,
        relative_path TEXT NOT NULL, filename TEXT NOT NULL, size INTEGER, mtime_ns INTEGER,
        sha256 TEXT REFERENCES content, status TEXT NOT NULL, error TEXT,
        description TEXT, category TEXT, keywords TEXT, tags TEXT NOT NULL DEFAULT '[]',
        search_text TEXT, seen TEXT, UNIQUE(library_id,relative_path))""",
    "CREATE INDEX assets_hash ON assets(sha256)",
    "CREATE INDEX assets_active ON assets(library_id,status,asset_id)",
    "CREATE INDEX assets_status ON assets(status,asset_id)",
    "CREATE INDEX content_length ON content(duration_s)",
    "CREATE INDEX content_audio ON content(format,sample_rate_hz,channels)",
    "CREATE INDEX content_centroid ON content(centroid_hz)",
    "CREATE INDEX content_rms ON content(rms_dbfs)",
    """CREATE TABLE scan_issues(library_id TEXT REFERENCES libraries ON DELETE CASCADE,
        relative_path TEXT, error TEXT)"""
]


def uses_fts(db):
    return bool(db.execute("SELECT fts5 FROM config").fetchone()[0])


def libraries(db):
    for row in db.execute("SELECT * FROM libraries ORDER BY library_id"):
        lib = dict(row)
        for key in ("progress","metadata"):
            lib[key] = json.loads(lib[key]) if lib[key] else {}
        yield lib


def library(db, lid):
    row = db.execute("SELECT * FROM libraries WHERE library_id=?", (lid,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown library: {lid}")
    return dict(row)


def register(db, lid, name, root, vendor="", product="", status="unknown", info="",
             document=None, metadata=None, reconnect=False, edit=False):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",lid) or not name.strip():
        raise ValueError("Expected library ID and non-empty name")
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or Path(db.execute("PRAGMA database_list").fetchone()[2]).is_relative_to(root):
        raise ValueError("Choose a directory separate from the database")
    if (metadata is not None and not isinstance(metadata, dict)) or status not in LICENSES:
        raise ValueError("Invalid metadata or license status")
    if status == "confirmed" and not info.strip():
        raise ValueError("Record the user's explicit license confirmation")
    if document:
        file = Path(document)
        if file.anchor or ".." in file.parts or not (root/file).resolve().is_relative_to(root):
            raise ValueError("Expected local license document relative to root")
        if not (root/file).is_file():
            raise ValueError("License document not found")
        if status == "unknown":
            status = "document"
    if status == "document" and not document:
        raise ValueError("Document status requires a local document")
    with db:
        if edit:
            library(db,lid)
            db.execute("""UPDATE libraries SET name=?,vendor=?,product=?,license_status=?,
                       license_info=?,document=?,metadata=?,token=NULL WHERE library_id=?""",
                       (name,vendor,product,status,info,document,pack(metadata or {}),lid))
            fts = uses_fts(db)
            for item in db.execute("SELECT * FROM assets WHERE library_id=?", (lid,)):
                update_text(db,dict(item) | dict(name=name,vendor=vendor,product=product),fts)
        elif reconnect:
            library(db,lid)
            db.execute("UPDATE libraries SET root=?,token=NULL,scan_status='relinked' WHERE library_id=?",
                       (str(root),lid))
            db.execute("UPDATE assets SET status='stale' WHERE library_id=? AND status!='missing'", (lid,))
        else:
            db.execute("""INSERT INTO libraries(library_id,name,root,vendor,product,license_status,
                       license_info,document,metadata) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (lid,name,str(root),vendor,product,status,info,document,pack(metadata or {})))
    return library(db,lid)


def remove(db, lid):
    library(db,lid)
    with db:
        if uses_fts(db):
            db.execute("DELETE FROM terms WHERE rowid IN (SELECT row_id FROM assets WHERE library_id=?)",(lid,))
        db.execute("DELETE FROM libraries WHERE library_id=?",(lid,))
        prune(db)


def prune(db):
    db.execute("DELETE FROM content WHERE NOT EXISTS (SELECT 1 FROM assets a WHERE a.sha256=content.sha256)")


def update_text(db, row, fts):
    values = [row["filename"]+" "+row["relative_path"], row["description"] or "",
              " ".join(json.loads(row["keywords"] or "[]") + json.loads(row["tags"])),
              row["category"] or "", row["name"]+" "+row["vendor"]+" "+row["product"]]
    db.execute("UPDATE assets SET search_text=? WHERE row_id=?",
               (" ".join(values).casefold(),row["row_id"]))
    if fts:
        db.execute("DELETE FROM terms WHERE rowid=?", (row["row_id"],))
        db.execute("INSERT INTO terms(rowid,filename,description,tags,category,library) VALUES(?,?,?,?,?,?)",
                   (row["row_id"], *values))


def set_tags(db, aid, tags):
    if not isinstance(tags,list) or any(not isinstance(t,str) or not t.strip() for t in tags):
        raise ValueError("Expected non-empty tag strings")
    with db:
        row = dict(asset(db, aid))
        row["tags"] = pack(sorted(set(tags)))
        db.execute("UPDATE assets SET tags=? WHERE asset_id=?", (row["tags"],aid))
        update_text(db,row,uses_fts(db))


def asset(db, aid):
    row = db.execute("""SELECT a.*,l.name,l.vendor,l.product,l.root,l.license_status,l.license_info,
        l.document,l.metadata,c.details,c.analysis_version,c.profile FROM assets a
        JOIN libraries l USING(library_id) LEFT JOIN content c USING(sha256) WHERE asset_id=?""",
                     (aid,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown asset: {aid}")
    return row


def source_path(root, relative):
    root = Path(root)
    path = root / relative
    if (not path.is_relative_to(root) or root.resolve(strict=True) != root or
            path.resolve(strict=True) != path or not path.is_file()):
        raise ValueError("Asset is outside its registered root or not a regular file")
    return path


def provenance(row):
    return {k:row[k] for k in ("asset_id","library_id","sha256","relative_path","name","vendor",
                                "product","license_status","license_info","document")} | {
        "metadata":json.loads(row["metadata"])}


def reference(row):
    return {key:row[key] for key in ("asset_id","library_id","sha256")}


def resolve(ref, filename=None):
    if not isinstance(ref,dict) or set(ref) != {"asset_id","library_id","sha256"}:
        raise ValueError("Expected a pinned asset reference")
    db = open_db(filename, readonly=True)
    try:
        row = asset(db, ref["asset_id"])
        if (row["status"] != "ready" or reference(row) != ref
                or not re.fullmatch("[a-f0-9]{64}", row["sha256"])):
            raise ValueError("Stale asset, hash or library mismatch; re-index and review")
        path = source_path(row["root"],row["relative_path"])
        with path.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest() != row["sha256"]:
                raise ValueError("Asset changed; re-index before rendering")
        return path, provenance(row)
    finally:
        db.close()
