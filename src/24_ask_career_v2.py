"""Non-evaluation career endpoint with separately reviewed historical supplement.

Frozen evaluation runs continue to use src/12_ask_career.py. This endpoint makes
zero model calls. Python 3.12 standard library; all paths relative to project.
"""
import argparse,hashlib,importlib.util,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'src'/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
OLD=load('frozen_router_v2','12_ask_career.py')
B=load('coverage_builder_helpers','23_build_coverage_v2.py')
class CoverageError(ValueError):pass
def catalog(root=ROOT):
    root=Path(root);mp=root/'data/derived/career_v2_manifest.json'
    manifest=json.loads(mp.read_text(encoding='utf-8'))
    paths={'data/derived/career_v2_catalog.json':manifest['catalog_sha256'],
           'data/derived/career_v2_reviewed_sources.json':manifest['source_review_sha256'],**manifest['frozen_file_sha256']}
    if manifest['version']!=B.VERSION or any(B.sha(root/p)!=h for p,h in paths.items()):raise CoverageError('Evidence/policy/index changed; rebuild v2 before querying.')
    doc=json.loads((root/'data/derived/career_v2_catalog.json').read_text(encoding='utf-8'))
    if doc['version']!=B.VERSION:raise CoverageError('Catalog version mismatch')
    return doc['people'],manifest

def select(people,ids,nation=None,low=None,high=None):
    """Pure reviewed-condition intersection; no name-based merging at query time."""
    clubs=[p for p in people if all(B.positive(p['clubs'].get(cid),True) for cid in ids)]
    born=[p for p in clubs if low is None or p.get('birth_year') is not None and bool(p.get('birth_sources')) and low<=p['birth_year']<=high]
    chosen=[p for p in born if nation is None or B.positive(p['nations'].get(nation))]
    return chosen,[{'stage':'reviewed_catalog_people','rows':len(people),'reason':'Versioned reviewed evidence only'},
      {'stage':'all_requested_senior_competitive_clubs','rows':len(clubs),'reason':'Require positive actual senior competitive evidence for every club'},
      {'stage':'optional_inclusive_verified_birth_years','rows':len(born),'reason':'Missing/unverified birth excluded only if birth condition requested'},
      {'stage':'optional_actual_senior_nation','rows':len(chosen),'reason':'Require actual senior representation; never infer citizenship'}]

