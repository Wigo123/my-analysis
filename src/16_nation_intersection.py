"""Filter selected club careers by evidenced senior national-team representation."""
from __future__ import annotations
import contextlib,hashlib,importlib.util,json,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'src'/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
HISTORY=load('nation_club_history','10_historical_small_group.py')
RULES=load('nation_rules_helpers','15_build_senior_nations.py')
class NationError(ValueError):pass
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def resolve_nation(value,names,policy):
    if not isinstance(value,str) or not value.strip():raise NationError('Supply a named senior national team.')
    key=RULES.normal(value)
    if key in {'british','britain','uk','united kingdom','irish'}:raise NationError('Specify the actual senior national team; this term is ambiguous.')
    mapped=policy['aliases'].get(key,value)
    found=[n for n in names if RULES.normal(n)==RULES.normal(mapped)]
    if len(found)!=1:raise NationError('Unknown/ambiguous senior nation; citizenship, youth teams and birthplace are not substitutes.')
    return found[0]
def nation_confirmed(pid,nation,reviews):
    return RULES.external_senior(reviews.get(pid,{}).get(nation,{}))
def clubs_confirmed(person,ids,reviews,require_birth):
    if require_birth:return HISTORY.confirmed(person,reviews,ids)
    item=reviews.get(person['player_id'],{})
    return all(item.get('clubs',{}).get(cid,{}).get('senior_competitive_verified') is True and bool(item.get('clubs',{}).get(cid,{}).get('sources')) for cid in ids)
