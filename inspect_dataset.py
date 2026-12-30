"""Audit dataset integrity or print a few permitted learner rows."""
import argparse
import json
from pathlib import Path
from dataset6.validate import audit,records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,required=True)
    parser.add_argument("--split",choices=["train","validation"],default="train")
    parser.add_argument("--limit",type=int,default=2)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    if args.verify:
        print(json.dumps(audit(args.dataset),indent=2))
        return
    shown=0
    for row in records(args.dataset,args.split):
        if shown>=args.limit:
            break
        if row["charge_label"]["usable_for_station_training"]:
            print(json.dumps(row,indent=2,ensure_ascii=False))
            shown+=1


if __name__=="__main__":
    main()
