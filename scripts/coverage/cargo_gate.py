"""v0.9.4 CLI threshold decoder; final integer strict_gate is unchanged.

Matches primary json.rs get_coverage_percent/get_uncovered_lines, including
first-filename region unions and covered-line subtraction across functions.
Only the equivalent ASCII Rust/Python regex subset is supported, fail closed.
"""
import math
import os
from pathlib import Path
import re
from common import require
from coverage_data import document

U64=(1<<64)-1


def unsigned(value):
    require(type(value) is int and 0<=value<=U64,'CLI JSON uint64 field differs')
    return value


def ignore_regex(pattern):
    require(isinstance(pattern,str) and pattern.isascii() and '\n' not in pattern and '\r' not in pattern,'unsupported CLI ignore expression')
    require(all(pattern[i:i+3]=='(?:' for i in range(len(pattern)) if pattern.startswith('(?',i)), 'unsupported Rust/Python regex feature')
    require(not re.search(r'\\[A-Za-z0-9]',pattern),'unsupported Rust/Python regex escape')
    require(not any(part in pattern for part in ('[[:','&&','~~','--','*+','++','?+','}+')),'unsupported Rust/Python regex set or quantifier')
    escaped=False;inside=False;index=0
    while index<len(pattern):
        char=pattern[index]
        if escaped:escaped=False
        elif char=='\\':escaped=True
        elif char=='[':
            require(not inside,'unsupported nested Rust character class');inside=True
            require(index+1<len(pattern) and pattern[index+1]!=']'
                and pattern[index+1:index+3]!='^]','unsupported empty/leading-close character class')
        elif char==']':
            require(inside,'unsupported literal closing bracket');inside=False
        elif char=='{' and not inside:
            quantifier=re.match(r'\{[0-9]+(?:,[0-9]*)?\}',pattern[index:])
            require(quantifier is not None,'unsupported Rust/Python brace syntax')
            index+=len(quantifier.group())-1
        elif char=='}' and not inside:require(False,'unsupported literal closing brace')
        index+=1
    require(not inside and not escaped,'incomplete supported ignore expression')
    try:return re.compile(pattern,re.ASCII)
    except re.error:require(False,'invalid supported CLI ignore expression')


def union(ranges):
    result=[]
    for start,end in sorted(ranges):
        if result and start<=result[-1][1]+1:result[-1]=(result[-1][0],max(end,result[-1][1]))
        else:result.append((start,end))
    return result


def subtract(zero,positive):
    result=[];positive=union(positive)
    for start,end in union(zero):
        cursor=start
        for left,right in positive:
            if right<cursor:continue
            if left>end:break
            if left>cursor:result.append((cursor,min(end,left-1)))
            cursor=max(cursor,right+1)
            if cursor>end:break
        if cursor<=end:result.append((cursor,end))
    return result


def cli_threshold(value,ignore,workspace,snapshot):
    document(value)
    def integers(item):
        if type(item) is int:unsigned(item)
        elif isinstance(item,dict):
            for key,child in item.items():
                if key!='percent':integers(child)
        elif isinstance(item,list):
            for child in item:integers(child)
    integers(value)
    if 'cargo_llvm_cov' in value:
        require(value['cargo_llvm_cov']['manifest_path']==str(Path(workspace)/'Cargo.toml'),'CLI workspace manifest differs')
    regex=ignore_regex(ignore);zero={};positive={};count=covered=0.0
    for group in value['data']:
        lines=group['totals']['lines'];count+=float(unsigned(lines['count']));covered+=float(unsigned(lines['covered']))
        percent=lines['percent'];require(type(percent) in (int,float) and math.isfinite(percent) and 0<=percent<=100,'CLI JSON percent field differs')
        for function in group['functions']:
            filenames=function['filenames'];require(isinstance(filenames,list) and all(isinstance(n,str) for n in filenames),'CLI filenames differ')
            if not filenames:continue
            filename=filenames[0]
            require(filename.isascii() and '\x00' not in filename and '\n' not in filename and '\r' not in filename
                and Path(filename).is_absolute(),'unsupported CLI source filename')
            if regex.search(filename):continue
            normalized=Path(os.path.normpath(filename));root=Path(workspace)
            require(normalized.is_relative_to(root) and str(normalized.relative_to(root)) in snapshot,'CLI unignored function source is outside pinned source')
            events={}
            for region in function['regions']:
                require(isinstance(region,list) and len(region)==8,'CLI region tuple differs')
                for number in region:unsigned(number)
                first,last,execution=region[0],region[2],region[4]
                require(first<=last,'CLI reversed region range')
                for position,delta,present in ((first,execution,1),(last+1,-execution,-1)):
                    prior=events.setdefault(position,[0,0]);prior[0]+=delta;prior[1]+=present
            balance=presence=0;positions=sorted(events)
            for index,position in enumerate(positions[:-1]):
                balance+=events[position][0];presence+=events[position][1];require(0<=balance<=U64,'CLI region count accumulation overflow')
                end=positions[index+1]-1
                if presence>0:(positive if balance>0 else zero).setdefault(filename,[]).append((position,end))
            if positions:require(balance+events[positions[-1]][0]==0 and presence+events[positions[-1]][1]==0,'CLI region event closure differs')
    uncovered={name:subtract(ranges,positive.get(name,[])) for name,ranges in zero.items()}
    uncovered={name:ranges for name,ranges in uncovered.items() if ranges}
    number=sum(end-start+1 for ranges in uncovered.values() for start,end in ranges)
    percent=covered*100.0/count if count else 0.0
    return {'schema':'cargo-llvm-cov-v091-threshold-v1','lines_percent':percent,'uncovered_line_union':number,
        'uncovered_ranges':{name:[list(pair) for pair in ranges] for name,ranges in sorted(uncovered.items())},
        'fail_under_lines':100,'fail_uncovered_lines':0,'exit':1 if percent<100.0 or number>0 else 0}
