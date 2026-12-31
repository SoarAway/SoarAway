#!/usr/bin/env python3
"""Render checked-in, original SVGs from unauthenticated public GitHub REST data.
No environment credentials are read. Fixture output is rejected at the kit root.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
import re
import textwrap
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NAVY, PANEL, LINE = '#10182b', '#17233a', '#354360'
WHITE, MUTED, AMBER, PINK = '#f5f0e7', '#bac7db', '#ffc66e', '#f3a7c4'
COLORS = [AMBER, PINK, '#93b7e4', '#b7cfa1', '#c6b2e5']

def txt(x, y, s, size=16, color=WHITE, **attrs):
    extra = ' '.join(f'{k.replace("_", "-")}="{escape(str(v), quote=True)}"' for k,v in attrs.items())
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" {extra}>{escape(str(s))}</text>'

def svg(w, h, title, desc, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="title desc">'
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>'
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="6" fill="{NAVY}" stroke="{LINE}"/>'
        f'<g font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{body}</g></svg>\n')

def get(path):
    # Deliberately no Authorization header: private repositories cannot be queried.
    req = urllib.request.Request('https://api.github.com/' + path, headers={
        'Accept':'application/vnd.github+json', 'User-Agent':'SoarAway-original-profile-kit',
        'X-GitHub-Api-Version':'2022-11-28'})
    for retry in range(2):
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return json.load(response)
        except Exception:
            if retry: raise

def attempt(call):
    try:
        return call()
    except Exception:
        # Do not log response bodies, payloads or credentials.
        return None

def number(value):
    return value if type(value) is int and value >= 0 else None

def validate_config(config):
    assert re.fullmatch(r'[A-Za-z0-9-]+', config['username'])
    ids = set()
    for p in config['projects']:
        assert re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', p['repo'])
        assert re.fullmatch(r'[a-z0-9-]+', p['id']) and p['id'] not in ids
        ids.add(p['id'])
        assert len(p['title']) <= 30
    return config

def verified(meta, repo):
    return (isinstance(meta, dict) and meta.get('private') is False
        and meta.get('visibility', 'public') == 'public'
        and str(meta.get('full_name', '')).lower() == repo.lower())

PIXELS = {
    'safesend':['.........','.aaaaaaa.','.a.....a.','.a.a.a.a.','.a..a..a.','.a.....a.','.aaaaaaa.','...p.p...','....p....'],
    'darwin':['....a....','...aaa...','..aapaa..','...aaa...','....a....','.pp...pp.','..pp.pp..','...ppp...','....p....'],
    'trendlah':['.........','.......a.','......aa.','.....a.a.','....a..a.','.p.a...a.','.pa....a.','.ppppppa.','.........'],
    'imaginehack':['.........','...aaa...','..aaaaa..','.aaaaaaa.','.aaaaaaa.','..ppppp..','...p.p...','..p...p..','.........'],
    'on-the-way':['..aaaaa..','.aaaaaaa.','.a.ppp.a.','.a.ppp.a.','.aaaaaaa.','.a.p.p.a.','.aaaaaaa.','..p...p..','.p.....p.']
}

def pixel_icon(key, x, y, scale=6):
    pattern=PIXELS.get(key,PIXELS['darwin'])
    return ''.join(f'<rect x="{x+c*scale}" y="{y+r*scale}" width="{scale}" height="{scale}" fill="{AMBER if v=="a" else PINK}"/>' for r,line in enumerate(pattern) for c,v in enumerate(line) if v!='.')

def card(project, record, index, stamp):
    meta=record.get('meta');valid=verified(meta,project['repo'])
    title=project['title'] if valid else 'Project unavailable'
    subtitle=project['repo'] if valid else 'Public verification unavailable'
    role=(('Fork / ' if meta.get('fork') else '')+project.get('credit','Team contribution')) if valid else 'No verified project metrics'
    desc=(project.get('description') or meta.get('description') or 'See the original public repository for project details.') if valid else 'The public API could not verify this project. Refresh to try again.'
    body=txt(22,25,f'{index:02d} / TEAM PROJECT',10,PINK)
    body+=pixel_icon(project['id'],24,44) if valid else ''
    body+=txt(98,65,title,23,AMBER,font_weight='700')+txt(98,88,subtitle,11,MUTED)
    for j,line in enumerate(textwrap.wrap(desc,54)[:3]):body+=txt(22,126+19*j,line,13)
    body+=txt(22,191,role,11,PINK)
    langs=record.get('languages') if valid else None
    if isinstance(langs,dict) and all(number(v) is not None for v in langs.values()):
        langs=sorted(((k,v) for k,v in langs.items() if v>0),key=lambda x:-x[1]);total=sum(v for _,v in langs)
    else:langs,total=[],0
    if total:
        label=' / '.join(f'{name} {v/total*100:.1f}%' for name,v in langs[:2])
        if len(langs)>2:label+=' / other'
        body+=txt(22,214,textwrap.shorten(label,64,placeholder='…'),10,MUTED)
    else:body+=txt(22,214,'Language byte data unavailable',10,MUTED)
    stars=number(meta.get('stargazers_count')) if valid else None
    pushed=meta.get('pushed_at','') if valid else ''
    date=pushed[:10] if re.fullmatch(r'\d{4}-\d\d-\d\dT.*',pushed or '') else 'unavailable'
    body+=txt(22,239,f'★ {stars if stars is not None else "unavailable"} {"star" if stars == 1 else "stars"}',11,AMBER)+txt(175,239,f'pushed {date}',11,MUTED)
    accessible=f'{title}. {subtitle}. {desc} {role}. Stars: {stars if stars is not None else "unavailable"}. Pushed: {date}. Language labels show repository byte share, not proficiency. Snapshot {stamp}.'
    return svg(520,256,title,accessible,body),accessible,valid

def about():
    pattern=['......kkkk......','....kkkkkkkk....','...kkwwwwwwkk...','..kkwwwwwwwwkk..','..kkwwbwwbwwkk..','.kkkwwwaawwwkkk.','.kkkwwwwwwwwkkk.','..kkwwwwwwwwkk..','..kkwwwwwwwwkk..','...kkwwwwwwkk...','....kkkkkkkk....','....aa..aa......']
    body=''
    palette=dict(k='#50617d',w=WHITE,b=NAVY,a=AMBER)
    for r,line in enumerate(pattern):
        for c,v in enumerate(line):
            if v!='.':body+=f'<rect x="{30+c*6}" y="{25+r*6}" width="6" height="6" fill="{palette[v]}"/>'
    body+=txt(153,35,'ABOUT / ASHLEY',12,PINK)+txt(153,64,'Hi, I’m Ashley.',22,AMBER,font_weight='700')
    body+=txt(153,90,'I build Android apps and AI prototypes,',15)+txt(153,111,'and like figuring out where they break.',15)
    return svg(1064,132,'About Ashley','Hi, I’m Ashley. I build Android apps and AI prototypes, and like figuring out where they break. An original pixel penguin sits beside this introduction.',body)

def event_days(events, username, end):
    if not isinstance(events,list): return None
    start=end-timedelta(days=29)
    counts=Counter();seen=set()
    for event in events:
        if not isinstance(event,dict) or event.get('public') is not True: continue
        if str(event.get('actor',{}).get('login','')).lower() != username.lower(): continue
        event_id=event.get('id')
        if not isinstance(event_id,str) or event_id in seen: continue
        try: date=datetime.fromisoformat(event['created_at'].replace('Z','+00:00')).astimezone(timezone.utc).date()
        except (KeyError,ValueError,TypeError): continue
        if start <= date <= end:
            seen.add(event_id);counts[date.isoformat()]+=1
    return counts

def heatmap(events, username, now):
    days=event_days(events,username,now.date())
    start=now.date()-timedelta(days=29)
    title='Public event trail · 30 UTC dates'
    desc='Unavailable: public event data could not be fetched.' if days is None else f'{sum(days.values())} public events returned across {len(days)} dates from {start} to {now.date()}. At most 300 recent public events. Not a complete contribution calendar. Empty dates mean no returned events.'
    body=txt(28,36,title,21,AMBER,font_weight='700')+txt(28,61,f'{start} → {now.date()} · fetched {now:%Y-%m-%d %H:%M} UTC',12,MUTED)
    if days is None:
        body+=txt(28,115,'Public event data unavailable',22,PINK)+txt(28,149,'No daily counts shown. Refresh when GitHub is available.',14,MUTED)
    else:
        for i in range(30):
            date=(start+timedelta(days=i)).isoformat();count=days.get(date,0)
            color=LINE if count==0 else ['#716076','#be8197',PINK,AMBER][min(3,(count-1)//3)]
            x=28+i*33
            body+=f'<rect x="{x}" y="92" width="25" height="27" rx="5" fill="{color}"><title>{date}: {count} public events returned</title></rect>'
            if i%5==0 or i==29: body+=txt(x,139,date[5:],10,MUTED)
        body+=txt(28,175,f'{sum(days.values())} events returned / {len(days)} active dates',16,WHITE)
    body+=txt(28,206,'Public feed only · max 300 events / 30 days · up to 6h delay · not total contributions',11,MUTED)
    return svg(1064,228,title,desc,body)

def stats(data, config, now):
    records=data.get('projects',{})
    metas=[records.get(p['id'],{}).get('meta') for p in config['projects']]
    valid=[m for m,p in zip(metas,config['projects']) if verified(m,p['repo'])]
    star_values=[number(m.get('stargazers_count')) for m in valid]
    stars=sum(star_values) if len(valid)==len(metas) and all(v is not None for v in star_values) else None
    user=data.get('user') or {}
    if str(user.get('login','')).lower()!=config['username'].lower():user={}
    items=[('VERIFIED PROJECTS',f'{len(valid)} / {len(metas)}'),('FEATURED REPO STARS',stars),('PUBLIC REPOSITORIES',number(user.get('public_repos'))),('FOLLOWERS',number(user.get('followers')))]
    body=txt(28,28,f'PUBLIC SNAPSHOT / {now:%Y-%m-%d %H:%M} UTC',11,MUTED)
    for i,(name,value) in enumerate(items):
        x=28+260*i;body+=txt(x,62,value if value is not None else 'unavailable',25,AMBER)+txt(x,86,name,10,MUTED)
    desc='; '.join(f'{name}: {value if value is not None else "unavailable"}' for name,value in items)+'. Repository stars are project totals, including team projects.'
    return svg(1064,108,'Public GitHub snapshot',desc,body)

def collect(config):
    data={'projects':{}}
    data['user']=attempt(lambda:get('users/'+config['username']))
    for p in config['projects']:
        meta=attempt(lambda:get('repos/'+p['repo']))
        if verified(meta,p['repo']):
            # Retain only fields required by the renderer; no owner profiles or payloads.
            meta={k:meta.get(k) for k in ['full_name','private','visibility','fork','stargazers_count','pushed_at','description']}
            languages=attempt(lambda:get('repos/'+p['repo']+'/languages'))
            data['projects'][p['id']]={'meta':meta,'languages':languages}
        else:data['projects'][p['id']]={'meta':None,'languages':None}
    events=[]
    for page in range(1,4):
        batch=attempt(lambda:get(f'users/{config["username"]}/events/public?per_page=100&page={page}'))
        if not isinstance(batch,list):events=None;break
        events.extend(batch)
        if len(batch)<100:break
    data['events']=events
    return data

def render(config,data,out,now):
    assets=out/'assets';assets.mkdir(parents=True,exist_ok=True)
    rows=[]; entries=[]; verified_count=0
    for i,p in enumerate(config['projects'],1):
        content,alt,valid=card(p,data.get('projects',{}).get(p['id'],{}),i,now.isoformat())
        (assets/(p['id']+'.svg')).write_text(content)
        image=f'<img src="./assets/{p["id"]}.svg" alt="{escape(alt,quote=True)}" width="100%" />'
        if valid: image=f'<a href="https://github.com/{p["repo"]}">{image}</a>';verified_count+=1
        entries.append(f'<td width="50%" valign="top">{image}</td>')
    for i in range(0,len(entries),2):rows.append('<tr>'+''.join(entries[i:i+2])+'</tr>')
    readme=(ROOT/'README.md').read_text()
    readme=re.sub(r'<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->','<!-- PROJECTS:START -->\n<table>\n'+'\n'.join(rows)+'\n</table>\n<!-- PROJECTS:END -->',readme,flags=re.S)
    (out/'README.md').write_text(readme)
    (assets/'about.svg').write_text(about())
    (assets/'activity.svg').write_text(heatmap(data.get('events'),config['username'],now))
    (assets/'stats.svg').write_text(stats(data,config,now))
    (assets/'linkedin.svg').write_text(svg(148,36,'LinkedIn','Connect with Ashley on LinkedIn',txt(20,24,'in',19,PINK,font_weight='700')+txt(50,24,'LinkedIn',15,WHITE)))
    for name in ['stats','activity']:
        desc=ET.parse(assets/(name+'.svg')).getroot().find('{http://www.w3.org/2000/svg}desc').text
        readme=re.sub(r'(<img src="./assets/'+name+r'.svg"[^>]* alt=")[^"]*',lambda match:match[1]+escape(desc,quote=True),readme)
    (out/'README.md').write_text(readme)
    return verified_count==len(config['projects']) and data.get('user') is not None and isinstance(data.get('events'),list)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture',type=Path,help='Offline test data; requires a separate --output directory')
    ap.add_argument('--output',type=Path,default=ROOT)
    ap.add_argument('--strict',action='store_true',help='Return failure if repo, user or event data is unavailable')
    args=ap.parse_args();out=args.output.resolve()
    if args.fixture and (out==ROOT or ROOT in out.parents):ap.error('Fixture output must be outside the kit to keep sample data out of the README')
    config=validate_config(json.loads((ROOT/'projects.json').read_text()))
    data=json.loads(args.fixture.read_text()) if args.fixture else collect(config)
    now=datetime.now(timezone.utc).replace(microsecond=0)
    out.mkdir(parents=True,exist_ok=True)
    ok=render(config,data,out,now)
    print('Rendered public SVGs.' if ok else 'Rendered with clearly labeled unavailable data.')
    if args.strict and not ok:return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
