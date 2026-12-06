"""Audit match-time senior national-team evidence; never infer it from citizenship."""
from __future__ import annotations
import contextlib,csv,datetime as dt,importlib.util,json,re,sqlite3,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'src'/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
BUILD=load('nation_build_helpers','09_expand_historical.py')
def normal(value):
    value=re.sub(r'\s*\(\d+\)$','',str(value)).strip().casefold()
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',value) if not unicodedata.combining(c)).split())
def date_only(value):
    try:return dt.datetime.fromisoformat(str(value).replace('Z','+00:00')).date().isoformat()
    except ValueError:return None
def positive_minutes(value):return str(value).strip().isdigit() and int(str(value).strip())>0
def external_senior(item):
    return item.get('level')=='senior' and item.get('actual_appearance') is True and bool(item.get('sources'))
def main():
    policy_path=ROOT/'senior_nation_policy.json';policy=json.loads(policy_path.read_text(encoding='utf-8'))
    scope=json.loads((ROOT/'data/derived/historical_scope36_manifest.json').read_text(encoding='utf-8'))
    expected=scope['original_archive_sha256']
    if BUILD.digest(ROOT/'data/raw/archive.zip')!=expected:raise RuntimeError('Raw archive hash differs')
    for source in scope['source_files']:
        if BUILD.digest(ROOT/source['local_path'])!=source['sha256']:raise RuntimeError('Supplement source hash differs')
    derived=ROOT/'data/derived';pending=derived/'senior_nations_pending.sqlite'
    if pending.exists():raise RuntimeError('Pending nation index exists; inspect before retry')
    old=sqlite3.connect((derived/'audit.sqlite').as_uri()+'?mode=ro',uri=True);old.row_factory=sqlite3.Row
    hist=sqlite3.connect((derived/'historical_scope36.sqlite').as_uri()+'?mode=ro',uri=True);hist.row_factory=sqlite3.Row
    profiles={r['player_id']:r for r in hist.execute('SELECT player_id,player_name,birth_value FROM profiles')}
    original={r['player_id']:r for r in old.execute('SELECT player_id,name,date_of_birth FROM players')}
    nations=[dict(r) for r in old.execute('SELECT national_team_id,name,country_name,country_code FROM national_teams')]
    registry={r['national_team_id']:r for r in nations}
    supplement_scanned=supplement_national_rows=0
    supplement=next(s for s in scope['source_files'] if s['kind']=='performances')
    with (ROOT/supplement['local_path']).open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            supplement_scanned+=1
            if row['team_id'] in registry:supplement_national_rows+=1
    competitions={r['competition_id']:r['name'] for r in old.execute("SELECT competition_id,name FROM competitions WHERE type='national_team_competition'")}
    if any(competitions.get(k)!=v for k,v in policy['dataset_competitions'].items()):raise RuntimeError('Senior competition map differs from audit')
    rows=old.execute('''SELECT a.player_id,a.player_club_id,a.minutes_played,a.date,a.competition_id,a._source_row,a.game_id,
      g.home_club_id,g.away_club_id,g.date game_date,g.competition_id game_competition
      FROM appearances a JOIN games g USING(game_id) JOIN competitions c ON c.competition_id=g.competition_id
      WHERE c.type='national_team_competition' ''').fetchall()
    stage={'national_competition_rows':len(rows),'approved_senior_competition':0,'positive_minutes_and_match_team':0,'known_national_team':0,'matched_historical_identity':0}
    exclusions={};records=[];identity_states={}
    def exclude(reason):exclusions[reason]=exclusions.get(reason,0)+1
    for r in rows:
        if r['game_competition'] not in policy['dataset_competitions'] or r['competition_id']!=r['game_competition']:exclude('unmapped_or_conflicting_competition');continue
        stage['approved_senior_competition']+=1
        if not positive_minutes(r['minutes_played']) or r['player_club_id'] not in {r['home_club_id'],r['away_club_id']} or date_only(r['date'])!=date_only(r['game_date']):exclude('unknown_participation_match_team_or_date');continue
        stage['positive_minutes_and_match_team']+=1
        team=registry.get(r['player_club_id'])
        if not team or not team['country_name'] or re.search(r'\bu[ -]?\d{2}\b|under[ -]?\d|olympic|\bb team\b',team['name'],re.I):exclude('unresolved_national_team_identity');continue
        stage['known_national_team']+=1
        pid=r['player_id'];new=profiles.get(pid);prior=original.get(pid)
        agree=bool(new and prior and normal(new['player_name'])==normal(prior['name']) and date_only(prior['date_of_birth'])==new['birth_value'])
        identity_states[pid]='source_id_name_birth_agree' if agree else 'unresolved_identity'
        if not agree:exclude('unresolved_cross_source_person_identity');continue
        stage['matched_historical_identity']+=1
        records.append((pid,team['country_name'],date_only(r['date']),'archive_appearance',r['_source_row'],str(r['game_id']),None))
    # Agent-read federation evidence supplies the historical pilot; no guessed caps.
    matches=[r for r in profiles.values() if normal(r['player_name'])=='michael owen' and r['birth_value']=='1979-12-14']
    if len(matches)!=1:raise RuntimeError('Reviewed public case does not match one local identity/birth')
    pid=matches[0]['player_id']
    if {r[0] for r in hist.execute('SELECT team_id FROM memberships WHERE player_id=?',(pid,))}>={'31','985'}:
        review={pid:{'England':{'level':'senior','actual_appearance':True,'match_date':'2001-09-01',
          'sources':['https://www.englandfootball.com/articles/2026/Sep/01/Germany-1-5-England-25-years-on'],
          'checked_date':'2026-11-23','reviewer':'Codex agent review; independent human review pending',
          'notes':'FA page explicitly marked Mens Senior; starting XI and goals establish actual participation in the 2001 World Cup qualifier. Not inferred from citizenship, birthplace or a call-up.'}}}
    else:raise RuntimeError('Reviewed club conditions absent')
    for person,entries in review.items():
        for nation,item in entries.items():
            if external_senior(item):records.append((person,nation,item['match_date'],'external_review',None,None,item['sources'][0]))
    db=sqlite3.connect(pending)
    db.execute('CREATE TABLE evidence(player_id TEXT,nation TEXT,match_date TEXT,source_kind TEXT,source_row INTEGER,game_id TEXT,source_url TEXT)')
    db.executemany('INSERT INTO evidence VALUES(?,?,?,?,?,?,?)',records)
    db.execute('CREATE INDEX nation_person ON evidence(nation,player_id)')
    db.execute('CREATE TABLE registry(nation TEXT PRIMARY KEY)');db.executemany('INSERT INTO registry VALUES(?)',[(n,) for n in sorted({r['country_name'] for r in nations if r['country_name']}|{'England'})])
    manifest={'policy':policy['version'],'policy_sha256':BUILD.digest(policy_path),'scope_policy_sha256':scope['policy_sha256'],
      'scope_revision':scope['revision'],'source_sha256':{s['kind']:s['sha256'] for s in scope['source_files']},'original_archive_sha256':expected,
      'trace':[{'stage':k,'rows':v} for k,v in stage.items()],'exclusions':exclusions,'dataset_match_date_min':min((r[2] for r in records if r[3]=='archive_appearance'),default=None),
      'dataset_match_date_max':max((r[2] for r in records if r[3]=='archive_appearance'),default=None),'external_review_person_count':len(review),
      'total_evidence_rows':len(records),'distinct_person_nation_memberships':db.execute('SELECT COUNT(*) FROM(SELECT DISTINCT player_id,nation FROM evidence)').fetchone()[0],
      'source_national_rows_before_exclusion':len(rows),'nation_registry_count':db.execute('SELECT COUNT(*) FROM registry').fetchone()[0],
      'supplement_performance_rows_scanned':supplement_scanned,'supplement_national_team_id_matches':supplement_national_rows,
      'script_sha256':BUILD.digest(Path(__file__)),'model_calls':0}
    review_doc={'policy_sha256':manifest['policy_sha256'],'scope_policy_sha256':scope['policy_sha256'],'scope_revision':scope['revision'],'source_sha256':manifest['source_sha256'],'players':review}
    review_bytes=json.dumps(review_doc,indent=2,ensure_ascii=False).encode('utf-8')
    import hashlib
    manifest['review_sha256']=hashlib.sha256(review_bytes).hexdigest()
    db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)');db.execute("INSERT INTO metadata VALUES('manifest',?)",(json.dumps(manifest),))
    db.commit()
    coverage=[dict(zip(['nation','evidence_rows','observed_players','external_review_rows'],r)) for r in db.execute("SELECT nation,COUNT(*),COUNT(DISTINCT player_id),SUM(source_kind='external_review') FROM evidence GROUP BY nation ORDER BY nation")]
    db.close();old.close();hist.close()
    if BUILD.digest(ROOT/'data/raw/archive.zip')!=expected:raise RuntimeError('Raw changed')
    pending.replace(derived/'senior_nations.sqlite')
    (derived/'senior_nation_reviews.json').write_bytes(review_bytes)
    (derived/'senior_nation_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (derived/'senior_nation_identity_states.json').write_text(json.dumps(identity_states,indent=2),encoding='utf-8')
    BUILD.write_csv(ROOT/'results/senior_nation_coverage.csv',coverage)
    BUILD.write_csv(ROOT/'results/senior_nation_audit.csv',manifest['trace'])
    report=['# Senior national-team evidence audit','','Generated only by src/15_build_senior_nations.py.','',json.dumps(manifest,indent=2),'',
      'One row in evidence represents one retained actual senior national-team appearance or one sourced agent review of such an appearance. Player/source IDs remain text; dates have match-day precision. Archive source_row is the CSV record ordinal (header=1). External review sources are separate from raw input.','',
      'This index does not use citizenship, birthplace, current national-team IDs or youth caps as appearance proof. Tournament IDs and match-time teams are checked; records without a mapped team/person are unresolved and excluded. Multiple nation memberships may coexist.','',
      'Archive international appearances are sparse and recent: their date range is shown above, not full career coverage. Only one additional historical person is externally reviewed initially. No observed match is not a no-caps verdict. Cup/birth/club limitations remain separate. Agency source checks are not independent human gold labels.','',
      'National first-team tournament classification is limited to the reviewed policy map. A current national-team metadata link alone never establishes representation. Senior friendlies may count through explicit reviewed actual participation; no youth/B-team inference is allowed.']
    (ROOT/'results/senior_nation_audit.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
