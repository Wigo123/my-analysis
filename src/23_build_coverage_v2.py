"""Build a separate source-reviewed catalog, preserving frozen v1 and raw files."""
import datetime as dt,hashlib,json,re,sqlite3,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
VERSION='reviewed-career-supplement-v2'
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def normal(s):
    s=re.sub(r'\s*\(\d+\)$','',str(s)).strip().casefold()
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c)).split())
def positive(f,club=False):
    return isinstance(f,dict) and f.get('level')=='senior' and f.get('actual_appearance') is True and bool(f.get('sources')) and (not club or f.get('competitive') is True)
def validate(p,club_ids,nations):
    if not p.get('name') or not p.get('reviewer') or not p.get('checked_date'):raise ValueError('Missing reviewed identity/provenance')
    if p.get('birth_date'):
        dt.date.fromisoformat(p['birth_date'])
        if not p.get('birth_sources'):raise ValueError('Uncorroborated birth date')
    if not p['clubs'] or any(k not in club_ids or not positive(v,True) for k,v in p['clubs'].items()):raise ValueError('Club evidence must be actual senior competitive participation in selected scope')
    if any(k not in nations or not positive(v) for k,v in p['nations'].items()):raise ValueError('Nation evidence must be actual senior representation')
    for f in list(p['clubs'].values())+list(p['nations'].values()):
        if not f.get('finding') or not f.get('access'):raise ValueError('Missing source interpretation/access notes')
        if any(not u.startswith('https://') for u in f['sources']):raise ValueError('Expected public HTTPS evidence')
def preserved():
    receipt=json.loads((ROOT/'data/derived/evaluation_preparation_receipt.json').read_text())
    if any(sha(ROOT/p)!=h for p,h in receipt['file_sha256'].items()):raise ValueError('Frozen receipt mismatch')
    return receipt['file_sha256']
