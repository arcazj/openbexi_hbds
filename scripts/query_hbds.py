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
    parser.add_argument('--query-file',type=Path,help='JSON request; defaults to standard input')
    args=parser.parse_args()
    try:
        query=json.loads(args.query_file.read_text(encoding='utf-8') if args.query_file else sys.stdin.read())
        print(json.dumps(DatabaseStore(args.root).query(args.model,query),ensure_ascii=False,indent=2))
        return 0
    except (DatabaseError,ValueError,OSError) as exc:
        print(json.dumps(dict(error=getattr(exc,'code','invalid_query'),message=str(exc))),file=sys.stderr)
        return 1

if __name__=='__main__': raise SystemExit(main())
