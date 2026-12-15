"""Compile a small orthogonal routing plan into EasyEDA Pro V4 source fragments. Offline only."""
import sys,json,csv,uuid
from pathlib import Path
from itertools import combinations
from check_net import need
def on(p,a,b):return all(min(x,y)<=v<=max(x,y) for x,y,v in zip(a,b,p))
def point(v):
    need(isinstance(v,list) and len(v)==2 and all(type(i)==int for i in v),'需要二维整数坐标 '+str(v))
    return tuple(v)
def build(table,recipe):
    spec=json.loads(Path(recipe).read_text('utf-8-sig'))
    pins={k:point(v) for k,v in spec['pins'].items()}
    names={}
    with open(table,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            p=r['位号'].strip()+'-'+r['脚号'].strip()
            need(p not in names,'重复引脚 '+p)
            names[p]=r['核对用网络'].strip()
    need(names.keys()==pins.keys() and len(set(pins.values()))==len(pins),'引脚清单不同或坐标重合')
    need(set(names.values()).isdisjoint({'','?','待确认','UNKNOWN'}),'存在待确认脚')
    need(bool(spec['paths']) and set(spec['paths'])==set(names.values())-{'NC','OPEN'},'网络清单不同')
    lines=[]
    for n,paths in spec['paths'].items():
        for path in paths:
            pts=[pins[p] if isinstance(p,str) else point(p) for p in path]
            for a,b in zip(pts,pts[1:]):
                need((a[0]==b[0])!=(a[1]==b[1]),f'{n} 斜线或零长 {a} {b}')
                lines.append((n,a,b))
    for (n,a,b),(m,c,d) in combinations(lines,2):
        if n==m: continue
        hit=all(max(min(x,y),min(z,w))<=min(max(x,y),max(z,w)) for x,y,z,w in zip(a,b,c,d))
        need(not hit,f'异网交叉 {n} {a}-{b} 与 {m} {c}-{d}')
    for p,v in pins.items():
        ns={n for n,a,b in lines if on(v,a,b)}
        need(ns=={names[p]}-{'NC','OPEN'},f'{p} 预期 {names[p]} 实际 {ns}')
    result={}
    for n in spec['paths']:
        seg=[(a,b) for m,a,b in lines if m==n]
        terminals={pins[p] for p in names if names[p]==n}
        dots=terminals|{pt for ab in seg for pt in ab}
        for (a,b),(c,d) in combinations(seg,2):
            for pt in [(a[0],c[1]),(c[0],a[1])]:
                if on(pt,a,b) and on(pt,c,d):dots.add(pt)
        edges=set()
        for a,b in seg:
            pts=sorted(pt for pt in dots if on(pt,a,b))
            edges.update(zip(pts,pts[1:]))
        need(bool(edges),n+' 无导线')
        connected={min(dots)}
        while True:
            more=connected|{p for e in edges if connected.intersection(e) for p in e}
            if more==connected:break
            connected=more
        need(connected==dots,n+' 支路未接上主干')
        for pt in dots-terminals:
            need(sum(pt in e for e in edges)>1,n+' 孤立线端 '+str(pt))
        result[n]=sorted(edges)
    return result
def fragment(groups):
    rows=[]
    def add(t,b):
        k=uuid.uuid4().hex[:16]
        rows.append([dict(type=t,id=k,ticket=len(rows)),b])
        return k
    for n,edges in groups.items():
        w=add('WIRE',dict(locked=False,zIndex=len(rows)))
        for (x,y),(xx,yy) in edges:
            add('LINE',dict(startX=x,startY=-y,endX=xx,endY=-yy,lineGroup=w,strokeColor=None,strokeWidth=None,strokeStyle=None,fillColor=None,fillStyle=None))
        x,y=edges[0][0]
        for key,value in [('Relevance','[]'),('NET',n)]:
            show=key=='NET'
            add('ATTR',dict(parentId=w,key=key,value=value,x=x if show else None,y=-y if show else None,
                rotation=0,keyVisible=False,valueVisible=show,align='LEFT_BOTTOM' if show else None,
                color='#00766D' if show else None,fontFamily=None,fontSize=9 if show else None,
                fontWeight=False,italic=False,underline=False,strikeout=False,fillColor=None,zIndex=len(rows),locked=False))
    return rows
if __name__=='__main__':
    if len(sys.argv)!=4:sys.exit('python route.py pins.csv routes.json out.json')
    try:
        result=build(*sys.argv[1:3])
        with open(sys.argv[3],'x',encoding='utf8') as f:json.dump(fragment(result),f,ensure_ascii=False,indent=2)
        for n,edges in result.items():print('OK',n,len(edges),'段')
        print('仅生成离线导线片段。未写入 EDA。')
    except (ValueError,OSError,KeyError,TypeError) as e:sys.exit('STOP '+str(e))