def main():
    frozen=preserved()
    # Explicit original answer allowlist: never inspect/hash human grader notes.
    stems=['5a8247c69c1d730f_page0','expanded_7689eb6cdae2c20a','nation_c9731af6c448bb0f','26478359e1ced3b2_page0']
    snapshot={f'outputs/answers/{stem}{suffix}':sha(ROOT/f'outputs/answers/{stem}{suffix}') for stem in stems for suffix in ['.json','.md']}
    raw={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'data/raw').rglob('*') if p.is_file()}
    scope=json.loads((ROOT/'historical_scope36_policy.json').read_text());club_ids={c['id'] for c in scope['clubs']}
    with sqlite3.connect((ROOT/'data/derived/senior_nations.sqlite').as_uri()+'?mode=ro',uri=True) as nd:
        nations={r[0] for r in nd.execute('select nation from registry')}
    with sqlite3.connect((ROOT/'data/derived/historical_scope36.sqlite').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        profiles=[dict(r) for r in db.execute('select player_id,player_name,birth_year,birth_value from profiles')]
    by_id={r['player_id']:r for r in profiles};by_name={}
    for p in profiles:by_name.setdefault(normal(p['player_name']),[]).append(p)
    old=json.loads((ROOT/'data/derived/historical_scope36_verification.json').read_text())['players']
    old_n=json.loads((ROOT/'data/derived/senior_nation_reviews.json').read_text())['players']
    people={};baseline_conditions=0
    for pid,review in old.items():
        p=by_id[pid];clubs={}
        for cid,f in review.get('clubs',{}).items():
            if f.get('senior_competitive_verified') is True and f.get('sources'):
                clubs[cid]=dict(level='senior',competitive=True,actual_appearance=True,sources=f['sources'],
                  finding='Preserved frozen agent-reviewed senior competitive condition.',access='Inherited source-strength/access caveats: '+review.get('notes',''),origin='frozen-v1')
        if not clubs:continue
        ns={n:{**f,'finding':f.get('notes','Preserved senior participation review.'),'access':'Inherited frozen agent-reviewed source notes','origin':'frozen-v1'} for n,f in old_n.get(pid,{}).items() if positive(f)}
        verified_birth=review.get('birth_year_verified') is True and bool(review.get('birth_sources'))
        people['source:'+pid]=dict(entity_id='source:'+pid,source_player_id=pid,name=p['player_name'],
            birth_year=review.get('birth_year') if verified_birth else None,birth_date=None,
            birth_sources=review.get('birth_sources',[]) if verified_birth else [],clubs=clubs,nations=ns,
            reviewer='Codex; inherited agent-reviewed evidence',checked_date=review.get('checked_date','2026-11-23'),identity_link='frozen source ID',origins=['frozen-v1'])
        baseline_conditions+=len(clubs)
    source_path=ROOT/'data/derived/career_v2_reviewed_sources.json';doc=json.loads(source_path.read_text(encoding='utf-8'))
    if doc['version']!=VERSION:raise ValueError('Source version mismatch')
    for path,digest in doc['input_sha256'].items():
        if sha(ROOT/path)!=digest:raise ValueError('Reviewed source input changed')
    matched=unlinked=0;seen=set();newclub=newnation=0
    for record in doc['people']:
        validate(record,club_ids,nations)
        key=(normal(record['name']),record.get('birth_date'))
        if key in seen:raise ValueError('Duplicate supplement identity')
        seen.add(key)
        candidates=by_name.get(normal(record['name']),[])
        exact=[r for r in candidates if r['birth_value']==record.get('birth_date')]
        if len(exact)>1 or candidates and not exact:raise ValueError('Conflicting or ambiguous source identity; explicit review needed')
        pid=exact[0]['player_id'] if exact else None
        eid='source:'+pid if pid else 'external:'+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:20]
        matched+=pid is not None;unlinked+=pid is None
        if eid not in people:
            people[eid]=dict(entity_id=eid,source_player_id=pid,name=record['name'],birth_year=None,birth_date=None,birth_sources=[],clubs={},nations={},origins=[],reviewer=record['reviewer'],checked_date=record['checked_date'])
        p=people[eid]
        if p['birth_year'] is not None and p['birth_year']!=int(record['birth_date'][:4]):raise ValueError('Birth-year conflict')
        p.update(birth_date=record['birth_date'],birth_year=int(record['birth_date'][:4]),birth_sources=record['birth_sources'],identity_link='Unique normalized full name + full birth date' if pid else 'External source identity; absent from source profiles, no invented source ID')
        for cid,f in record['clubs'].items():
            newclub+=cid not in p['clubs'];p['clubs'][cid]={**f,'origin':VERSION}
        for n,f in record['nations'].items():
            newnation+=n not in p['nations'];p['nations'][n]={**f,'origin':VERSION}
        p['origins'].append(VERSION)
    for p in people.values():validate(p,club_ids,nations)
    # No identification fields in the aggregate manifest/report.
    count=dict(source_profiles_scanned=len(profiles),frozen_review_people=len(old),frozen_review_people_retained=sum('frozen-v1' in p['origins'] for p in people.values()),
      supplement_people=len(doc['people']),unique_source_identity_matches=matched,external_only_identities=unlinked,
      catalog_people=len(people),baseline_club_conditions=baseline_conditions,new_club_conditions=newclub,new_nation_conditions=newnation,
      catalog_club_conditions=sum(len(p['clubs']) for p in people.values()),catalog_nation_conditions=sum(len(p['nations']) for p in people.values()),
      duplicate_supplement_identities=0,missing_supplement_birth_dates=sum(not p.get('birth_date') for p in doc['people']))
    watched={**frozen,**{p:sha(ROOT/p) for p in ['data/derived/historical_scope36.sqlite','data/derived/senior_nations.sqlite']}}
    out=ROOT/'data/derived/career_v2_catalog.json'
    out.write_text(json.dumps({'version':VERSION,'people':list(people.values())},indent=2,ensure_ascii=False),encoding='utf-8')
    manifest=dict(version=VERSION,date='2026-11-23',counts=count,catalog_sha256=sha(out),source_review_sha256=sha(source_path),
      frozen_file_sha256=watched,raw_file_sha256=raw,preexisting_answer_sha256=snapshot,builder_sha256=sha(Path(__file__)),
      source_preparer_sha256=sha(ROOT/'src/22_prepare_coverage_sources.py'),model='Codex; exact model label unavailable',model_calls_in_scripts=0,randomness='none',
      limitation='Bounded agent-reviewed supplement; not complete historical careers or senior cap totals; not independent human gold.')
    assert all(sha(ROOT/p)==h for p,h in {**watched,**raw,**snapshot}.items())
    (ROOT/'data/derived/career_v2_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (ROOT/'results/career_v2_coverage.json').write_text(json.dumps(count,indent=2),encoding='utf-8')
    (ROOT/'results/career_v2_coverage.md').write_text('# Version 2 coverage build\n\nGenerated only by src/23_build_coverage_v2.py.\n\n'+ '\n'.join(f'- {k}: {v}' for k,v in count.items())+'\n\n'+manifest['limitation']+'\n\nAll raw files, eight allowlisted original evaluation answer files and frozen receipt files remain byte-identical. Name/full-birthday conflicts fail closed; unmatched identities have separate external keys, never invented source IDs. All original candidate/season data remain untouched.\n',encoding='utf-8')
    print(json.dumps(count,indent=2))
if __name__=='__main__':main()
