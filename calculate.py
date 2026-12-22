"""One JSON value on standard input. Uses no network or third-party packages."""
import json
import sys
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_CEILING
from collections import defaultdict

def check(test, msg):
    if not test:
        raise ValueError(msg)

def num(x, lo=0, hi=None, strict=False):
    check(not isinstance(x, bool) and isinstance(x, (int,D,str)), "请提供数字，暂不支持空值、布尔值和带单位的字符串")
    v = D(str(x))
    check(v.is_finite() and v.adjusted() < 15 and v.as_tuple().exponent >= -9, "请检查数字量级或精度")
    if lo is not None:
        check(v > lo if strict else v >= lo, f"{x} 超出下限条件")
    if hi is not None:
        check(v <= hi, f"{x} 超出上限 {hi}")
    return v

def integer(x, lo=0):
    v = num(x,lo)
    check(v == int(v), "要求整数，请核对数量和时间")
    return int(v)

def label(x):
    check(isinstance(x,str) and 0 < len(x.strip()) <= 80, "代号必须为非空短文本")
    return x.strip()

def rows(x, empty=False):
    check(isinstance(x,list) and (empty or len(x)>0), "需要列表，缺失明细不能当作零")
    return x

def money(x):
    return str(D(x).quantize(D('0.01'),rounding=ROUND_HALF_UP))

def ceil(x):
    return int(x.to_integral_value(rounding=ROUND_CEILING))

def fields(obj, required):
    check(isinstance(obj,dict), "请按样例提供对象")
    missing = set(required.split()) - set(obj)
    check(not missing, "缺字段 " + ", ".join(sorted(missing)))
    extra = set(obj) - set(required.split())
    check(not extra, "请确认多余字段 " + ", ".join(sorted(extra)))
    return [obj[k] for k in required.split()]

def distinct(seen,k):
    check(k not in seen, f"重复代号 {k}，先核对来源和粒度")
    seen.add(k)


def solve(a):
    import re
    if isinstance(a,dict) and 'srt' in a:
        duration,ss,srt,targets=fields(a,'duration shots srt targets')
        check(isinstance(srt,str) and isinstance(targets,dict),'提供单轨 SRT 文本和序号字典')
        def stamp(x):
            m=re.fullmatch(r'(\d{1,3}):([0-5]\d):([0-5]\d)[,.](\d{3})',x.strip())
            check(m is not None,'时码应为 时:分:秒,毫秒')
            h,mi,s,ms=map(int,m.groups())
            return ((h*60+mi)*60+s)*1000+ms
        cc=[]
        for block in re.split(r'\n[ \t]*\n+',srt.lstrip('\ufeff').replace('\r\n','\n').replace('\r','\n').strip()):
            lines=block.strip().splitlines()
            check(len(lines)>=3 and lines[0].strip().isdigit(),'字幕序号或正文缺失')
            idx=lines[0].strip()
            start,end=lines[1].split('-->')
            cc.append({'id':idx,'start':stamp(start),'end':stamp(end),'target':targets.get(idx)})
        check(set(targets)<={r['id'] for r in cc},'指定的序号在字幕中不存在')
    else:
        duration,ss,cc=fields(a,'duration shots captions')
    duration=integer(duration,1)
    shots=[]; seen=set(); caps=[]
    for r in rows(ss,True):
        s,e,ts=fields(r,'start end tags')
        s,e=integer(s),integer(e)
        check(s<e<=duration,'镜头时间超界或倒置')
        shots.append((s,e,{label(t) for t in rows(ts,True)}))
    shots.sort(key=lambda z:z[0])
    check(all(l[1]<=r[0] for l,r in zip(shots,shots[1:])),'同一时间请用一行多标签')
    for r in rows(cc):
        i,s,e,t=fields(r,'id start end target')
        i=label(i)
        distinct(seen,i)
        s,e=integer(s),integer(e)
        check(s<e,'字幕时长须为正')
        caps.append((s,e,i,label(t) if t is not None else None))
    check(len(caps)*(len(shots)+len(caps))<=8000000,'请按片段拆分')
    caps.sort()
    issues=[]; overlaps=[]; skipped=[]
    for idx,(s,e,i,t) in enumerate(caps):
        cursor=s; spans=[]; gaps=[]
        if t is None:
            skipped.append(i)
            if s<duration: spans.append([s,min(e,duration)])
            cursor=min(e,duration)
        for u,v,tags in (shots if t is not None else []):
            x,y=max(s,u),min(e,v)
            if x>=y: continue
            if cursor<x: gaps.append([cursor,x,'无标注'])
            if t in tags:
                if spans and spans[-1][1]==x: spans[-1][1]=y
                else: spans.append([x,y])
            else: gaps.append([x,y,'无对应标签' if tags else '无标注'])
            cursor=y
        if cursor<min(e,duration): gaps.append([cursor,min(e,duration),'无标注'])
        if e>duration: gaps.append([max(s,duration),e,'超片尾'])
        for x,y,j,_ in caps[idx+1:]:
            if x>=e: break
            overlaps.append([i,j,min(e,y)-x])
        length=sum(y-x for x,y in spans)
        check(length+sum(y-x for x,y,_ in gaps)==e-s,'时码未闭合')
        if gaps: issues.append({"序号":i,"缺口":gaps,"最长匹配":None if t is None else max(spans,default=[],key=lambda p:p[1]-p[0]),"匹配率":None if t is None else money(100*D(length)/(e-s))+'%'})
    return {"未核内容序号":skipped,"问题":issues,"压字毫秒":overlaps,"核对条数":len(caps)}



def unique_pairs(kv):
    data={}
    for k,v in kv:
        check(k not in data,"JSON 键重复，请合并或改名")
        data[k]=v
    return data

if __name__ == "__main__":
    try:
        source = sys.stdin.buffer.read(4000001)
        check(len(source)<=4000000, "一次输入请控制在 4 MB 以内")
        request = json.loads(source.decode('utf-8-sig'), parse_float=D, object_pairs_hook=unique_pairs)
        result = solve(request)
        code=0
    except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, RecursionError) as e:
        result={"待核":str(e)}
        code=2
    sys.stdout.buffer.write((json.dumps(result,ensure_ascii=False,default=str,indent=2)+"\n").encode("utf-8"))
    sys.exit(code)