def query(clubs,nation,low=None,high=None,mode='historical-verified',limit=50,root=ROOT,write=True):
    root=Path(root)
    if not isinstance(clubs,list) or not 1<=len(clubs)<=len(HISTORY.POLICY['clubs']) or any(not isinstance(c,str) for c in clubs):raise NationError('Select one or more supported first-team clubs.')
    ids=[HISTORY.ALIASES.get(' '.join(c.casefold().split())) for c in clubs]
    if None in ids or len(set(ids))!=len(ids):raise NationError('Unknown/ambiguous or repeated club; use the selected 36-club scope.')
    if (low is None)!=(high is None):raise NationError('Supply both birth bounds or neither.')
    birth=low is not None
    if birth:
        try:HISTORY.birth_bounds(low,high)
        except HISTORY.HistoricalError as e:raise NationError(str(e)) from None
    if mode not in {'dataset-supported','historical-verified'}:raise NationError('Unsupported evidence mode.')
    if type(limit) is not int or not 1<=limit<=100:raise NationError('Limit must be 1–100.')
    policy_path=root/'senior_nation_policy.json';policy=json.loads(policy_path.read_text(encoding='utf-8'))
    scope=json.loads((root/'data/derived/historical_scope36_manifest.json').read_text(encoding='utf-8'))
    manifest=json.loads((root/'data/derived/senior_nation_manifest.json').read_text(encoding='utf-8'))
    if scope['policy_sha256']!=digest(root/'historical_scope36_policy.json') or scope['policy']!=HISTORY.POLICY['version']:raise NationError('Historical scope changed; rebuild before querying.')
    hashes={s['kind']:s['sha256'] for s in scope['source_files']}
    if manifest['policy_sha256']!=digest(policy_path) or manifest['scope_policy_sha256']!=scope['policy_sha256'] or manifest['source_sha256']!=hashes or manifest['scope_revision']!=scope['revision'] or manifest['original_archive_sha256']!=scope['original_archive_sha256']:raise NationError('Nation policy/source index is stale; rebuild explicitly.')
    national_review_path=root/'data/derived/senior_nation_reviews.json'
    nation_doc=json.loads(national_review_path.read_text(encoding='utf-8'))
    if digest(national_review_path)!=manifest['review_sha256'] or nation_doc['policy_sha256']!=manifest['policy_sha256'] or nation_doc['scope_policy_sha256']!=scope['policy_sha256'] or nation_doc['scope_revision']!=scope['revision'] or nation_doc['source_sha256']!=hashes:raise NationError('Nation review/source checksums differ.')
    club_review_path=root/'data/derived/historical_scope36_verification.json'
    club_doc=json.loads(club_review_path.read_text(encoding='utf-8'))
    if club_doc['source_sha256']!=hashes or club_doc['revision']!=scope['revision'] or club_doc['policy_sha256']!=scope['policy_sha256']:raise NationError('Club reviews are stale.')
    with contextlib.closing(sqlite3.connect((root/'data/derived/senior_nations.sqlite').as_uri()+'?mode=ro',uri=True)) as nd,contextlib.closing(sqlite3.connect((root/'data/derived/historical_scope36.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
        nd.row_factory=db.row_factory=sqlite3.Row
        if json.loads(nd.execute("SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])!=manifest or json.loads(db.execute("SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])!=scope:raise NationError('Index metadata differs from source manifests.')
        canonical=resolve_nation(nation,[r[0] for r in nd.execute('SELECT nation FROM registry')],policy)
        national_rows=[dict(r) for r in nd.execute("SELECT * FROM evidence WHERE nation=? ORDER BY (source_kind='external_review') DESC,match_date,source_row",(canonical,))]
        evidence={}
        for row in national_rows:evidence.setdefault(row['player_id'],row)
        marks=','.join('?' for _ in ids)
        memberships=db.execute(f'SELECT COUNT(*) FROM memberships WHERE team_id IN ({marks})',ids).fetchone()[0]
        candidates=[dict(r) for r in db.execute(f'''SELECT p.player_id,p.player_name,p.birth_year,p.birth_value,p.birth_precision FROM profiles p
          JOIN memberships m USING(player_id) WHERE m.team_id IN ({marks}) GROUP BY p.player_id HAVING COUNT(DISTINCT m.team_id)=?''',ids+[len(ids)])]
        cohort=[p for p in candidates if not birth or p['birth_year'] is not None and low<=p['birth_year']<=high]
        supported=[p for p in cohort if p['player_id'] in evidence]
        verified=[p for p in supported if nation_confirmed(p['player_id'],canonical,nation_doc['players']) and clubs_confirmed(p,ids,club_doc['players'],birth)]
        selected=sorted(verified if mode=='historical-verified' else supported,key=lambda p:p['player_id']);total=len(selected);selected=selected[:limit]
        people=[]
        for person in selected:
            club_evidence=[]
            for cid in ids:
                row=db.execute("SELECT team_id,team_name,season_name,competition_name,on_pitch_count,_source_row FROM season_evidence WHERE player_id=? AND team_id=? AND eligibility_status='dataset_supported_senior_league' ORDER BY _source_row LIMIT 1",(person['player_id'],cid)).fetchone()
                if row is None:raise NationError('Supporting club evidence missing.')
                club_evidence.append(dict(row))
            people.append({**person,'club_evidence':club_evidence,'nation_evidence':evidence[person['player_id']],
              'nation_review':nation_doc['players'].get(person['player_id'],{}).get(canonical,{}),'club_review':club_doc['players'].get(person['player_id'],{}),
              'all_requested_conditions_externally_corroborated':nation_confirmed(person['player_id'],canonical,nation_doc['players']) and clubs_confirmed(person,ids,club_doc['players'],birth)})
    spec={'clubs':sorted(ids),'nation':canonical,'birth_year_from':low,'birth_year_to':high,'mode':mode,'limit':limit,'nation_policy_sha256':manifest['policy_sha256'],
      'scope_policy_sha256':scope['policy_sha256'],'nation_review_sha256':manifest['review_sha256'],'club_review_sha256':digest(club_review_path),'revision':scope['revision']}
    qid=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    result={'status':'matched' if total else 'no_verified_answer' if mode=='historical-verified' else 'no_supported_answer','query_id':qid,'nation':canonical,
      'nation_definition':'Actual senior national-team representation; not citizenship or birthplace','clubs':[HISTORY.CLUB_NAMES[cid] for cid in ids],
      'birth_year_from':low,'birth_year_to':high,'evidence_mode':mode,'dataset_supported_candidates':len(supported),'externally_corroborated_candidates':len(verified),
      'total_matching_players':total,'returned_players':len(people),'truncated':len(people)<total,
      'trace':[{'stage':'requested_club_memberships','rows':memberships},{'stage':'club_intersection_players','rows':len(candidates)},{'stage':'optional_birth_cohort','rows':len(cohort)},
        {'stage':'evidenced_senior_nation','rows':len(supported)},{'stage':'all_conditions_externally_corroborated','rows':len(verified)},{'stage':'mode_and_limit_returned','rows':len(people)}],
      'warnings':['Observed incomplete records: no supported answer is not evidence of no senior caps.',
        f"Dataset international match evidence spans {manifest['dataset_match_date_min']} to {manifest['dataset_match_date_max']}; older reviewed external matches are separate.",
        'Only one historical national-team person is externally reviewed initially; other supported records remain unreviewed.',
        'Club participation uses positive senior top-division season totals, not exact match-date evidence; cup-only spells can be missed.',
        'Senior national-team friendlies may count; youth, B teams, eligibility, citizenship, birthplace and unused squad listings do not.',
        'Source reviews are by Codex, not human gold labels or a blind model benchmark.']}
    if write:
        folder=root/'outputs/answers';folder.mkdir(parents=True,exist_ok=True);path=folder/f'nation_{qid[:16]}.md'
        lines=['# Senior nation and club-career intersection','','Generated by src/16_nation_intersection.py. Identifying evidence stays local.','',
          f"Nation: {canonical}. Meaning: actual senior representation. Clubs: {', '.join(result['clubs'])}.",
          f"Birth bounds: {low}–{high} (None means no birth condition). Mode: {mode}. Returned {len(people)} of {total}.",'']
        for p in people:
            lines += ['## '+p['player_name'],f"Birth source value: {p['birth_value']}. All requested conditions externally corroborated: {p['all_requested_conditions_externally_corroborated']}.",'']
            for e in p['club_evidence']:lines += [f"- {e['team_name']}: {e['season_name']}, {e['competition_name']}, {e['on_pitch_count']} actual appearances; performance CSV record ordinal {e['_source_row']}."]
            ne=p['nation_evidence'];lines += [f"- {canonical}: actual senior appearance {ne['match_date']}; source kind {ne['source_kind']}; archive appearance CSV ordinal {ne['source_row']}, game reference {ne['game_id']}."]
            if ne['source_url']:lines += ['- Senior match source: '+ne['source_url']]
            lines += ['',p['club_review'].get('notes','')]
            for u in p['club_review'].get('birth_sources',[]):lines += ['- Birth source: '+u]
            for cid in ids:
                for u in p['club_review'].get('clubs',{}).get(cid,{}).get('sources',[]):lines += ['- Club participation source: '+u]
            lines += ['',p['nation_review'].get('notes',''),'']
        lines += ['## Limitations','']+['- '+s for s in result['warnings']]
        path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        path.with_suffix('.json').write_text(json.dumps({**result,'people':people,'request':spec},indent=2,ensure_ascii=False),encoding='utf-8')
        result['local_answer_file']=str(path.resolve())
        with (root/'data/derived/senior_nation_runs.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'request':spec,'summary':result,'model_label':'Codex session; exact label unavailable','model_calls_in_script':0})+'\n')
    return result
