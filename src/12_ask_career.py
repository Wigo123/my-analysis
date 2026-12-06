"""One strict request entry point; Codex translates natural language to this schema."""
from __future__ import annotations
import argparse, importlib.util, json, sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'src'/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
MODERN=load('modern_endpoint','03_club_intersection.py')
HISTORY=load('expanded_endpoint','10_historical_small_group.py')
NATIONS=load('senior_nation_endpoint','16_nation_intersection.py')
class RequestError(ValueError):pass
ALLOWED={'clubs','birth_year_from','birth_year_to','evidence_mode','start_date','end_date','limit','nation'}
def ask(request,write=True):
    if not isinstance(request,dict) or set(request)-ALLOWED:raise RequestError('Unsupported request fields; played-in-decade queries are not implemented.')
    clubs=request.get('clubs')
    if not isinstance(clubs,list) or any(not isinstance(c,str) for c in clubs):raise RequestError('Supply a list of explicit club names.')
    birth=any(k in request for k in ['birth_year_from','birth_year_to'])
    limit=request.get('limit',50)
    if type(limit) is not int or not 1<=limit<=100:raise RequestError('Limit must be an integer between 1 and 100.')
    if 'nation' in request:
        if any(k in request for k in ['start_date','end_date']):raise RequestError('Nation/season endpoint does not support exact appearance-date restrictions.')
        result=NATIONS.query(clubs,request['nation'],request.get('birth_year_from'),request.get('birth_year_to'),request.get('evidence_mode','historical-verified'),limit,write=write)
        return {'route':'senior-represented-nation-v1',**result}
    if birth:
        if not all(k in request for k in ['birth_year_from','birth_year_to']):raise RequestError('Both inclusive birth-year bounds are required.')
        if any(k in request for k in ['start_date','end_date']):raise RequestError('Historical season evidence cannot satisfy exact appearance-date restrictions.')
        result=HISTORY.query(clubs,request['birth_year_from'],request['birth_year_to'],request.get('evidence_mode','historical-verified'),limit,write=write)
        return {'route':HISTORY.POLICY['version'],**result}
    if 'evidence_mode' in request:raise RequestError('Historical mode requires explicit birth-year bounds.')
    modern={'clubs':clubs,'page_size':limit}
    modern.update({k:request[k] for k in ['start_date','end_date'] if k in request})
    return {'route':'modern-match-evidence',**MODERN.run(modern,write=write)}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--request',type=Path);group.add_argument('--clubs',nargs='+')
    parser.add_argument('--birth-year-from',type=int);parser.add_argument('--birth-year-to',type=int)
    parser.add_argument('--evidence-mode',choices=['historical-verified','dataset-supported'])
    parser.add_argument('--start-date');parser.add_argument('--end-date');parser.add_argument('--limit',type=int)
    parser.add_argument('--nation')
    args=parser.parse_args()
    try:
        if args.request:
            if any(getattr(args,k) is not None for k in ['birth_year_from','birth_year_to','evidence_mode','start_date','end_date','limit','nation']):raise RequestError('Do not combine a request file with overrides.')
            request=json.loads(args.request.read_text(encoding='utf-8'))
        else:request={k:v for k,v in vars(args).items() if k!='request' and v is not None}
        print(json.dumps(ask(request),indent=2,ensure_ascii=False))
    except (RequestError,HISTORY.HistoricalError,MODERN.QueryError,NATIONS.NationError) as e:
        # Explicit validation messages contain no raw player records.
        print(json.dumps({'status':'error','message':str(e)}));raise SystemExit(2)
    except (OSError,sqlite3.Error,json.JSONDecodeError):
        print(json.dumps({'status':'error','message':'Local request/index unavailable or invalid; inspect setup.'}));raise SystemExit(2)
if __name__=='__main__':main()
