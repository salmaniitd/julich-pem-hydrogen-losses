#!/usr/bin/env python3
"""S15A: seed robustness of the frozen S15 wind/dispatch model (no DNN training).

Run in the existing helsinki_hres environment from the GitHub clone:
  python JULICH3_S15A_TURBULENCE_ROBUSTNESS.py --root .
Optional: --workers 4 --seeds 30 --intensity-seeds 30
Outputs are new, isolated, resumable, and never overwrite S15 files.
"""
from __future__ import annotations
import os
for _name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_name, '1')
import argparse, copy, hashlib, importlib.util, json, math, platform, sys, time, traceback, zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

VERSION = '1.0.0'
SOURCE = 'JULICH3_S15_UNIFIED_DIGITAL_TWIN.py'
RESULTS = 'results/unified_twin'
PINS = {SOURCE:'1794fc8685f5da1f97692fb0fc6e614af8cfa9e9',
        'S15_RECEIPT.json':'6a588136e260f3bf5c105bcf600272833c265a4e',
        'SCENARIO_PLANT_RULES_P2.json':'59ed76f6b823a331d10a71e9aa5759e6960888d2'}
CSV_SHA = '6e8acd6cff9c451a6be990d06efe9b3efa5f28d518bb6eff826719e18b737f6c'
CONFIG_SHA = '28205fc3619031ef7ace45036365adc159f0ffc774f790bac557e5812d255eb6'
SOURCES = ('NASA','DWD','NASA_QM')
IREFS = (0.0, .08, .12, .14, .16, .18)
REFERENCE = .14
# Proposed numerical-precision targets, not physical-validation criteria.
MC_HALF_WIDTH_TARGET = .10  # starts/day
MC_PREFIX_SHIFT_TARGET = .10  # absolute change from first 20 to first 30 (default)
COLORS = {'NASA':'#C75B12','DWD':'#2477B3','NASA_QM':'#008A70'}
G = {}


def log(message):
    print(f'[{datetime.now().strftime("%H:%M:%S")}] {message}', flush=True)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha_file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()


def git_blob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()

def verify_pin(path, expected):
    b=path.read_bytes()
    lf=b.replace(b'\r\n',b'\n')
    candidates={'raw':b,'LF':lf,'CRLF':lf.replace(b'\n',b'\r\n')}
    modes=[k for k,v in candidates.items() if git_blob(v)==expected]
    require(modes, f'GitHub blob mismatch: {path}. Restore the frozen S15 release; do not bypass this check.')
    return {'path':str(path),'sha256_local':sha_bytes(b),'git_blob_sha1':expected,'matched_encoding':modes[0]}


def strict_json(o):
    if isinstance(o,dict): return {str(k):strict_json(v) for k,v in o.items()}
    if isinstance(o,(list,tuple)): return [strict_json(v) for v in o]
    if isinstance(o,(bool,np.bool_)): return bool(o)
    if isinstance(o,(int,np.integer)): return int(o)
    if isinstance(o,(float,np.floating)): return float(o) if np.isfinite(o) else None
    return o


