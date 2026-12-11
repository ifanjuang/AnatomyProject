import argparse,json
from pathlib import Path
from roma_provider import RoMaOmegaProvider

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('anchor',nargs='?');p.add_argument('candidate',nargs='?');p.add_argument('--output');p.add_argument('--url',default='http://127.0.0.1:8791');p.add_argument('--setting',default='fast');p.add_argument('--samples',type=int,default=5000);p.add_argument('--check',action='store_true');a=p.parse_args(argv)
    r=RoMaOmegaProvider(a.url)
    if a.check:print(json.dumps(r.health(),indent=2));return
    if not a.anchor or not a.candidate or not a.output:p.error('anchor, candidate and --output required')
    print(json.dumps(r.validate(Path(a.anchor),Path(a.candidate),Path(a.output),setting=a.setting,samples=a.samples),indent=2))
if __name__=='__main__':main()
