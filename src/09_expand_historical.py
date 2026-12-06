"""Audit/import the explicitly selected first teams without changing raw files."""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, platform, sqlite3
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'src'/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
BASE=load('historical_import_base','05_import_historical.py')
def digest(path):return BASE.sha(path)
def write_csv(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main(policy_path=None):
    policy_path=Path(policy_path) if policy_path else ROOT/('historical_scope36_policy.json' if (ROOT/'historical_scope36_policy.json').exists() else 'historical_expansion_policy.json')
    policy=json.loads(policy_path.read_text(encoding='utf-8'))
    prefix=policy.get('artifact_prefix','historical_expanded')
    if not prefix.replace('_','').isalnum():raise ValueError('Invalid artifact prefix')
    source=json.loads((ROOT/'data/derived/historical_source_manifest.json').read_text(encoding='utf-8'))
    files={r['kind']:r for r in source['files']}
    original=ROOT/'data/raw/archive.zip'
    if digest(original)!=source['original_archive_sha256']:raise RuntimeError('Original raw hash differs')
    for f in files.values():
        if digest(ROOT/f['local_path'])!=f['sha256']:raise RuntimeError('Supplementary raw hash differs')
    # Cross-check selected club/competition IDs against the original audited profiles.
    old=sqlite3.connect((ROOT/'data/derived/audit.sqlite').as_uri()+'?mode=ro',uri=True)
    for club in policy['clubs']:
        row=old.execute('SELECT name,domestic_competition_id FROM clubs WHERE club_id=?',(club['id'],)).fetchall()
        if len(row)!=1 or row[0][1]!=club['competition']:raise RuntimeError('Club identity/competition mapping needs review')
    old.close()
    derived=ROOT/'data/derived';results=ROOT/'results'
    pending=derived/f'{prefix}_pending.sqlite'
    if pending.exists():raise RuntimeError('Pending expanded index exists; inspect before retry')
    db=sqlite3.connect(pending);db.execute('PRAGMA journal_mode=OFF')
    ids={r['id'] for r in policy['clubs']};missing=[];counts=[];headers={}
    for kind,file in files.items():
        total=retained=0;nulls={};cols=[]
        for chunk in pd.read_csv(ROOT/file['local_path'],dtype=str,keep_default_na=False,na_filter=False,chunksize=50000):
            if not cols:cols=list(chunk.columns);headers[kind]=cols;nulls={c:0 for c in cols}
            chunk['_source_row']=range(total+2,total+len(chunk)+2);total+=len(chunk)
            if kind=='performances':chunk=chunk[chunk.team_id.isin(ids)].copy()
            for c in cols:nulls[c]+=int(chunk[c].str.strip().eq('').sum())
            if kind=='profiles':
                births=[BASE.parse_birth(v) for v in chunk.date_of_birth]
                chunk['birth_year']=[b[0] for b in births];chunk['birth_value']=[b[1] for b in births];chunk['birth_precision']=[b[2] for b in births]
            else:chunk['on_pitch_count']=[BASE.integer_count(v) for v in chunk.nb_on_pitch]
            retained+=len(chunk);chunk.to_sql(kind,db,index=False,if_exists='append',chunksize=2000)
        rawcols=','.join('"'+c+'"' for c in cols)
        dup=db.execute(f'SELECT COALESCE(SUM(n-1),0) FROM (SELECT COUNT(*) n FROM {kind} GROUP BY {rawcols} HAVING COUNT(*)>1)').fetchone()[0]
        counts.append({'table':kind,'source_rows':total,'retained_rows':retained,'excluded_rows':total-retained,'exact_duplicate_excess':dup,'reason':'all profiles' if kind=='profiles' else 'selected first-team IDs only'})
        missing.extend({'table':kind,'column':c,'retained_rows':retained,'missing_rows':n} for c,n in nulls.items())
        db.execute(f'CREATE INDEX {kind}_person ON {kind}(player_id)');db.commit()
    db.execute('CREATE TABLE club_policy(team_id TEXT PRIMARY KEY,team_name TEXT,competition_id TEXT)')
    db.executemany('INSERT INTO club_policy VALUES(?,?,?)',[(c['id'],c['name'],c['competition']) for c in policy['clubs']])
    db.execute('CREATE TABLE profile_states AS SELECT player_id,COUNT(*) n FROM profiles GROUP BY player_id')
    db.execute('CREATE INDEX state_person ON profile_states(player_id)')
    db.execute('''CREATE TABLE season_evidence AS SELECT f.*,p.player_name,p.birth_year,p.birth_value,p.birth_precision,
      CASE WHEN f.competition_id=c.competition_id AND f.on_pitch_count>0 AND s.n=1 AND p.birth_year IS NOT NULL
      THEN 'dataset_supported_senior_league' ELSE 'candidate_or_unresolved' END eligibility_status
      FROM performances f JOIN club_policy c ON c.team_id=f.team_id
      LEFT JOIN profile_states s ON s.player_id=f.player_id
      LEFT JOIN profiles p ON p.player_id=f.player_id AND s.n=1''')
    db.execute('CREATE INDEX evidence_person_team ON season_evidence(player_id,team_id,eligibility_status)')
    db.execute('CREATE INDEX evidence_eligibility_team ON season_evidence(eligibility_status,team_id,player_id)')
    retained=counts[[c['table'] for c in counts].index('performances')]['retained_rows']
    joined=db.execute('SELECT COUNT(*) FROM season_evidence').fetchone()[0]
    if joined!=retained:raise RuntimeError('Join multiplied/dropped retained performance rows')
    supported=db.execute("SELECT COUNT(*) FROM season_evidence WHERE eligibility_status='dataset_supported_senior_league'").fetchone()[0]
    db.execute("CREATE TABLE memberships AS SELECT player_id,team_id,MIN(_source_row) evidence_row FROM season_evidence WHERE eligibility_status='dataset_supported_senior_league' GROUP BY player_id,team_id")
    db.execute('CREATE INDEX membership_team_person ON memberships(team_id,player_id)')
    memberships=db.execute('SELECT COUNT(*) FROM memberships').fetchone()[0]
    stats={
      'orphan_performances':db.execute('SELECT COUNT(*) FROM performances f WHERE NOT EXISTS(SELECT 1 FROM profiles p WHERE p.player_id=f.player_id)').fetchone()[0],
      'duplicate_profile_id_groups':db.execute('SELECT COUNT(*) FROM profile_states WHERE n>1').fetchone()[0],
      'natural_key_duplicate_groups':db.execute('SELECT COUNT(*) FROM(SELECT 1 FROM performances GROUP BY player_id,team_id,competition_id,season_name HAVING COUNT(*)>1)').fetchone()[0],
      'unknown_on_pitch_rows':db.execute('SELECT COUNT(*) FROM performances WHERE on_pitch_count IS NULL').fetchone()[0],
      'missing_or_unusable_birth_rows':db.execute('SELECT COUNT(*) FROM season_evidence WHERE birth_year IS NULL').fetchone()[0]}
    if stats['duplicate_profile_id_groups'] or stats['natural_key_duplicate_groups']:raise RuntimeError('Duplicate identities/season keys need explicit resolution')
    coverage=[dict(zip(['club','performance_rows','supported_rows','observed_players'],r)) for r in db.execute("SELECT c.team_name,COUNT(*),SUM(e.eligibility_status='dataset_supported_senior_league'),COUNT(DISTINCT CASE WHEN e.eligibility_status='dataset_supported_senior_league' THEN e.player_id END) FROM season_evidence e JOIN club_policy c USING(team_id) GROUP BY c.team_name")]
    seasons=[dict(zip(['club','season_label','rows','supported_rows'],r)) for r in db.execute("SELECT c.team_name,e.season_name,COUNT(*),SUM(e.eligibility_status='dataset_supported_senior_league') FROM season_evidence e JOIN club_policy c USING(team_id) GROUP BY c.team_name,e.season_name")]
    manifest={'policy':policy['version'],'policy_sha256':digest(policy_path),'revision':source['revision'],'source_files':list(files.values()),'headers':headers,'counts':counts,'audit':stats,
      'trace':[{'stage':'retained_performances','rows':retained},{'stage':'identity_join','rows':joined},{'stage':'positive_mapped_league_and_usable_profile','rows':supported},{'stage':'distinct_player_club_memberships','rows':memberships}],
      'original_archive_sha256':source['original_archive_sha256'],'script_sha256':digest(Path(__file__)),'python':platform.python_version(),'model_calls':0}
    db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)');db.execute("INSERT INTO metadata VALUES('manifest',?)",(json.dumps(manifest),));db.commit();db.close()
    for f in files.values():
        if digest(ROOT/f['local_path'])!=f['sha256']:raise RuntimeError('Raw changed during import')
    if digest(original)!=source['original_archive_sha256']:raise RuntimeError('Original raw changed during import')
    pending.replace(derived/f'{prefix}.sqlite')
    (derived/f'{prefix}_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    for suffix,rows in [('import',counts),('missingness',missing),('coverage',coverage),('seasons',seasons)]:write_csv(results/f'{prefix}_{suffix}.csv',rows)
    print(json.dumps({'status':'imported','clubs':len(ids),'counts':counts,'trace':manifest['trace'],'audit':stats,'all_raw_preserved':True},indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--policy',type=Path)
    main(parser.parse_args().policy)