def atomic_json(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(strict_json(obj),indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)


def atomic_csv(path,df):
    tmp=path.with_suffix(path.suffix+'.tmp')
    df.to_csv(tmp,index=False,float_format='%.12g'); os.replace(tmp,path)


def import_s15(root):
    spec=importlib.util.spec_from_file_location('_frozen_s15',root/SOURCE)
    require(spec is not None and spec.loader is not None,'Cannot import S15')
    mod=importlib.util.module_from_spec(spec); sys.modules[spec.name]=mod; spec.loader.exec_module(mod)
    return mod


def load_inputs(root):
    rd=root/RESULTS
    pins=[verify_pin(root/SOURCE,PINS[SOURCE])]
    for name in ('S15_RECEIPT.json','SCENARIO_PLANT_RULES_P2.json'):
        pins.append(verify_pin(rd/name,PINS[name]))
    csv=rd/'H_SCENARIO_YEARS.csv'
    require(csv.is_file(),'Missing H_SCENARIO_YEARS.csv. Run git lfs pull in the repository.')
    require(sha_file(csv)==CSV_SHA,'Frozen scenario CSV SHA-256 mismatch (possibly a Git LFS pointer). Run git lfs pull; use the original release.')
    receipt=json.loads((rd/'S15_RECEIPT.json').read_text(encoding='utf-8-sig'))
    R=json.loads((rd/'SCENARIO_PLANT_RULES_P2.json').read_text(encoding='utf-8-sig'))
    require(receipt['config_sha256']==CONFIG_SHA,'Receipt config is not the audited S15 run.')
    require(receipt['verdict']['acceptance']['status']=='FULLY_VALIDATED','Frozen acceptance status is not FULLY_VALIDATED.')
    m=import_s15(root); c=m.CONFIG
    require(m.cfg_hash()==CONFIG_SHA,'Imported S15 configuration differs from receipt.')
    require(c['scenario']['seeds']==[1,2,3] and c['scenario']['sources']==list(SOURCES),'Unexpected S15 primary scenarios.')
    require(c['wind']['period']==['2024-01-01','2025-12-31'] and c['scenario']['max_days'] is None,'Unexpected simulation period.')
    require(c['downscale']['iec_iref']==REFERENCE,'Unexpected reference turbulence.')
    manifest=root/c['wind']['input_dir_name']/'WIND_MANIFEST.json'
    require(manifest.is_file() and manifest.parent.joinpath('raw').is_dir(),'Missing frozen S15 wind cache. Run git lfs pull. No new inputs will be downloaded.')
    require(sha_file(manifest)==receipt['wind_manifest_sha256'],'Frozen wind manifest SHA-256 mismatch.')
    man,nasa,nasa_all,dwd,station,man_sha=m.acquire_wind(root,True)
    require(man_sha==receipt['wind_manifest_sha256'],'Wind manifest changed.')
    cal=m.calibrate_10min(dwd,c['wind']['calibration_years'])
    ref=receipt['verdict']['W2_downscaling']['calibration']
    for k in ('phi','sigma'):
        require(np.isclose(cal[k],ref[k],rtol=0,atol=1e-12),f'Frozen AR(1) {k} mismatch.')
    hs,U,_,a_med=m.hub_hourly(nasa)
    hub=(c['downscale']['hub_height_m']/10.)**a_med
    sv=receipt['verdict']['sources']
    require(np.isclose(hub,sv['hub_scale_from_10m'],rtol=0,atol=1e-12),'Hub scale mismatch.')
    for key,refkey in [('P_min_kW','plant_P_min_kW'),('P_rated_turbine_kW','turbine_rated_kW')]:
        require(np.isclose(R[key],sv[refkey],rtol=0,atol=1e-12),f'Plant rule mismatch: {key}')
    qm=m.fit_quantile_map(nasa_all,dwd,hub); Uqm=m.apply_quantile_map(U,qm)
    # Reproduce the exact S15 source construction; no alternative wind model.
    base={'hour_s':hs,'U_hub':U,'cal':cal}
    src={'NASA':{**base,'kind':'nasa'},
         'DWD':{**base,'U_hub':Uqm,'kind':'dwd','dwd_t_end':dwd['t_end_s'].to_numpy(np.int64).astype(float),
                'dwd_ff_hub':dwd['ff'].to_numpy(float)*hub},
         'NASA_QM':{**base,'U_hub':Uqm,'kind':'nasa'}}
    archive=pd.read_csv(csv)
    require({'group','seed','year','strategy','days','starts','median_off_s','fraction_off_le_900s','on_hours'}.issubset(archive.columns),'Archived S15 scenario schema mismatch.')
    # The strategy is not an independent realisation; use ALWAYS_VENT once.
    archive=archive[archive.strategy.eq('ALWAYS_VENT')].copy()
    require(not archive.duplicated(['group','seed','year']).any(),'Duplicate S15 archived run keys.')
    provenance={'pins':pins,'scenario_csv_sha256':CSV_SHA,'wind_manifest_sha256':man_sha,
                'wind_files_verified':len(man['files']),'station':station,'ar1':cal,'hub_scale':hub,
                'config_sha256':CONFIG_SHA,'plant_P_min_kW':R['P_min_kW'],'turbine_rated_kW':R['P_rated_turbine_kW'],
                'script_receipt_sha256':receipt['script_sha256'],'source_sha256_matches_receipt':sha_file(root/SOURCE)==receipt['script_sha256']}
    return m,src,R,archive,receipt,provenance


def dispatch_onoff(Pav,Pmin,interval,min_on,min_off):
    """Exact S15 operate() stage (a), without downstream current/voltage work."""
    nb=len(Pav); Pcmd=np.r_[0.,Pav[:-1]]; desire=Pcmd>=Pmin
    n_on=int(math.ceil(min_on/interval)); n_off=int(math.ceil(min_off/interval))
    on_b=np.zeros(nb,bool); on,dur=False,10**9
    for k in range(nb):
        if on:
            if (not desire[k]) and dur>=n_on: on,dur=False,0
        else:
            if desire[k] and dur>=n_off: on,dur=True,0
        dur+=1; on_b[k]=on
    return on_b,Pcmd


def segments(on_b):
    # Identical to S15: reset at each annual boundary; last off interval is censored.
    nb=len(on_b); prev=np.r_[False,on_b[:-1]]
    sb=np.flatnonzero(on_b & ~prev); eb=np.flatnonzero(~on_b & prev)
    ks=np.searchsorted(eb,sb,'right'); kn=np.searchsorted(sb,sb,'right')
    stop=(np.where(ks<len(eb),eb[np.minimum(ks,max(len(eb)-1,0))],nb) if len(eb) else np.full(len(sb),nb))
    nxt=(np.where(kn<len(sb),sb[np.minimum(kn,max(len(sb)-1,0))],nb) if len(sb) else np.array([],dtype=int))
    return sb,stop,nxt,kn>=len(sb)


def power_blocks(m,U,R,nI,chunk_blocks=50000):
    # Chunk only at dispatch block boundaries; original turbine_power() and mean(1).
    nb=len(U)//nI; p=np.empty(nb,dtype=float)
    for k in range(0,nb,chunk_blocks):
        e=min(k+chunk_blocks,nb)
        p[k:e]=m.turbine_power(U[k*nI:e*nI],R['P_rated_turbine_kW']).reshape(e-k,nI).mean(1)
    return p


def simulate_year(m,tq,U,R,seed,source,year,iref,group):
    c=m.CONFIG; dt=float(tq[1]-tq[0]); dsp=c['dispatch']; interval=float(dsp['interval_s'])
    nI=max(1,int(round(interval/dt))); nb=len(tq)//nI; n=nb*nI
    Pav=power_blocks(m,U,R,nI); del U
    on,Pcmd=dispatch_onoff(Pav,R['P_min_kW'],interval,dsp['min_on_s'],dsp['min_off_s'])
    sb,stop,nxt,censored=segments(on)
    off=((nxt-stop)*interval)[~censored]
    on_s=(stop-sb)*interval
    npad=int(math.ceil(c['replay']['pad_s']/dt)); nW=int(round(c['penalty']['window_s']/dt))
    r0=sb*nI; cand=np.flatnonzero((r0-npad>=0)&(r0+nW+npad<=n))
    vals,counts=np.unique(off.astype(np.int64),return_counts=True)
    days=len(tq)*dt/86400.
    row={'group':group,'source':source,'seed':seed,'year':year,'iref':iref,'days':days,
         'starts':len(sb),'starts_per_day':len(sb)/days,'on_hours':float(on.sum()*interval/3600.),
         'completed_off_intervals':len(off),'censored_off_intervals':int(censored.sum()),
         'median_off_s':float(np.median(off)) if len(off) else None,
         'short_off_count':int((off<=900.).sum()),'fraction_off_le_900s':float(np.mean(off<=900.)) if len(off) else None,
         'median_on_s':float(np.median(on_s)) if len(on_s) else None,
         'wind_energy_kWh':float(Pav.sum()*interval/3600.),
         'grid_import_kWh':float(np.sum((R['P_min_kW']-Pcmd)[on & (Pcmd<R['P_min_kW'])])*interval/3600.),
         'eligible_start_windows':len(cand),'off_hist':[[int(v),int(k)] for v,k in zip(vals,counts)]}
    return row,cand


def rng_for(seed,name): return np.random.default_rng(seed*7919+sum(map(ord,name)))


def worker_init(root,src,R):
    G.update(m=import_s15(Path(root)),src=src,R=R)


def simulate_job(job):
    """A seed/source job. DWD alternatives share reference OU draws within each year.

    The reference branch consumes S15's sampled-window RNG draws before the next year.
    Alternatives use a clone of the reference pre-wind state, not their own propagated state.
    Thus common random numbers are preserved across intensity levels for both years.
    """
    source,seed,levels,group=job
    m,src,R=G['m'],G['src'],G['R']; c=m.CONFIG
    rng=rng_for(seed,group); out=[]; t0p,t1p=m._period_s()
    for y in (2024,2025):
        a=max(int(pd.Timestamp(f'{y}-01-01',tz='UTC').timestamp()),t0p)
        b=min(int(pd.Timestamp(f'{y+1}-01-01',tz='UTC').timestamp()),t1p)
        tq=np.arange(a,b,c['downscale']['dt_s'],dtype=float)
        state=copy.deepcopy(rng.bit_generator.state)
        primary=0.0 if group=='DWD_NO_SUB10MIN_TURBULENCE' else REFERENCE
        U,_=m.wind_series(tq,src[source],{'iec_iref':primary},rng)
        row,cand=simulate_year(m,tq,U,R,seed,source,y,primary,group); del U
        out.append(row)
        # CRITICAL: S15 run_scenario3() uses this same RNG for sampled starts.
        if len(cand):
            rng.choice(cand,min(c['scenario']['twin_sample_starts_per_year'],len(cand)),replace=False)
        for level in levels:
            if level==primary: continue
            clone=np.random.default_rng(); clone.bit_generator.state=copy.deepcopy(state)
            U,_=m.wind_series(tq,src[source],{'iec_iref':level},clone)
            row,_=simulate_year(m,tq,U,R,seed,source,y,level,'DWD_INTENSITY'); del U
            out.append(row)
        del tq
    return out


def self_test():
    # Independent hand-checkable dispatch sequence; minimum ON=2 blocks, OFF=2 blocks.
    Pav=np.array([10,0,0,10,10,0,0,10,0],float)
    on,_=dispatch_onoff(Pav,5.,60.,120.,120.)
    require(on.tolist()==[False,True,True,False,False,True,True,False,False],'Dispatch self-test failed.')
    sb,stop,nxt,cens=segments(on)
    require(sb.tolist()==[1,5] and stop.tolist()==[3,7] and nxt.tolist()==[5,9] and cens.tolist()==[False,True],'Segment self-test failed.')
    sb,stop,nxt,cens=segments(np.zeros(8,bool)); require(len(sb)==0,'All-off self-test failed.')
    sb,stop,nxt,cens=segments(np.array([False,True,True])); require(stop.tolist()==[3] and cens.tolist()==[True],'End censor self-test failed.')
    # Exact pooled median, even count and uneven year populations.
    require(hist_median([[60,1],[120,2],[180,1]])==120.,'Histogram median self-test failed.')
    # RNG clone must reproduce draws without advancing the primary generator.
    a=rng_for(1,'DWD'); state=copy.deepcopy(a.bit_generator.state)
    b=np.random.default_rng(); b.bit_generator.state=state
    require(np.array_equal(a.standard_normal(20),b.standard_normal(20)),'RNG clone self-test failed.')
    log('Embedded controller/segment/RNG self-tests: PASS')


def hist_median(hist):
    h={}
    for v,n in hist: h[int(v)]=h.get(int(v),0)+int(n)
    N=sum(h.values())
    if not N: return np.nan
    ranks=((N-1)//2,N//2); cumulative=0; found=[]
    for v,n in sorted(h.items()):
        for k in ranks:
            if cumulative<=k<cumulative+n: found.append(v)
        cumulative+=n
    return float(np.mean(found))


def job_key(job):
    source,seed,levels,group=job
    return f'{group}_seed{seed:03d}_'+('-'.join(f'{v:.2f}' for v in levels) or 'reference')


def run_jobs(jobs,out,root,src,R,workers,signature):
    # Resume only if the exact source/input/script fingerprint and job specification match.
    cache=out/'cache'; cache.mkdir(exist_ok=True); results=[]; todo=[]
    for job in jobs:
        path=cache/(job_key(job)+'.json')
        if path.exists():
            j=json.loads(path.read_text(encoding='utf-8'))
            rows=j.get('rows',[])
            require(j.get('signature')==signature and j.get('job')==strict_json(job) and j.get('rows_sha256')==sha_bytes(json.dumps(rows,sort_keys=True).encode()),f'Invalid cache {path}; remove this cache file only and rerun.')
            results.extend(rows)
        else: todo.append(job)
    log(f'Jobs: {len(jobs)}, cached: {len(jobs)-len(todo)}, new: {len(todo)}')
    def save(job,rows):
        atomic_json(cache/(job_key(job)+'.json'),{'signature':signature,'job':job,'rows':rows,'rows_sha256':sha_bytes(json.dumps(strict_json(rows),sort_keys=True).encode())})
        results.extend(rows); log(f'Completed {job_key(job)}')
    if workers==1 or len(todo)<=1:
        worker_init(root,src,R)
        for job in todo: save(job,simulate_job(job))
    elif todo:
        with ProcessPoolExecutor(max_workers=min(workers,len(todo)),initializer=worker_init,initargs=(str(root),src,R)) as pool:
            fut={pool.submit(simulate_job,j):j for j in todo}
            for f in as_completed(fut): save(fut[f],f.result())
    return results


def compare_baseline(rows,archive,receipt):
    audit=[]
    for r in rows:
        a=archive[(archive.group==r['group'])&(archive.seed==r['seed'])&(archive.year==r['year'])]
        require(len(a)==1,f'Missing archived baseline {r["group"]}/{r["seed"]}/{r["year"]}')
        a=a.iloc[0]
        for key,tol in [('starts',0),('days',0),('on_hours',1e-8),('median_off_s',1e-8),('fraction_off_le_900s',1e-12),('wind_energy_kWh',1e-6),('grid_import_kWh',1e-6)]:
            if key not in a.index: continue
            observed=np.nan if r[key] is None else float(r[key]); expected=float(a[key])
            passed=bool(np.isclose(observed,expected,rtol=0,atol=tol,equal_nan=True))
            audit.append({'group':r['group'],'seed':r['seed'],'year':r['year'],'metric':key,'archived':expected,'recomputed':observed,'absolute_tolerance':tol,'pass':passed})
    # Independently verify aggregate starts/day against the JSON receipt.
    ref={x['group']:x['starts_per_day'] for x in receipt['verdict']['per_start_law_all_runs']}
    for g in (*SOURCES,'DWD_NO_SUB10MIN_TURBULENCE'):
        rr=[r for r in rows if r['group']==g]
        obs=sum(r['starts'] for r in rr)/sum(r['days'] for r in rr)
        audit.append({'group':g,'seed':'pooled','year':'2024-2025','metric':'starts_per_day','archived':ref[g],'recomputed':obs,'absolute_tolerance':1e-12,'pass':bool(np.isclose(obs,ref[g],rtol=0,atol=1e-12))})
    return pd.DataFrame(audit)


def pool_rows(rows):
    groups={}
    for r in rows: groups.setdefault((r['group'],r['source'],r['seed'],r['iref']),[]).append(r)
    result=[]
    for (group,src,seed,ir),rr in sorted(groups.items()):
        require(sorted(r['year'] for r in rr)==[2024,2025],f'Incomplete years: {group}/{seed}/{ir}')
        days=sum(r['days'] for r in rr); n=sum(r['starts'] for r in rr); off=sum(r['completed_off_intervals'] for r in rr)
        hist=[pair for r in rr for pair in r['off_hist']]
        require(days==731 and sum(k for v,k in hist)==off,'Pooled denominator check failed.')
        result.append({'group':group,'source':src,'seed':seed,'iref':ir,'days':days,'starts':n,'starts_per_day':n/days,
                       'completed_off_intervals':off,'short_off_count':sum(r['short_off_count'] for r in rr),
                       'fraction_off_le_900s':sum(r['short_off_count'] for r in rr)/off if off else np.nan,
                       'median_off_s':hist_median(hist),'on_hours':sum(r['on_hours'] for r in rr),
                       'wind_energy_kWh':sum(r['wind_energy_kWh'] for r in rr),'grid_import_kWh':sum(r['grid_import_kWh'] for r in rr)})
    return pd.DataFrame(result)


def stats(x):
    x=np.asarray(x,float); x=x[np.isfinite(x)]; n=len(x)
    if not n: return {k:np.nan for k in ('n','mean','sd','min','max','range','cv_pct','ci95_mean_low','ci95_mean_high','mc_half_width')}
    mu=float(x.mean()); sd=float(x.std(ddof=1)) if n>1 else np.nan
    hw=float(student_t.ppf(.975,n-1)*sd/np.sqrt(n)) if n>1 else np.nan
    return {'n':n,'mean':mu,'sd':sd,'min':float(x.min()),'max':float(x.max()),'range':float(np.ptp(x)),
            'cv_pct':100*sd/abs(mu) if mu else np.nan,'ci95_mean_low':mu-hw,'ci95_mean_high':mu+hw,'mc_half_width':hw}


def summaries(pooled,n_seeds,n_int):
    base=pooled[pooled.group.isin(SOURCES)].copy()
    require(len(base)==3*n_seeds and not base.duplicated(['source','seed']).any(),'Primary seed matrix incomplete.')
    sm=[]; conv=[]; precision=[]
    metrics=('starts_per_day','fraction_off_le_900s','median_off_s')
    for source in SOURCES:
        b=base[base.source==source].sort_values('seed')
        for name,sub in [('original_3',b[b.seed<=3]),('extended',b)]:
            for metric in metrics: sm.append({'source':source,'sample':name,'metric':metric,**stats(sub[metric])})
        for n in range(2,len(b)+1): conv.append({'source':source,'seeds':n,**stats(b.starts_per_day.iloc[:n])})
        final=stats(b.starts_per_day); prior_n=max(3,len(b)-10); shift=abs(final['mean']-float(b.starts_per_day.iloc[:prior_n].mean()))
        precision.append({'source':source,'seeds':len(b),'prior_prefix_n':prior_n,'prefix_mean_shift':shift,
                          'mc_half_width':final['mc_half_width'],'target_half_width':MC_HALF_WIDTH_TARGET,
                          'target_shift':MC_PREFIX_SHIFT_TARGET,'precision_target_met':bool(final['mc_half_width']<=MC_HALF_WIDTH_TARGET and shift<=MC_PREFIX_SHIFT_TARGET)})
    ref=base[(base.source=='DWD')&(base.seed<=n_int)].copy()
    alt=pooled[pooled.group=='DWD_INTENSITY'].copy(); det=pooled[pooled.group=='DWD_NO_SUB10MIN_TURBULENCE'].copy()
    require(len(det)==1,'Deterministic no-turbulence run missing.')
    # One deterministic case, not 30 independent random realisations.
    table=[]; paired=[]
    for ir in IREFS:
        b=det if ir==0 else ref if ir==REFERENCE else alt[alt.iref==ir]
        require(len(b)==(1 if ir==0 else n_int),f'Intensity matrix incomplete at {ir}')
        for metric in metrics:
            table.append({'iref':ir,'metric':metric,'deterministic':ir==0,**stats(b[metric])})
        if ir==0:
            bb=ref.copy()
            for metric in metrics: bb[metric+'_alt']=float(det.iloc[0][metric])
        else: bb=ref.merge(b[['seed',*metrics]],on='seed',suffixes=('','_alt'),validate='one_to_one')
        for _,r in bb.iterrows():
            paired.append({'iref':ir,'seed':int(r.seed),**{f'delta_{metric}':float(r[metric+'_alt']-r[metric]) for metric in metrics}})
    pairs=pd.DataFrame(paired)
    ps=[]
    for ir,b in pairs.groupby('iref'):
        for metric in metrics: ps.append({'iref':ir,'metric':metric,'contrast':'intensity minus 0.14',**stats(b[f'delta_{metric}'])})
    return base,pd.DataFrame(sm),pd.DataFrame(conv),pd.DataFrame(precision),pd.DataFrame(table),pairs,pd.DataFrame(ps)


def figures(out,base,conv,intensity,pooled,n_int,dpi):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.labelsize':11,
                         'axes.titlesize':11,'xtick.labelsize':9,'ytick.labelsize':9,
                         'axes.spines.top':False,'axes.spines.right':False,'savefig.facecolor':'white'})
    def save(fig,name):
        fig.tight_layout()
        fig.savefig(out/(name+'.png'),dpi=dpi,bbox_inches='tight')
        fig.savefig(out/(name+'.tiff'),dpi=dpi,bbox_inches='tight',pil_kwargs={'compression':'tiff_lzw'})
        plt.close(fig)
    labels=['NASA POWER','DWD measured','NASA mapped']
    fig,axs=plt.subplots(1,3,figsize=(10.4,3.35))
    for ax,s,lab in zip(axs,SOURCES,labels):
        b=base[base.source==s].sort_values('seed'); x=b.starts_per_day.to_numpy(); z=stats(x)
        # Show individual seed points in seed order; horizontal line is mean, band is +/- sample SD.
        ax.axhspan(z['mean']-z['sd'],z['mean']+z['sd'],color=COLORS[s],alpha=.12,label='Mean ± SD')
        ax.axhline(z['mean'],color=COLORS[s],lw=1.2)
        ax.scatter(b.seed,x,s=17,color=COLORS[s],alpha=.82,label='Extended seeds')
        a=b[b.seed<=3]; ax.scatter(a.seed,a.starts_per_day,s=35,facecolor='white',edgecolor='black',linewidth=.9,zorder=4,label='Original seeds')
        ax.set(title=lab,xlabel='Random seed',ylabel='Starts/day'); ax.grid(axis='y',alpha=.18)
        ax.ticklabel_format(axis='y',style='plain',useOffset=False)
    axs[0].legend(loc='best',fontsize=7,frameon=False)
    save(fig,'FIG_S15A_01_SEED_SPREAD')
    fig,axs=plt.subplots(1,3,figsize=(10.4,3.35))
    for ax,s,lab in zip(axs,SOURCES,labels):
        b=conv[conv.source==s]; x=b.seeds.to_numpy(float); mu=b['mean'].to_numpy(float)
        lo=b.ci95_mean_low.to_numpy(float); hi=b.ci95_mean_high.to_numpy(float)
        ax.fill_between(x,lo,hi,color=COLORS[s],alpha=.17,label='95% CI of mean')
        ax.plot(x,mu,color=COLORS[s],lw=1.7,label='Cumulative mean')
        ax.axhline(mu[-1],color='0.4',ls=':',lw=.9,label='Final mean')
        ax.axvline(3,color='0.6',ls='--',lw=.9)
        ax.set(title=lab,xlabel='Number of seeds',ylabel='Starts/day'); ax.grid(axis='y',alpha=.18)
        ax.ticklabel_format(axis='y',style='plain',useOffset=False)
    axs[0].legend(loc='best',fontsize=7,frameon=False)
    save(fig,'FIG_S15A_02_MONTE_CARLO_CONVERGENCE')
    fig,axs=plt.subplots(1,2,figsize=(8.0,3.5))
    ref=base[(base.source=='DWD')&(base.seed<=n_int)]
    alt=pooled[pooled.group=='DWD_INTENSITY']
    for ax,metric,label,mul in [(axs[0],'starts_per_day','Starts/day',1.),(axs[1],'fraction_off_le_900s','Completed off intervals ≤ 15 min (%)',100.)]:
        t=intensity[intensity.metric==metric].sort_values('iref'); x=t.iref.to_numpy(float); y=t['mean'].to_numpy(float)*mul
        for seed in range(1,n_int+1):
            by={REFERENCE:float(ref[ref.seed==seed].iloc[0][metric])*mul}
            by.update({float(r.iref):float(r[metric])*mul for _,r in alt[alt.seed==seed].iterrows()})
            ax.plot(sorted(by),[by[k] for k in sorted(by)],color='0.72',alpha=.28,lw=.7)
        yerr=t.sd.to_numpy(float)*mul; yerr[0]=0.
        ax.errorbar(x,y,yerr=yerr,fmt='o-',color=COLORS['DWD'],capsize=3,lw=1.5,label='Mean ± SD')
        ax.scatter([0],[y[0]],marker='s',s=35,color='0.25',zorder=4,label='Deterministic case')
        ax.axvline(REFERENCE,color='0.45',ls='--',lw=1,label='S15 reference')
        ax.set(xlabel='Reference turbulence intensity, $I_{ref}$',ylabel=label,xticks=list(IREFS)); ax.grid(axis='y',alpha=.18)
    axs[0].legend(fontsize=8,frameon=False)
    save(fig,'FIG_S15A_03_DWD_INTENSITY_SENSITIVITY')


