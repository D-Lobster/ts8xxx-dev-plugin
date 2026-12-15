"""Compare an independently reviewed CSV with EasyEDA Pro Protel2 export."""
import csv, sys
from pathlib import Path
from collections import defaultdict
def need(ok,msg):
    if not ok: raise ValueError(msg)
def check(csv_path,net_path):
    want=defaultdict(set)
    pins={}
    with open(csv_path,encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f)
        need({'位号','脚号','核对用网络'}<=set(rows.fieldnames or []),'缺列')
        for i,r in enumerate(rows,2):
            ref,j,n=[(r[k] or '').strip() for k in ('位号','脚号','核对用网络')]
            p=ref+'-'+j
            need(ref and j and n and n not in ('?','待确认','UNKNOWN'),f'第{i}行缺数据或待确认')
            need(p not in pins,'重复端点 '+p)
            pins[p]=n
            if n not in ('NC','OPEN'): want[n].add(p)
    need(want,'无待核对网络')
    lines=[s.strip() for s in Path(net_path).read_text('utf-8-sig').splitlines() if s.strip()]
    need(lines and lines[0].upper()=='PROTEL NETLIST 2.0','要求 Protel2 文本导出')
    seen={}; groups={}; refs=set(); i=1
    while i<len(lines):
        start=lines[i]
        need(start in ('[','('),f'无法解析 {start[:50]}')
        end=lines.index(']' if start=='[' else ')',i+1)
        data=lines[i+1:end];i=end+1
        if start=='[':
            if 'DESIGNATOR' in data:
                ref=data[data.index('DESIGNATOR')+1]
                need(ref not in refs,'重复器件 '+ref);refs.add(ref)
            continue
        need(len(data)>1,'空网络')
        name=data[0];need(name not in groups,'重复网络段 '+name)
        groups[name]=set()
        for line in data[1:]:
            p=line.split()[0]
            need(p not in seen,'重复或跨网端点 '+p)
            seen[p]=name;groups[name].add(p)
    need(groups,'网表不含网络')
    issues=[]
    if refs:
        diff=refs^{p.rsplit('-',1)[0] for p in pins}
        if diff: issues.append('器件清单差异 '+' '.join(sorted(diff)))
    for p,n in seen.items():
        if p not in pins or pins[p] in ('NC','OPEN'):
            issues.append(f'{p} 预期 {pins.get(p,"未登记")} 实际 {n}')
    for n,ps in want.items():
        ns={seen.get(p,'<缺失>') for p in ps}
        if len(ns)!=1 or '<缺失>' in ns:
            issues.append(f'{n} 断开或缺失 '+', '.join(f'{p}={seen.get(p,"缺")}' for p in sorted(ps)))
            continue
        g=next(iter(ns))
        if groups[g]!=ps: issues.append(f'{n} 混入 '+', '.join(sorted(groups[g]-ps)))
        if g!=n and not g.startswith('$'): issues.append(f'网名不同 {n} -> {g}')
        if len(ps)==1: print('REVIEW 单端网络',n,*ps)
        if g.startswith('$') and g!=n: print('REVIEW 自动网名',n,'->',g)
    for s in issues: print('FAIL',s)
    if issues: return 1
    print('PASS 端点集合一致',len(want),'网',len(seen),'已连接引脚',len(pins)-len(seen),'未接脚。NC 标志、方向和封装需另查。')
    return 0
if __name__=='__main__':
    if len(sys.argv)!=3: sys.exit('python check_net.py pins.csv actual.net')
    try: sys.exit(check(*sys.argv[1:]))
    except (ValueError,IndexError,OSError,csv.Error) as e: sys.exit('STOP '+str(e))
