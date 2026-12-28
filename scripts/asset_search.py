"""Bound SQL search. All ranking uses catalog measurements, never asset playback."""
import json
import math
from pathlib import Path
import re

from . import asset_features
from .asset_features import SCALARS, labels
from .asset_store import asset, provenance, reference, uses_fts

# weight, distance scale, logarithmic
DISTANCES = {
    "centroid_hz": (2.,3.,True), "rolloff85_hz": (1.,3.,True),
    "flatness": (1.,.5,False), "low": (1.,.6,False), "mid": (1.,.6,False),
    "high": (1.,.6,False), "crest_db": (1.,24.,False), "dynamic_db": (.75,60.,False),
    "onset_density": (1.,8.,False), "silence_ratio": (1.,1.,False),
    "stereo_correlation": (.5,2.,False), "duration_s": (.5,4.,True),
    "rms_dbfs": (.25,36.,False)
}
FILTERS = ("duration_s",*SCALARS)
BASE = """FROM assets a JOIN libraries l USING(library_id) JOIN content c USING(sha256) """
COLUMNS = """a.asset_id,a.library_id,a.filename,a.relative_path,a.sha256,a.description,a.tags,
    a.size,a.mtime_ns,
    a.category,a.keywords,l.root,l.name,l.vendor,l.product,l.license_status,l.document,
    l.license_info,l.metadata,c.duration_s,c.sample_rate_hz,c.channels,c.format,c.profile,
    c.analysis_version,""" + ",".join("c."+k for k in SCALARS)


def result(row):
    item = dict(row)
    item["path"] = str(Path(item.pop("root")) / item["relative_path"])
    for key in ("keywords","tags","metadata","details"):
        if key in item and item[key]:
            item[key] = json.loads(item[key])
    if item.get("status", "ready") == "ready":
        item["source_ref"] = reference(row)
        item["mix_source"] = dict(type="asset", **reference(row))
    return item


def inspect(db, aid):
    row = asset(db,aid)
    item = result(row)
    item.pop("search_text",None)
    item["online"] = Path(item["path"]).is_file()
    if item["details"]:
        item["possible_catid"] = labels(Path(item["filename"]), item["details"]["embedded"])["possible_catid"]
    item["duplicates"] = [r[0] for r in db.execute("""SELECT asset_id FROM assets
        WHERE sha256=? AND asset_id!=? AND status='ready' ORDER BY asset_id LIMIT 100""",
        (row["sha256"],aid))]
    return item


def comparison(db, aid, duration_weight, level_weight):
    row = asset(db,aid)
    if row["status"] != "ready" or row["analysis_version"] != asset_features.VERSION:
        raise ValueError("Reference asset is not ready")
    data = json.loads(row["details"])
    target = data["features"] | {"duration_s":data["duration_s"]}
    distances = []
    params = []
    scales = {}
    db.create_function("octaves", 1, lambda x: math.log2(max(.001,x)), deterministic=True)
    for key, (weight, span, log) in DISTANCES.items():
        weight = {"duration_s":duration_weight, "rms_dbfs":level_weight}.get(key,weight)
        value = target[key]
        if value is None or not weight:
            continue
        expr = f"c.{key}"
        if log:
            expr = f"octaves({expr})"
            value = math.log2(max(.001,value))
        distances.append(f"CASE WHEN c.{key} IS NULL THEN ? ELSE ? * min(1.0,abs({expr}-?)/?) END")
        params.extend([weight,weight,value,span])
        scales[key] = weight
    if not scales or set(scales) <= {"duration_s","rms_dbfs"}:
        raise ValueError("Insufficient reference measurements")
    return "1.0-(" + "+".join(distances) + f")/{sum(scales.values())}", params, scales, target