def write_report(out,summary,precision,intensity,paired,n_seeds,n_int,prov,seconds):
    def f(x,nd=4): return 'NA' if not np.isfinite(float(x)) else f'{float(x):.{nd}f}'
    L=['# S15A — turbulence seed robustness','',
       '**Scope:** wind and ON/OFF controller only; frozen S15 model and results unchanged. No DNN training or hydrogen/energy conversion analysis.',
       '',f'Original annual baseline parity: PASS. Primary seeds: {n_seeds} per source. DWD paired nonzero-intensity seeds: {n_int} per level.',
       '', '## Starts/day: original versus extended ensemble','',
       '| Source | Ensemble | n | Mean | SD | Min | Max | CV (%) | 95% CI of mean |', '|---|---|---:|---:|---:|---:|---:|---:|---|']
    for _,r in summary[summary.metric=='starts_per_day'].iterrows():
        L.append(f"| {r.source} | {r['sample']} | {int(r.n)} | {f(r['mean'])} | {f(r.sd)} | {f(r['min'])} | {f(r['max'])} | {f(r.cv_pct)} | [{f(r.ci95_mean_low)}, {f(r.ci95_mean_high)}] |")
    L+=['','## Monte Carlo numerical precision','', '| Source | Seeds | Prior prefix | Mean shift | 95% half-width | Proposed target met |','|---|---:|---:|---:|---:|---|']
    for _,r in precision.iterrows():
        L.append(f'| {r.source} | {int(r.seeds)} | {int(r.prior_prefix_n)} | {f(r.prefix_mean_shift)} | {f(r.mc_half_width)} | {bool(r.precision_target_met)} |')
    L+=['','Targets (proposed for this supplementary analysis): 95% Monte Carlo half-width ≤ 0.10 starts/day and absolute cumulative-mean shift ≤ 0.10 starts/day relative to the preceding ten-seed prefix (or the first three if fewer). These are numerical precision targets, not proof of physical validity.', '',
        '## Matched DWD turbulence intensity experiment','', '| I_ref | Independent realisations | Mean starts/day | SD | Mean short-off share (%) |','|---:|---:|---:|---:|---:|']
    for ir in IREFS:
        r=intensity[(intensity.iref==ir)&(intensity.metric=='starts_per_day')].iloc[0]
        q=intensity[(intensity.iref==ir)&(intensity.metric=='fraction_off_le_900s')].iloc[0]
        L.append(f"| {ir:.2f} | {int(r.n)} | {f(r['mean'])} | {f(r.sd)} | {f(100*q['mean'],2)} |")
    L+=['','## Interpretation boundaries','',
        '- Each independent replicate is a seed across the full 731-day period. The two years are not treated as independent seed samples.','- Sample SD and min–max quantify observed seed-to-seed spread. The Student-t interval estimates the conditional Monte Carlo mean; it is not a prediction interval or weather/climate uncertainty interval.',
        '- NASA and NASA_QM change both the AR(1) downscaling and OU turbulence when the seed changes. DWD changes the OU component only.','- Intensity levels are paired within DWD using the identical reference RNG state at each year start. Alternative states do not feed back into the next reference year. The zero-intensity result is deterministic and reported once, without artificial zero-variance replication.',
        '- The off-duration share is computed over completed, non-censored intervals; a stop exactly 900 s is included. Annual boundary reset/censoring matches S15.','- Alternative intensities are illustrative assumptions, not local measurements. Seed convergence cannot validate turbulence against high-frequency observations.','- No new hydrogen savings, losses, SEC or stack-energy claims are made. Those require the full frozen unified twin and cannot be inferred from start counts alone.',
        '',f'Runtime: {seconds:.1f} s (including any resumed jobs).',f"Frozen wind manifest SHA-256: `{prov['wind_manifest_sha256']}`.",'']
    (out/'S15A_REPORT.md').write_text('\n'.join(L),encoding='utf-8')


