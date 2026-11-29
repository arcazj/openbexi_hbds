#!/usr/bin/env python3
"""Repair current HBDS mirror files from the verified committed snapshot."""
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
    parser.add_argument('--expected-revision')
    args=parser.parse_args()
    try:
        result=DatabaseStore(args.root).repair_mirrors(args.model,args.expected_revision)
        print(json.dumps(result,indent=2));return 0
    except DatabaseError as error:
        print(json.dumps({'error':error.code,'message':error.message}),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
