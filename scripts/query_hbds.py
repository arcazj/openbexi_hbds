#!/usr/bin/env python3
"""Run a typed instance query against a committed HBDS database snapshot."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hbds_database import DatabaseStore, DatabaseError

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--model',required=True)
    parser.add_argument('--query-file',type=Path,help='JSON request or .hbq text file; defaults to standard input')
    parser.add_argument('--text',action='store_true',help='Read HBDS language text from stdin or the supplied file')
    args=parser.parse_args()
    try:
        source=args.query_file.read_text(encoding='utf-8-sig') if args.query_file else sys.stdin.read()
        text_mode = args.text or args.query_file and args.query_file.suffix.lower()=='.hbq'
        query = {"text":source} if text_mode else json.loads(source)
        if isinstance(query,dict) and 'text' in query:
            from hbdservlet import HBDServlet
            with HBDServlet(args.root) as service:
                answer = service.query_request(args.model,query)
        else:
            answer = DatabaseStore(args.root).query(args.model,query)
        print(json.dumps(answer,ensure_ascii=False,indent=2))
        return 0
    except (DatabaseError,ValueError,OSError) as exc:
        print(json.dumps(dict(error=getattr(exc,'code','invalid_query'),message=str(exc))),file=sys.stderr)
        return 1

if __name__=='__main__': raise SystemExit(main())