def main():
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parent,help='Existing S15 GitHub clone root')
    ap.add_argument('--workers',type=int,default=4,help='Independent process workers; use 1 if memory constrained')
    ap.add_argument('--seeds',type=int,default=30,help='Primary seeds 1..N, N >= 3')
    ap.add_argument('--intensity-seeds',type=int,default=None,help='DWD paired seeds 1..N; default equals --seeds')
    ap.add_argument('--dpi',type=int,default=600)
    ap.add_argument('--force-unlock',action='store_true',help='Only use after confirming no other S15A process is active')
    ap.add_argument('--self-test',action='store_true',help='Run synthetic checks only (also automatically run in production)')
    args=ap.parse_args(); self_test()
    if args.self_test: return 0
    n=args.seeds; ni=n if args.intensity_seeds is None else args.intensity_seeds
    require(3<=ni<=n and 3<=n<=1000,'Require 3 <= intensity-seeds <= seeds <= 1000.')
    require(1<=args.workers<=64 and 150<=args.dpi<=1200,'Invalid workers or DPI.')
    root=args.root.resolve(); start=time.perf_counter()
    log(f'Frozen S15 repository: {root}')
    m,src,R,archive,receipt,prov=load_inputs(root)
    import scipy
    env={'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'scipy':scipy.__version__,'platform':platform.platform()}
    for k in ('numpy','pandas','scipy'):
        if str(receipt.get(k))!=str(env[k]): log(f'NOTE: {k} version differs from frozen receipt ({receipt.get(k)} vs {env[k]}); annual parity remains mandatory.')
    script_sha=sha_file(Path(__file__).resolve())
    signature=sha_bytes(json.dumps({'version':VERSION,'script':script_sha,'inputs':prov,'env':env,'seeds':n,'intensity_seeds':ni,'intensities':IREFS},sort_keys=True).encode())
    out=root/'S15A_TURBULENCE_ROBUSTNESS'/f'RUN_{signature[:12]}'
    out.mkdir(parents=True,exist_ok=True)
    log(f'Output: {out}')
    with m.RunLock(out/'ACTIVE_RUN.lock',args.force_unlock):
        atomic_json(out/'S15A_STATUS.json',{'status':'RUNNING','signature':signature})
        try:
            # Phase A: no new seed analysis until all 20 original annual rows match.
            log('[1/4] Frozen S15 annual baseline parity (9 primary + 1 deterministic case)')
            jobs=[(s,k,(),s) for s in SOURCES for k in (1,2,3)]
            jobs.append(('DWD',1,(),'DWD_NO_SUB10MIN_TURBULENCE'))
            base_rows=run_jobs(jobs,out,root,src,R,args.workers,signature)
            require(len(base_rows)==20,'Original S15 annual baseline matrix incomplete.')
            audit=compare_baseline(base_rows,archive,receipt); atomic_csv(out/'T01_BASELINE_PARITY.csv',audit)
            require(bool(audit['pass'].all()),'S15 baseline parity FAILED. Inspect T01_BASELINE_PARITY.csv. No extended runs launched.')
            log(f'BASELINE PARITY: PASS ({len(audit)} checks)')
            # Phase B/C: primary extensions and matched DWD intensity experiments.
            log('[2/4] Extended primary seeds and matched DWD intensity cases')
            extra_levels=tuple(x for x in IREFS if x not in (0.,REFERENCE))
            jobs=[]
            for s in SOURCES:
                for k in range(1,n+1):
                    levels=extra_levels if s=='DWD' and k<=ni else ()
                    if k>3 or levels: jobs.append((s,k,levels,s))
            ext=run_jobs(jobs,out,root,src,R,args.workers,signature)
            keys=lambda r:(r['group'],r['seed'],r['year'],r['iref'])
            merged={keys(r):r for r in base_rows}
            for r in ext:
                key=keys(r)
                if key in merged:
                    require(strict_json(r)==strict_json(merged[key]),f'Paired DWD reference changed: {key}')
                else: merged[key]=r
            rows=sorted(merged.values(),key=keys)
            require(len(rows)==2*(3*n+1+4*ni),'Full annual case matrix incomplete.')
            log('[3/4] Pool two years, compute seed statistics and paired effects')
            pooled=pool_rows(rows)
            annual=pd.DataFrame([{k:v for k,v in r.items() if k!='off_hist'} for r in rows])
            base,summary,conv,precision,intensity,pairs,paired=summaries(pooled,n,ni)
            files={'T02_SEED_YEAR_RESULTS.csv':annual,'T03_SEED_POOLED_RESULTS.csv':pooled,
                   'T04_PRIMARY_SEED_STATISTICS.csv':summary,'T05_MONTE_CARLO_CONVERGENCE.csv':conv,
                   'T06_MONTE_CARLO_PRECISION.csv':precision,'T07_DWD_INTENSITY_STATISTICS.csv':intensity,
                   'T08_DWD_PAIRED_SEED_EFFECTS.csv':pairs,'T09_DWD_PAIRED_EFFECT_STATISTICS.csv':paired}
            for name,df in files.items(): atomic_csv(out/name,df)
            # Keep underlying exact off-duration distributions for reproducibility.
            atomic_json(out/'OFF_DURATION_HISTOGRAMS.json',[{**{k:r[k] for k in ('group','source','seed','year','iref')},'off_hist':r['off_hist']} for r in rows])
            log('[4/4] Publication figures, report, provenance and compact review ZIP')
            figures(out,base,conv,intensity,pooled,ni,args.dpi)
            elapsed=time.perf_counter()-start
            write_report(out,summary,precision,intensity,paired,n,ni,prov,elapsed)
            artifacts=sorted(p for p in out.iterdir() if p.is_file() and (p.name.startswith(('T0','FIG_','OFF_')) or p.name=='S15A_REPORT.md'))
            receipt_a={'status':'PASS','version':VERSION,'created_utc':datetime.now(timezone.utc).isoformat(),
                       'script_sha256':script_sha,'signature':signature,'source_provenance':prov,'environment':env,
                       'baseline_checks':len(audit),'baseline_pass':True,'primary_seeds':list(range(1,n+1)),
                       'paired_intensity_seeds':list(range(1,ni+1)),'intensities':IREFS,'annual_rows':len(rows),
                       'precision_target_met_all':bool(precision.precision_target_met.all()),'precision':precision.to_dict('records'),
                       'runtime_s':elapsed,'scope':'Wind/dispatch only; no new hydrogen results; no S15 modifications.',
                       'files':{p.name:sha_file(p) for p in artifacts}}
            atomic_json(out/'S15A_RECEIPT.json',receipt_a)
            z=out/'S15A_TURBULENCE_ROBUSTNESS_REVIEW.zip'; tmp=z.with_suffix('.zip.tmp')
            with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zz:
                for p in artifacts+[out/'S15A_RECEIPT.json']: zz.write(p,p.name)
                zz.write(Path(__file__).resolve(),Path(__file__).name)
            with zipfile.ZipFile(tmp) as zz: require(zz.testzip() is None,'Review ZIP integrity check failed.')
            os.replace(tmp,z)
            atomic_json(out/'S15A_STATUS.json',{'status':'PASS','signature':signature,'review_zip_sha256':sha_file(z),'precision_target_met_all':receipt_a['precision_target_met_all']})
            print('\n'+summary[summary.metric=='starts_per_day'][['source','sample','n','mean','sd','min','max','cv_pct']].to_string(index=False))
            log('S15A STATUS: PASS; Monte Carlo precision: '+('TARGETS MET' if receipt_a['precision_target_met_all'] else 'TARGET NOT MET — report uncertainty / consider additional seeds'))
            log(f'REVIEW ZIP: {z} ({z.stat().st_size/1024**2:.2f} MiB)')
        except BaseException as exc:
            atomic_json(out/'S15A_STATUS.json',{'status':'FAILED_OR_INTERRUPTED','signature':signature,'error':str(exc)})
            raise
    return 0


if __name__=='__main__':
    try: sys.exit(main())
    except KeyboardInterrupt: print('\nInterrupted. Completed jobs are cached. Rerun the same command.'); sys.exit(130)
    except Exception: traceback.print_exc(); sys.exit(1)
