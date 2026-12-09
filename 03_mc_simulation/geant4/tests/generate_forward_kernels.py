"""Reproduce the mechanical active-source C++ port with Netlib f2c 20240504.

Usage: python generate_forward_kernels.py F2C WORK --output NEW_HEADER --manifest NEW_MANIFEST
The original Fortran corpus is never edited. Production needs no f2c runtime.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
NAMES = ('wall_clus', 'wall_var', 'wall_ass_w1_w2', 'double_bar', 'russwall', 'ana_wal', 'wall_att')

# Both builds use the pinned archive below. The second rebuild reproduced
# the complete pre-correction header byte-for-byte on the 27.2 toolchain.
PINNED_F2C_SHA256 = {
    '1918079b4bdce7990439b1a115bbf5a484fd301fa9395b848e4576499e363ea1',
    '6dc7f1ffd99f918dc9c1d13f89d99dc49f3559709303eeebacecd379ce11de0b',
}

def mc1321(method, old, new):
    if method.count(old) != 1:
        raise ValueError(f'changed selected26 MC source anchor: {old}')
    return method.replace(old, new)


def prepare(work):
    work.mkdir(parents=True, exist_ok=True)
    (work/'GRAAL_machine.h').write_text('/* isolated machine */\n')
    (work/'pilot.h').write_text('#define GRAAL_26\n#define GRAAL_NEW_PLAN\n#define GRAAL_WALL_ALESSIA\n#define GRAAL_RUSSWALL2\n#define GRAAL_OLD_CYL\n')
    src=work/'src'; src.mkdir(exist_ok=True)
    archive=ROOT/'docs/reference/fortran/prog/prean'
    for f in (archive/'include').glob('*.inc'): shutil.copyfile(f,src/f.name)
    for name in NAMES: shutil.copyfile(archive/'src'/f'{name}.F',src/f'{name}.F')
    return src

# Explicit logical source statements pin every instrumented transition. Matching
# source positions (rather than rewriting expressions) preserves f2c arithmetic.
WALL_TRANSITIONS = {
 'wall_clus': {
  'IP1_COR(I_COR)=IP1(I)': 'wall_seed(0,i_cor__);',
  'IP2_COR(J_COR)=IP2(J)': 'wall_seed(1,j_cor__);',
  'IASS_W1(NN)=-11': 'wall_pair(0,i__,nn);',
  'IASS_W1(NN1)=-11': 'wall_pair(0,mm1,nn1);',
  'IASS_W2(NN2)=-11': 'wall_pair(1,mm2,nn2);',
  'WAL_PAR(4,M_WAL)=WAL_PAR(4,M_WAL)+A_DE1(I)': 'wall_add(muroass_.m_wal__,0,i__);',
  'WAL_PAR(4,J)=WAL_PAR(4,J)+A_DE1(MM1)': 'wall_add(j,0,mm1);',
  'WAL_PAR(6,J)=WAL_PAR(6,J)+A_DE2(MM2)': 'wall_add(j,1,mm2);',
  'WAL_PAR(4,M_WAL+M11)=WAL_PAR(4,M_WAL+M11)+A_DE1(I)': 'wall_add(muroass_.m_wal__+m11,0,i__);',
 },
 'wall_ass_w1_w2': {
  'IND_PAR(4,J)=I2': 'wall_begin(*j,*iopt,*i1,*i2);',
 },
 'double_bar': {
  # All three H and all three V branches share these exact statements.
  'IND_PAR(4,M_WAL)=K': 'wall_add(muroass_.m_wal__,1,*k);',
  'IND_PAR(3,M_WAL)=K': 'wall_add(muroass_.m_wal__,0,*k);',
 },
}

def source_statements(raw):
    statements=[]
    for line_number,line in enumerate(raw.splitlines(),1):
        if not line.strip() or line[0] in '*Cc!': continue
        text=line[6:].split('!')[0].replace(' ','').upper()
        if len(line)>5 and line[5] not in ' 0':
            statements[-1][1]+=text
        else: statements.append([line_number,text])
    return statements

def instrument(name, raw, method):
    transitions=WALL_TRANSITIONS.get(name,{})
    counts={key:0 for key in transitions}
    positions=[]
    for line_number,statement in source_statements(raw):
        if statement not in transitions: continue
        counts[statement]+=1
        # f2c records the first physical line of each logical statement.
        variable=statement.split('(')[0]
        field={'IP1_COR':'tofmuro1_.ip1_cor__','IP2_COR':'tofmuro2_.ip2_cor__',
               'IASS_W1':'tofmuro1_.iass_w1__','IASS_W2':'tofmuro2_.iass_w2__',
               'WAL_PAR':'muroass_.wal_par__','IND_PAR':'muroass_.ind_par__'}[variable]
        pattern=r'(?m)^[ \t]*'+re.escape(field)+r'\[.*?;'
        matches=[m for m in re.finditer(pattern,method,re.S)
                 if re.search(r'ftnlen\)\s*'+str(line_number)+r'\b',m.group())]
        if len(matches)!=1: raise ValueError(f'{name}:{line_number}: expected one source assignment')
        m=matches[0]
        added='\n    '+transitions[statement]+' // WALL_TRUTH '+name+':'+str(line_number)
        method=method[:m.end()]+added+method[m.end():]
        positions.append(dict(routine=name,line=line_number,statement=statement,record=transitions[statement]))
    expected=3 if name=='double_bar' else 1
    if any(count!=expected for count in counts.values()):
        raise ValueError(f'WALL source transition inventory changed: {name}: {counts}')
    return method,positions

def generate(f2c: Path, work: Path, *, output: Path, manifest: Path) -> None:
    for destination in (output,manifest):
        if destination.exists() or destination.is_symlink(): raise FileExistsError(destination)
    if hashlib.sha256(f2c.read_bytes()).hexdigest() not in PINNED_F2C_SHA256:
        raise ValueError('requires exact campaign-verified f2c executable')
    version=subprocess.run([str(f2c),'--version'],capture_output=True,text=True,check=True).stdout
    if 'version 20240504.' not in version:raise ValueError('requires pinned Netlib f2c20240504')
    src=prepare(work)
    temporary=work/'tmp';temporary.mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(temporary.resolve()),PYTHONDONTWRITEBYTECODE='1')
    commons={}; constants={}; methods=[]; source_manifest=[]; positions=[]
    for name in NAMES:
        source=src/f'{name}.F'
        raw=subprocess.run(['gfortran','-E','-cpp','-P','-ffixed-line-length-none','-I',str(work),'-I',str(src),str(source)],capture_output=True,text=True,check=True,env=env).stdout
        (work/f'{name}.f').write_text(raw)
        subprocess.run([str(f2c),'-R','-C++','-C','-a','-trapuv','-w','-f',f'{name}.f'],cwd=work,check=True,env=env)
        text=(work/f'{name}.c').read_text()
        # COMMON names become per-event object members; no global state.
        for decl, cname in re.findall(r'(struct \{.*?\} (\w+);)',text,re.S):
            if cname in commons: assert commons[cname]==decl
            commons[cname]=decl
        aliases=dict(re.findall(r'^#define (\w+) (\w+)$',text,re.M))
        for cdecl,cname in re.findall(r'(static integer (\w+) = \d+;)',text): constants[cname]=cdecl.replace('static ','')
        start=re.search(r'(?:/\* Subroutine \*/ int|doublereal|real) '+name+r'_+\(',text).start()
        method=text[start:text.rindex('#ifdef __cplusplus')]
        # Runtime declarations become local inline helpers / class methods.
        method=re.sub(r'    extern .*?;\n','',method,flags=re.S)
        method=re.sub(r'    /\* Builtin functions \*/.*?/\* Local variables \*/','    /* Local variables */',method,flags=re.S)
        for old,new in aliases.items(): method=re.sub(r'\b'+old+r'\b',new,method)
        for math in ('sqrt','acos','atan2','atan','cos','sin','tan','abs','min','max'):
            method=re.sub(r'\b'+math+r'\(', 'std::'+math+'(',method)
        # f2c's abs macro expands more widely than the C++ overload.
        # REAL intrinsics use float overloads, preserving source binary32.
        method=method.replace('static cilist','cilist')
        method=method.replace('th_dif__ /', 'defined(th_dif__, \"WALL_CLUS.TH_DIF\") /').replace('eow > eowlim', 'eow > defined(eowlim, \"RUSSWALL.EOWLIM\")')
        # Complete only the source holes reached by the studied MC profile.
        if name=='wall_clus':
            init = '_uninit_f2c(&th_dif__,4,1L);'
            method = mc1321(method, init, init+'\n    if (mc_run1321()) th_dif__ = (float)11.54; // WIDTH_BAR')
            method=method.replace('if (lm1_cor__ > 3 || lm2_cor__ > 3) {', 'if (lm1_cor__ > 3 || lm2_cor__ > 3) {\n        wall_multiplicity_rejected=true;')
        if name=='russwall':
            init = '_uninit_f2c(&eowlim,4,1L);'
            method = mc1321(method, init, init+'\n    if (mc_run1321()) eowlim = (float).002;')
            method = mc1321(method, 'if (event_.idrun < 833) {',
                            'if (event_.idrun < 833 || mc_run1321()) {')
            method=method.replace('L100:', 'L100:\n    shower_ranges.emplace_back(i__, kmod);')
            method=method.replace('if (bc1 !=', 'if (defined(bc1, \"RUSSWALL.alignment\") !=')
        # Unused source I/O remains a domain-error trap, never stdout output.
        method=re.sub(r'_0\s*\+\s*', '', method)  # trapuv copy-touch only
        method, recorded=instrument(name,raw,method)
        positions.extend(recorded)
        methods.append(method)
        source_manifest.append(dict(path=str((ROOT/'docs/reference/fortran/prog/prean/src'/f'{name}.F').relative_to(ROOT)),sha256=hashlib.sha256(source.read_bytes()).hexdigest(),preprocessed_sha256=hashlib.sha256(raw.encode()).hexdigest(),generated_c_sha256=hashlib.sha256(text.encode()).hexdigest()))
    included=set()
    for name in NAMES:
        included.update(re.findall(r'#include \"([^\"]+\.inc)\"', (src/f'{name}.F').read_text()))
    for name in sorted(included):
        f=src/name
        source_manifest.append(dict(path='docs/reference/fortran/prog/prean/include/'+name,sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
    for name in ('prean/pilot.h','prean/Makefile','prean/src/analysis.F','prean/src/find_track.F','prean/src/constan.F'):
        f=ROOT/'docs/reference/fortran/prog'/name
        source_manifest.append(dict(path=str(f.relative_to(ROOT)),sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
    body='\n'.join(methods)
    used={name for name in commons if re.search(r'\b'+name+r'\.',body)}
    header='''// Generated by tests/generate_forward_kernels.py; do not hand-edit arithmetic.
// Active archived source, f2c 20240504; scoped MC1321 completions in generator.
// COMMON blocks are per-instance. No libf2c or Fortran production dependency.
#ifndef GRAAL_FORWARD_SOURCE_KERNELS_HH
#define GRAAL_FORWARD_SOURCE_KERNELS_HH
#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wshift-op-parentheses"
#pragma clang diagnostic ignored "-Wself-assign"
#pragma clang diagnostic ignored "-Wlogical-op-parentheses"
#pragma clang diagnostic ignored "-Wunused-parameter"
#endif
#include <array> // WALL_TRUTH
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
namespace forward26 { namespace source {
using real=float; using doublereal=double; using integer=int; using logical=int; using ftnlen=int;
struct Undefined : std::runtime_error { using std::runtime_error::runtime_error; };
struct cilist { int a,b,c,d,e; };
inline void _uninit_f2c(void* p,int type,long n) {
  if(type==3 || type==8) std::fill_n(static_cast<int*>(p),n,-1000000000);
  else if(type==4) std::fill_n(static_cast<float*>(p),n,std::numeric_limits<float>::quiet_NaN());
  else throw Undefined("unsupported source scalar type");
}
[[noreturn]] inline int s_rnge(const char* array,int index,const char* routine,int line) {
  throw Undefined(std::string(routine)+":"+std::to_string(line)+" "+array+" index "+std::to_string(index+1));
}
[[noreturn]] inline int s_wsle(cilist*) { throw Undefined("source diagnostic/error path"); }
inline int do_lio(int*,int*,const char*,int) { return 0; }
inline int e_wsle() { return 0; }
inline float defined(float x,const char* name) { if(!std::isfinite(x)) throw Undefined(name); return x; }
struct Kernels {
bool mc_run1321() const { return lflag_.lsimul && !lflag_.ldata && event_.idrun == 1321; }
std::vector<std::pair<int,int>> shower_ranges;
bool wall_multiplicity_rejected=false;
// WALL_TRUTH_BEGIN: opt-in identities only; native numerical state untouched.
bool wall_truth=false;
std::array<std::array<unsigned,3>,2> wall_hit_members{};
std::array<std::array<unsigned,2>,3> wall_cluster_members{};
void wall_seed(int p,int hit) {
  if(wall_truth) wall_hit_members.at(p).at(hit-1)=1u<<(hit-1);
}
void wall_pair(int p,int a,int b) {
  if(!wall_truth)return;
  auto& hits=wall_hit_members.at(p);
  unsigned both=hits.at(a-1)|hits.at(b-1);
  hits.at(a-1)=both;hits.at(b-1)=both;
}
void wall_add(int cluster,int p,int hit) {
  if(wall_truth && hit>0)wall_cluster_members.at(cluster-1).at(p)|=wall_hit_members.at(p).at(hit-1);
}
void wall_begin(int cluster,int option,int h,int v) {
  if(!wall_truth)return;
  wall_cluster_members.at(cluster-1)={};
  if(option==0 || option==1)wall_add(cluster,0,h);
  if(option==0 || option==2)wall_add(cluster,1,v);
}
// WALL_TRUTH_END
'''
    header=header.replace('// Generated', (ROOT/'03_mc_simulation/geant4/tests/forward_f2c_license.txt').read_text()+'// Generated')
    header+='\n'.join(commons[c][:-1]+'{};' for c in commons if c in used)+'\n'
    header+='\n'.join(constants.values())+'\n'+body+'\n};\n}}\n#if defined(__clang__)\n#pragma clang diagnostic pop\n#endif\n#endif\n'
    # Function argument pointer decrements are source 1-based adjustments. The
    # public wrapper passes the second element of padded buffers, so valid.
    with output.open('x') as stream: stream.write(header)
    source_manifest.append(dict(generator='Netlib f2c 20240504',source_url='https://www.netlib.org/f2c/src.tgz',source_archive_sha256='b2824a6f7b75ffe0193ce9ba55463191a7af7c2ffe10e371e372451e2b527e09',options='-R -C++ -C -a -trapuv -f',sha256=hashlib.sha256(header.encode()).hexdigest()))
    with manifest.open('x') as stream:
        json.dump(dict(sources=source_manifest, wall_truth_transitions=positions,
                       generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                       f2c_sha256=hashlib.sha256(f2c.read_bytes()).hexdigest(),
                       f2c_path=str(f2c.resolve()),f2c_version=version.strip(),
                       actual_translation_options=['-R','-C++','-C','-a','-trapuv','-w','-f']),stream,indent=2)
        stream.write('\n')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('f2c',type=Path)
    parser.add_argument('work',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True)
    args=parser.parse_args()
    generate(args.f2c.resolve(),args.work.resolve(),output=args.output.resolve(),manifest=args.manifest.resolve())