def ask(request,write=True,root=ROOT):
    if not isinstance(request,dict) or set(request)-OLD.ALLOWED:raise CoverageError('Unsupported request fields; played-in-decade queries remain unsupported.')
    if 'nation' not in request and not any(k in request for k in ['birth_year_from','birth_year_to']):
        return {'coverage_version':'frozen-modern-delegation',**OLD.ask(request,write=write)}
    clubs=request.get('clubs');nation=request.get('nation');birth=any(k in request for k in ['birth_year_from','birth_year_to'])
    if not isinstance(clubs,list) or any(not isinstance(c,str) for c in clubs) or not (1 if 'nation' in request else 2)<=len(clubs)<=36:raise CoverageError('Supply explicit selected first-team clubs; historical intersections need at least two.')
    ids=[OLD.HISTORY.ALIASES.get(' '.join(c.casefold().split())) for c in clubs]
    if None in ids or len(set(ids))!=len(ids):raise CoverageError('Unknown, ambiguous, reserve or repeated club; clarify the first team.')
    if any(k in request for k in ['start_date','end_date']):raise CoverageError('Historical evidence cannot satisfy an exact appearance-date restriction.')
    low=request.get('birth_year_from');high=request.get('birth_year_to')
    if birth:
        try:OLD.HISTORY.birth_bounds(low,high)
        except OLD.HISTORY.HistoricalError as e:raise CoverageError(str(e)) from None
    limit=request.get('limit',50)
    if type(limit) is not int or not 1<=limit<=100:raise CoverageError('Limit must be integer 1–100.')
    mode=request.get('evidence_mode','historical-verified')
    if mode not in {'historical-verified','dataset-supported'}:raise CoverageError('Unknown evidence mode.')
    # Preserve source-candidate semantics: external-only facts are never mislabeled
    # as dataset-derived candidates. Use write=False to avoid old answer overwrite.
    if mode=='dataset-supported':
        result=OLD.ask(request,write=False)
        result['coverage_version']='frozen-dataset-candidates'
        result['warnings'].append('V2 external-only reviewed careers are excluded from dataset-supported mode; use historical-verified for the supplemented catalog.')
        if write:raise CoverageError('For a saved dataset-supported answer use the frozen endpoint explicitly; v2 saves reviewed answers only.')
        return result
    people,manifest=catalog(root)
    if 'nation' in request:
        # Canonical registry is fixed by the frozen index, without reading records.
        import sqlite3
        with sqlite3.connect((ROOT/'data/derived/senior_nations.sqlite').as_uri()+'?mode=ro',uri=True) as db:names=[r[0] for r in db.execute('select nation from registry')]
        try:nation=OLD.NATIONS.resolve_nation(nation,names,json.loads((ROOT/'senior_nation_policy.json').read_text()))
        except OLD.NATIONS.NationError as e:raise CoverageError(str(e)) from None
    selected,trace=select(people,ids,nation,low,high)
    selected.sort(key=lambda p:p['entity_id']);total=len(selected);selected=selected[:limit]
    spec=dict(request=request,version=B.VERSION,catalog_sha256=manifest['catalog_sha256'],source_review_sha256=manifest['source_review_sha256'])
    qid=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    result=dict(route=B.VERSION,coverage_version=B.VERSION,status='matched' if total else 'no_verified_answer',query_id=qid,
      clubs=[OLD.HISTORY.CLUB_NAMES[c] for c in ids],nation=nation,birth_year_from=low,birth_year_to=high,evidence_mode=mode,
      total_matching_players=total,returned_players=len(selected),truncated=total>len(selected),trace=trace+[dict(stage='limit_returned',rows=len(selected),reason='Explicit limit; increase up to 100 if truncated')],
      warnings=['Bounded source-reviewed catalog, not complete historical careers, senior cap totals or an exhaustive answer set.',
        'An empty result means evidence is insufficient; it does not prove that no qualifying player exists.',
        'Official match reports, official career accounts and source-access caveats are preserved per condition in the local answer.',
        'External-only identities are separate from dataset source IDs; no citizenship, registration, bench or reserve inference.',
        'Birth decade is not the decade played; exact appearance-date/played-in-decade restrictions remain unsupported.',
        'Agent-assisted development evidence includes previously reviewed evaluation examples; improvements are not a blind accuracy result.',
        'Frozen v1 evaluation results and modern match window are unchanged.'])
    if write:
        folder=Path(root)/'outputs/answers';folder.mkdir(parents=True,exist_ok=True);path=folder/f'career_v2_{qid[:20]}.json'
        payload=json.dumps({**result,'request_provenance':spec,'people':selected},indent=2,ensure_ascii=False)+'\n'
        if path.exists() and path.read_text(encoding='utf-8')!=payload:raise CoverageError('Existing answer differs; refusing overwrite.')
        if not path.exists():path.write_text(payload,encoding='utf-8')
        lines=['# Reviewed career intersection — version 2','','Generated by src/24_ask_career_v2.py. Identifying evidence: keep local.','',f'Returned {len(selected)} of {total}; senior competitive clubs: {", ".join(result["clubs"])}; represented senior nation: {nation}; inclusive birth years: {low}–{high}.','']
        for p in selected:
            lines += ['## '+p['name'],'',f'Identity: {p["entity_id"]}. Link: {p.get("identity_link","source identity")}. Verified birth year: {p.get("birth_year")}.', '']
            if birth:lines+=['Birth sources:']+['- '+u for u in p['birth_sources']]+['']
            for label,f in [(OLD.HISTORY.CLUB_NAMES[c],p['clubs'][c]) for c in ids]+([(nation,p['nations'][nation])] if nation else []):
                lines += ['### '+label,'',f.get('event','Preserved frozen source condition'),f['finding'],'Access: '+f['access'],'Origin: '+f.get('origin','reviewed supplement'),'']+['- '+u for u in f['sources']]+['']
        lines+=['## Limitations','']+['- '+w for w in result['warnings']]
        md='\n'.join(lines)+'\n';mp=path.with_suffix('.md')
        if mp.exists() and mp.read_text(encoding='utf-8')!=md:raise CoverageError('Existing answer Markdown differs; refusing overwrite.')
        if not mp.exists():mp.write_text(md,encoding='utf-8')
        result['local_answer_file']=str(mp.resolve())
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clubs',nargs='+',required=True);parser.add_argument('--nation')
    parser.add_argument('--birth-year-from',type=int);parser.add_argument('--birth-year-to',type=int)
    parser.add_argument('--limit',type=int,default=50)
    a=parser.parse_args();request={k:v for k,v in vars(a).items() if v is not None}
    try:print(json.dumps(ask(request),indent=2))
    except (CoverageError,OLD.RequestError,OLD.HISTORY.HistoricalError,OLD.NATIONS.NationError,OLD.MODERN.QueryError) as e:print(json.dumps({'status':'error','message':str(e)}));raise SystemExit(2)
    except (OSError,ValueError):print(json.dumps({'status':'error','message':'Evidence unavailable or invalid; inspect local v2 setup.'}));raise SystemExit(2)
if __name__=='__main__':main()