def search(db, query="", *, similar=None, library=None, license_status=None, fmt=None,
           channels=None, sample_rate=None, category=None, tag=None, ranges=None,
           limit=20, offset=0, duration_weight=.5, level_weight=.25):
    if type(limit) is not int or not 1 <= limit <= 200 or type(offset) is not int or offset < 0:
        raise ValueError("Expected limit 1..200 and offset >=0")
    for w in (duration_weight,level_weight):
        if type(w) not in (int,float) or not 0 <= w <= 10:
            raise ValueError("Expected weights in 0..10")
    if len(query) > 500:
        raise ValueError("Query too long")
    words = list(dict.fromkeys(re.findall(r"[^\W_]+",query.casefold())))
    if (query and not words) or len(words) > 20:
        raise ValueError("Expected 1..20 words")
    table = BASE
    where = ["a.status='ready'", "c.analysis_version=?"]
    params = [asset_features.VERSION]
    text_rank = "0."
    engine = "none"
    if words and uses_fts(db):
        table += " JOIN terms ON terms.rowid=a.row_id "
        where.append("terms MATCH ?")
        params.append(" AND ".join(f'"{word}"*' for word in words))
        text_rank = "(-bm25(terms,4.,3.,4.,3.,1.))"
        engine = "fts5"
    elif words:
        engine = "substring"
        for word in words:
            where.append("instr(a.search_text,?)>0")
            params.append(word)
        text_rank = "1."
    applied = {}
    for name, value in (("library_id",library),("license_status",license_status),("format",fmt),
                        ("channels",channels),("sample_rate_hz",sample_rate),("category",category)):
        if value is not None:
            where.append(f"{name}=? COLLATE NOCASE")
            params.append(value)
            applied[name] = value
    if tag:
        where.append("""EXISTS(SELECT 1 FROM json_each(a.tags) WHERE value=? COLLATE NOCASE
                     UNION ALL SELECT 1 FROM json_each(a.keywords) WHERE value=? COLLATE NOCASE)""")
        params.extend([tag,tag])
        applied["tag"] = tag
    for key, value in (ranges or {}).items():
        mode, _, field = key.partition("_")
        if mode not in ("min","max") or field not in FILTERS or not math.isfinite(value):
            raise ValueError("Invalid measurement filter")
        where.append("c."+field+(">=" if mode=="min" else "<=")+"?")
        params.append(value)
        applied[key] = value
    acoustic, first, weights, target = "NULL", [], {}, {}
    if similar:
        acoustic, first, weights, target = comparison(db, similar, duration_weight, level_weight)
        where.append("a.asset_id<>?")
        params.append(similar)
    # MATERIALIZED makes BM25 evaluation independent of outer sorting.
    sql = f"""WITH hits AS MATERIALIZED (
       SELECT a.row_id AS rid,{text_rank} AS relevance, {acoustic} AS closeness
       {table} WHERE {' AND '.join(where)}
       ), ranked AS (
       SELECT *, relevance/(relevance+.01) AS text_score FROM hits)
       SELECT {COLUMNS},text_score,closeness, """
    score = "0."
    if words and similar:
        score = ".4*text_score+.6*closeness"
    elif words:
        score = "text_score"
    elif similar:
        score = "closeness"
    sql += score + " AS score " + BASE + """ JOIN ranked ON ranked.rid=a.row_id
           ORDER BY score DESC, a.relative_path, a.asset_id LIMIT ? OFFSET ?"""
    rows = db.execute(sql, first + params + [limit+1, offset]).fetchall()
    items = []
    for row in rows[:limit]:
        item = result(row)
        # Only load JSON metadata for the requested page, never for all candidates.
        data = json.loads(db.execute("SELECT details FROM content WHERE sha256=?",
                                     (item["sha256"],)).fetchone()[0])
        item["partial"] = data["partial"]
        item["frames"] = data["frames"]
        item["subtype"] = data["subtype"]
        item["analyzed_s"] = data["features"]["analyzed_s"]
        item["warnings"] = data["warnings"]
        item["features_version"] = data["analysis_version"]
        item["features"] = {k:item.pop(k) for k in SCALARS}
        item["explanation"] = dict(words=words,text_score=item.pop("text_score"),
            acoustic_score=item.pop("closeness"), required=applied, reference=similar,
            license_evidence=item["license_status"])
        if similar:
            deltas = {}
            for key in weights:
                value = item["duration_s"] if key == "duration_s" else item["features"][key]
                deltas[key] = None if value is None else value - target[key]
            item["explanation"]["difference_from_reference"] = deltas
        items.append(item)
    return dict(count=len(items),limit=limit,offset=offset,
                next_offset=offset+limit if len(rows)>limit else None,
                engine=engine,weights=weights,results=items)


def stats(db):
    def rows(sql):
        return [dict(row) for row in db.execute(sql)]
    return dict(schema_version=db.execute("PRAGMA user_version").fetchone()[0],fts5=uses_fts(db),
                libraries=[dict(row,progress=json.loads(row["progress"] or "{}")) for row in
                           rows("SELECT library_id,scan_status,progress FROM libraries ORDER BY library_id")],
                statuses=rows("SELECT library_id,status,count(*) AS files FROM assets GROUP BY library_id,status"),
                unique_ready=db.execute("SELECT count(DISTINCT sha256) FROM assets WHERE status='ready'").fetchone()[0],
                duplicate_copies=db.execute("SELECT count(*)-count(DISTINCT sha256) FROM assets WHERE status='ready'").fetchone()[0],
                issues=rows("SELECT * FROM scan_issues LIMIT 100"))
