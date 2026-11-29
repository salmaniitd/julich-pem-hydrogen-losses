#!/usr/bin/env python3
"""S15B-G2 v1.0 | Offline conditional reconstruction, not prospective control.
One command from D:\\JULICH_REPRO_TEST (existing helsinki_hres environment):
    python JULICH3_S15B_G2_GUERRERO_VS_G5.py --root .
This orchestrator imports the SHA-pinned S15 and verified G1 V1.1 source files
read-only; neither script's main() is called. No wind, voltage or S15A rerun.
Default: R1 native strict history; --lenient-history adds an independent R2
retraining sensitivity. All files written under S15B_G2_GUERRERO_VS_G5.
Never use these results as a claim of real-time or causal superiority.
"""
from __future__ import annotations
import os
os.environ.pop('KMP_DUPLICATE_LIB_OK', None)
for _k,_v in {'MKL_THREADING_LAYER':'SEQUENTIAL','MKL_NUM_THREADS':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','CUBLAS_WORKSPACE_CONFIG':':4096:8'}.items():
    os.environ.setdefault(_k,_v)
import argparse, hashlib, importlib.util, json, math, sys, time, zipfile, platform, traceback
from pathlib import Path
sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

VERSION='1.0.0'
S15_NAME='JULICH3_S15_UNIFIED_DIGITAL_TWIN.py'
G1_NAME='JULICH3_S15B_GUERRERO_REPRODUCTION_V1_1.py'
G1_RUN='S15B_GUERRERO_REPRODUCTION_V1_1/RUN_71944c002a12'
OUT='S15B_G2_GUERRERO_VS_G5'
ZIP='S15B_G2_GUERRERO_VS_G5_REVIEW.zip'
# Verified against GitHub main (S15 source blob 1794fc8) and the uploaded G1 V1.1 review ZIP.
PINS={S15_NAME:'05aa7255b122a2b6fdc8ae05b9bda77db8c96e44ed55f688d46ebcdb886c1911',
      G1_NAME:'7553dbaa0d8ea7e5a59d52f70f192b6c0c4c2f6dc46ae4a31669544f2d721bc7',
      'results/unified_twin/S15_RECEIPT.json':'4582258e09e11576e7f0d9d8603a257df9163cdef997e03f3f76a88b0432d8f6',
      'results/unified_twin/LANE_B_DATE_FOLDS.csv':'dfe8f4618ecfa9ee8194b0a03fd54194d4364a352382d14d3551a2330bfddce4',
      'results/unified_twin/T_COUPLED_REPLAY_EVENTS.csv':'df058926cc69864e773d101b3083277bc1a3d8f58946ca0f4c28ac5163190100',
      'results/unified_twin/T_COUPLED_REPLAY_SUMMARY.csv':'a0d3cfddc243cc1984158eed987c38262e5aabf9303cb143b345cf0a71767ae0',
      G1_RUN+'/G1_FROZEN_SPEC_FOR_G2.json':'1b8806d97d01f11e61696c377f36c7de07a4da9400b8ef9b2bf64d367cdc87f4',
      G1_RUN+'/G1_LABELS.json':'5e2b39a93289df98ce6e72ac209eba18fc1a34666f5547a5aa30f3836e6aeeed',
      G1_RUN+'/S15B_G1_V1_1_RECEIPT.json':'d0204a2d51d17e78d96a76ef6b6d1c0995fe8246470c745f21f760f57294a7f6'}
S15_CONFIG='28205fc3619031ef7ace45036365adc159f0ffc774f790bac557e5812d255eb6'
CFG={'window_s':300.,'min_coverage':.6,'native_dt_range_s':[1.9,2.1],'bootstrap':2000,'bootstrap_seed':20261128,
     'g5_r2_tol':.01,'g5_ratio_tol':.005,'g5_event_abs_tol_Nm3':.005,'g5_event_rmse_tol_Nm3':.001,
     'g5_measured_abs_tol_Nm3':.002,'g5_coverage_tol_s':1e-5,'g5_mare_tol':.01,
     'native_cut_s':100.,'dpi':600,'inference_batch':4096}
KEY=['part_id','excel_row']
P2='P2_session_holdout'; P4='P4_leave_year_out'


def require(ok,msg):
    if not bool(ok): raise RuntimeError('STOP: '+msg)
def log(s): print(time.strftime('[%H:%M:%S] ')+str(s),flush=True)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''): h.update(b)
    return h.hexdigest()
def digest(o): return hashlib.sha256(json.dumps(o,sort_keys=True,default=str).encode()).hexdigest()
def clean(o):
    if isinstance(o,dict): return {str(k):clean(v) for k,v in o.items()}
    if isinstance(o,(list,tuple,np.ndarray)): return [clean(v) for v in o]
    if isinstance(o,(np.bool_,bool)): return bool(o)
    if isinstance(o,np.integer): return int(o)
    if isinstance(o,(np.floating,float)): return float(o) if np.isfinite(o) else None
    if isinstance(o,Path): return str(o)
    return o
def js(p,o):
    p=Path(p); t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(clean(o),indent=2,allow_nan=False),encoding='utf-8');os.replace(t,p)
def csv(p,d):
    p=Path(p);t=p.with_suffix(p.suffix+'.tmp');d.to_csv(t,index=False);os.replace(t,p)
def readj(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def module(path,name):
    sp=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(sp);sys.modules[name]=m;sp.loader.exec_module(m);return m
def pin(root,name,expected):
    p=root/name;require(p.is_file(),f'missing {p}');actual=sha(p)
    require(actual==expected,f'SHA mismatch for {name}: {actual}; restore the verified file, do not bypass')
    return actual

def framehash(d,cols):
    # Hash actual ordered input values and index-free row identity, not just configuration.
    return hashlib.sha256(pd.util.hash_pandas_object(d[cols],index=False).to_numpy().tobytes()).hexdigest()

def finite(a): return np.isfinite(np.asarray(a,float))
def metric(y,p,dt):
    y,p,dt=map(lambda x:np.asarray(x,float),(y,p,dt));require(len(y)==len(p)==len(dt),'metric length mismatch')
    require(finite(y).all() and finite(p).all() and finite(dt).all(),'nonfinite scoring population')
    if not len(y): return dict(n=0,rmse=np.nan,mae=np.nan,r2=np.nan,bias=np.nan,integrated_bias_pct=np.nan)
    e=p-y;den=np.sum((y-y.mean())**2);v=np.sum(y*dt)
    return dict(n=len(y),rmse=np.sqrt(np.mean(e**2)),mae=np.mean(abs(e)),r2=1-np.sum(e**2)/den if den>0 else np.nan,
                bias=e.mean(),integrated_bias_pct=100*np.sum(e*dt)/v if abs(v)>1e-12 else np.nan)

def t90(t,p,ref):
    t,p,ref=map(lambda a:np.asarray(a,float),(t,p,ref));m=(p>=.9*ref)&(ref>0)&finite(t)&finite(p)&finite(ref)
    return float(t[m].min()) if m.any() else np.nan

def event_stats(d,model):
    w=d.dt_s.to_numpy()/3600.; y=d.y.to_numpy(); p=d[model].to_numpy(); ref=d.ref_static.to_numpy()
    m=t90(d.t_since_sys_start_s,y,ref);q=t90(d.t_since_sys_start_s,p,ref)
    tm=t90(d.t_since_sys_start_s,y,d.ref_g5_settled);tp=t90(d.t_since_sys_start_s,p,d.ref_g5_settled)
    de=np.sum((y-p)*w);actual=np.sum((ref-y)*w);pred=np.sum((ref-p)*w)
    require(abs((pred-actual)-de)<1e-9,'deficit identity violated')
    native=d.native.to_numpy(bool);fallback=~native
    fm=np.sum((ref[fallback]-y[fallback])*w[fallback]);coverage=np.sum(d.dt_s)/CFG['window_s']
    measured_hit=(d.t_since_sys_start_s.to_numpy()==m)
    return dict(rows=len(d),covered_s=np.sum(d.dt_s),coverage_fraction=coverage,deficit_error_Nm3=de,
                deficit_measured_Nm3=actual,deficit_predicted_Nm3=pred,t90_measured_s=m,t90_pred_s=q,
                t90_error_s=q-m if np.isfinite(q) and np.isfinite(m) else np.nan,
                t90_settled_measured_s=tm,t90_settled_pred_s=tp,
                t90_settled_error_s=tp-tm if np.isfinite(tm) and np.isfinite(tp) else np.nan,
                t90_status=('BOTH_REACHED' if finite([q,m]).all() else 'BOTH_NOT_OBSERVED' if not finite([q,m]).any() else 'PRED_NOT_OBSERVED' if not np.isfinite(q) else 'MEASURED_NOT_OBSERVED'),
                native_fraction=native.mean(),fallback_deficit_Nm3=fm,fallback_deficit_share=fm/actual if abs(actual)>1e-9 else np.nan,
                measured_t90_on_fallback=bool((measured_hit&fallback).any()))

def paired_boot(d,sa,sb,ncol,seed):
    # cluster sufficient statistics. Resample full held-out sessions, preserving within-session dependence.
    q=d.groupby('session')[[sa,sb,ncol]].sum().to_numpy(float);n=len(q)
    if n==0 or q[:,2].sum()==0: return dict(clusters=n,delta=np.nan,p=np.nan,lo95=np.nan,hi95=np.nan,lo975=np.nan,hi975=np.nan)
    def calc(x): return np.sqrt(x[...,1]/x[...,2])-np.sqrt(x[...,0]/x[...,2])
    delta=float(calc(q.sum(axis=0)))
    if n<3: return dict(clusters=n,delta=delta,p=np.nan,lo95=np.nan,hi95=np.nan,lo975=np.nan,hi975=np.nan)
    rng=np.random.default_rng(seed);vals=[]
    for _ in range(CFG['bootstrap']//100):
        pick=rng.integers(0,n,size=(100,n));vals.extend(calc(q[pick].sum(1)))
    b=np.asarray(vals);lo,hi=np.quantile(b,[.025,.975]);l2,h2=np.quantile(b,[.0125,.9875]);
    # Approximate two-sided centred-bootstrap test; plus-one correction. Bonferroni simultaneous intervals are separately reported.
    p=(1+np.sum(abs(b-delta)>=abs(delta)))/(1+len(b))
    return dict(clusters=n,delta=delta,p=p,lo95=lo,hi95=hi,lo975=l2,hi975=h2)

def holm(p):
    p=np.asarray(p,float);out=np.full(len(p),np.nan)
    if not finite(p).all(): return out
    order=np.argsort(p);out[order]=np.minimum(1,np.maximum.accumulate(p[order]*(len(p)-np.arange(len(p)))))
    return out

def mask_windows(g,eligible,history,K,chain,dt_tol,dt_range):
    t=g.elapsed_s.to_numpy(float);dt=np.diff(t);pos=dt[finite(dt)&(dt>0)];med=float(np.median(pos)) if len(pos) else np.nan
    # Fixed 16 samples = 30 s only at approximately 2 s sampling. Do not relabel non-2 s windows as native.
    cadence=np.isfinite(med) and dt_range[0]<=med<=dt_range[1]
    run=chain(history,t,dt_tol)
    # Additional Excel-row adjacency guarantee (V2 dropped blank rows cannot be bridged).
    er=g.excel_row.to_numpy(np.int64);br=np.r_[True,np.diff(er)!=1];idx=np.arange(len(er));rr=idx-np.maximum.accumulate(np.where(br,idx,0))+1
    ends=eligible&(run>=K)&(rr>=K)&cadence
    return ends,run,rr,med,cadence

def selftest():
    require(abs(metric([1,2],[1,2],[2,2])['rmse'])<1e-12,'metric identity')
    require(t90([0,2,4],[0,1,2],[2,2,2])==4,'t90 test')
    require(np.isnan(t90([0,2],[0,0],[1,1])),'censor test')
    require(np.allclose(holm([.02,.03]),[.04,.04]),'Holm test')
    d=pd.DataFrame({'session':['a','b','c'],'a':[1.,1.,1.],'b':[4.,4.,4.],'n':[1,1,1]});b=paired_boot(d,'a','b','n',1)
    require(b['delta']==1 and b['lo95']==1,'paired cluster test')
    q=pd.DataFrame({'dt_s':[2.,2.],'y':[1.,2.],'p':[2.,3.],'ref_static':[3.,3.],'ref_g5_settled':[3.,3.],
                    'native':[True,False],'t_since_sys_start_s':[0.,2.]});e=event_stats(q,'p')
    require(abs(e['deficit_error_Nm3']+4/3600)<1e-12,'deficit sign test')
    log('SELF-TEST PASS: metrics, deficit sign/cancellation, t90, cluster bootstrap, Holm')

def prepare(root,out,s,g,fspec):
    # Verify all release parquet bytes using S15, plus the independent G1 table/report pins.
    paths=g.locate_inputs(root,g.CONFIG);g.verify_pins(paths,g.CONFIG)
    rel,rinfo=s.locate_and_verify(root/'FEKKSS_CLEAN_V2',s.CONFIG['expected_release_config_prefix'])
    sup=g.verify_supplement_reuse(paths,g.CONFIG,root/g.CONFIG['supp_dir_name'])
    require(sup is not None,'verified G1 supplement not found; do not regenerate it here')
    js(out/'SUPPLEMENT_REUSE_VERIFICATION.json',sup['checks'])
    # Rebuild features with original S15 functions, not a modified surrogate or unverified population cache.
    st,sy,rep=s.stack_frame(rel);pop3,_=s.voltage_population(st,'S3')
    G,SE,SP,B,info,samp=s.gas_frame(st,sy);del st,sy
    folds,_=s.lane_b_folds(pop3,np.random.default_rng(s.CONFIG['split_seed']));del pop3
    f=pd.DataFrame([{'protocol':p,'fold':k,'session':str(a),'role':b} for p,k,lab in folds for a,b in lab.items()])
    archived=pd.read_csv(root/'results/unified_twin/LANE_B_DATE_FOLDS.csv',dtype=str)
    sort=['protocol','fold','session','role'];require(f[sort].sort_values(sort).reset_index(drop=True).equals(archived[sort].sort_values(sort).reset_index(drop=True)),'reconstructed S15 splits differ from GitHub archive')
    require(len(f)==6*153 and f.groupby(['protocol','fold']).session.nunique().eq(153).all(),'expected 6 x 153 session assignments')
    csv(out/'LANE_B_DATE_FOLDS.csv',f);js(out/'G2_S15_POPULATION.json',info)
    SPc=s.classify_stop_policy(SP);LINK=s.link_prev_stop(SE,SPc);D=s.start_dataset(G,SE,LINK)
    gpop=s.gas_target_population(G,'h2')[0];require(not gpop.duplicated(KEY).any(),'duplicate S15 gas keys')
    # Native features: use original G1 loader on all parts, not repaired S15 sensor values.
    v2parts=g.load_v2_parts(paths);labels={str(pid):str(pid) for pid in v2parts.part_id}
    camps=g.load_campaigns(paths,g.CONFIG,Path(sup['dir']),labels)
    feat=fspec['s4_columns_in_order'];K=fspec['K']['hybrid'];tol=g.CONFIG['dt_tolerance_frac'];rows=[]
    for pid,cp in camps.items():
        a=cp['a'];d=pd.DataFrame({k:a[k] for k in feat});d['part_id']=pid;d['excel_row']=a['excel_row'];d['elapsed_s']=a['t'];d['session']=str(cp['date']);d['y_raw']=a['yV2'];d['I_raw']=a['Itot']
        x=finite(d[feat]).all(axis=1);y=finite(d.y_raw);cur=finite(d.I_raw)&(d.I_raw>5);eligible=x&y&cur&(d.y_raw>=-.02)
        d['eligible']=eligible
        e,r,rr,med,cad=mask_windows(d,eligible,eligible,K,g.chain_runs,tol,CFG['native_dt_range_s'])
        e2,_,_,_,_=mask_windows(d,eligible,x&y,K,g.chain_runs,tol,CFG['native_dt_range_s'])
        d['R1']=e;d['R2']=e2;d['median_dt']=med;d['cadence_supported']=cad
        # Mutually exclusive first failure categories; non-coverage is not a prediction error.
        d['reason']=np.select([~np.asarray(cur),~np.asarray(y)|(d.y_raw.to_numpy()<-.02),~x,not cad,np.arange(len(d))<K-1,rr<K,r<K],
                              ['current_ineligible','target_ineligible','S4_missing_at_target','non_2s_cadence','file_boundary','row_discontinuity','history_gap_or_ineligible'],default='native')
        # Separate history causes when current/target valid but window incomplete.
        for name,mask in [('S4_missing_history',~x),('target_ineligible_history',~np.asarray(y)|(d.y_raw.to_numpy()<-.02)),('current_ineligible_history',~np.asarray(cur))]:
            bad=pd.Series(mask).rolling(K,min_periods=K).sum().fillna(0).to_numpy()>0
            ii=(d.reason=='history_gap_or_ineligible')&bad;d.loc[ii,'reason']=name
        d.loc[d.R1,'reason']='native';rows.append(d)
    raw=pd.concat(rows,ignore_index=True);del camps,rows
    require(not raw.duplicated(KEY).any(),'duplicate Guerrero keys')
    # Exact key join, target parity and session parity. The left S15 population is never silently shrunk.
    common=gpop[KEY+['session','y','qc_valid']].merge(raw[KEY+['session','y_raw','I_raw','R1','R2','reason','eligible']],on=KEY,how='left',validate='one_to_one',suffixes=('','_raw'),indicator=True)
    require(common._merge.eq('both').all(),'S15 gas row not found in raw G1 sidecar')
    require(common.session.astype(str).eq(common.session_raw.astype(str)).all(),'session key mismatch')
    require(np.array_equal(common.y.to_numpy(float),common.y_raw.to_numpy(float)),'H2 target mismatch')
    # PSB extension must use measured total current; no replacement of missing raw current by a G5 repair.
    require(finite(common.I_raw).all(),'nonfinite Guerrero total current on S15 gas population; cannot claim full fallback')
    raw=raw.merge(common[KEY+['qc_valid']].rename(columns={'qc_valid':'common_qc'}),on=KEY,how='left',validate='one_to_one')
    raw['common_qc']=raw.common_qc.eq(True)
    return f,folds,gpop,raw,D,SE,LINK,common

def g5_gate(root,out,s,folds,gpop,D,SE,device,runhash):
    """Original measured-PT event reconstruction (S15 run_fold's exact row intersection).
    Does not invoke pressure/temperature fitting: MEASURED_PT uses measured inputs,
    and fit_pt_fold's test-key set is exactly D's test-key set, with no row drop.
    """
    a=pd.read_csv(root/'results/unified_twin/T_COUPLED_REPLAY_EVENTS.csv');a=a[a.target.eq('h2')]
    summary=pd.read_csv(root/'results/unified_twin/T_COUPLED_REPLAY_SUMMARY.csv');summary=summary[(summary.target=='h2')&(summary.variant=='MEASURED_PT')&(summary.subset==s.PRIMARY_SUBSET)]
    results={};checks=[];event_tables=[]
    for protocol,fold,lab in folds:
        tag=f'{protocol}__{fold}';log('G5 parity '+tag)
        r=gpop.session.map(lab);q=gpop.qc_valid.to_numpy(bool);tr=gpop[(r=='train')&q].iloc[::s.CONFIG['train_stride_gas']];va=gpop[(r=='val')&q].iloc[::s.CONFIG['train_stride_gas']];te=gpop[r=='test'].copy()
        require(s.gate_ok(tr,va,te)[0],'S15 gas coverage gate '+tag)
        s.leakage_check(tr,va,te,tag)
        refs={k:s.fit_gas_reference(tr,'h2',k) for k in ('static','storage')};rs=refs['storage']
        cols=KEY+['session','y']+s.GAS_FEATS['dyn']+[f'D_h2_{rs["index"]}']
        h=digest([runhash,tag,framehash(tr,cols),framehash(va,cols),refs])
        # Own isolated checkpoint namespace. Refit exact G5 on the original S15 stride and folds.
        models=[s.load_or_train_gas(tag+'__h2__G5__seed'+str(seed),out/'G5_CHECKPOINTS',h,'h2',tr,va,refs,seed,device) for seed in s.CONFIG['gas_seeds']]
        te=te[te.qc_valid].copy();require(len(te)>0,'no QC test rows')
        p=np.vstack([m.predict(te) for m in models]);require(finite(p).all(),'nonfinite G5 prediction')
        te['g5']=p.mean(0);te['g5_seed_sd']=p.std(0,ddof=1);te['ref_static']=refs['static']['alpha']*te.ideal_h2_m3h
        steady=tr[tr.steady.astype(bool)];cyc=float(steady.cycle_time_min.median()) if len(steady) else 30.
        te['ref_g5_settled']=np.mean([m.predict(s.counterfactual_frame(te,'h2',rs,cyc)) for m in models],0)
        te['dt_s']=te.file_median_dt_s.where(finite(te.file_median_dt_s),2.)
        require((te.dt_s>0).all(),'nonpositive S15 integration step')
        te['native_s15_start_window']=te.start_window.astype(bool)
        te['start_window']=te.sys_event_id.isin(set(SE.loc[SE.start_window_eligible.astype(bool),'sys_event_id']))&te.t_since_sys_start_s.between(0,300,inclusive='left')
        # Exact S15 MEASURED_PT parity, including original D key restriction and setpoint subset.
        dk=D.loc[D.session.map(lab).eq('test'),KEY+['has_setpoint','has_prev_stop']]
        eligible_ids=set(SE.loc[SE.start_window_eligible.astype(bool),'sys_event_id']);x=te[(te.t_since_sys_start_s<300)&te.sys_event_id.isin(eligible_ids)].merge(dk,on=KEY,how='inner',validate='one_to_one')
        # run_fold actually uses sys_event eligibility + ts < W; gas_frame valid rows imply on-state.
        E=s.window_penalties(x.sys_event_id,x.t_since_sys_start_s.to_numpy(float),x.dt_s.to_numpy(float),x.ref_g5_settled.to_numpy(float),x.y.to_numpy(float),300.,.9).rename(columns={'penalty_Nm3':'meas','t_delivery_s':'t_meas'})
        P=s.window_penalties(x.sys_event_id,x.t_since_sys_start_s.to_numpy(float),x.dt_s.to_numpy(float),x.ref_g5_settled.to_numpy(float),x.g5.to_numpy(float),300.,.9).rename(columns={'penalty_Nm3':'pred','t_delivery_s':'t_pred'})
        E=E.merge(P[['event_id','pred','t_pred']],on='event_id',validate='one_to_one');E['has_setpoint']=E.event_id.map(x.groupby('sys_event_id').has_setpoint.first());E['usable']=E.covered_s/300>=.6
        ar=a[(a.protocol==protocol)&(a.fold==fold)]
        require(set(E.event_id)==set(ar.event_id),'G5 archive event IDs mismatch '+tag)
        j=E.merge(ar[['event_id','penalty_measured_Nm3','penalty_MEASURED_PT_Nm3','covered_s','has_setpoint','usable']],on='event_id',validate='one_to_one',suffixes=('','_arch'))
        require(j.usable.eq(j.usable_arch).all() and j.has_setpoint.eq(j.has_setpoint_arch).all(),'G5 event subset mismatch '+tag)
        dm=j.meas-j.penalty_measured_Nm3;dp=j.pred-j.penalty_MEASURED_PT_Nm3
        require(finite(dm).all() and finite(dp).all(),'nonfinite parity residual')
        v=j[j.usable&j.has_setpoint];require(len(v)>=3,'G5 primary parity event sample too small')
        m=v.meas.to_numpy();p_=v.pred.to_numpy();rr=1-np.sum((p_-m)**2)/np.sum((m-m.mean())**2);ratio=p_.sum()/m.sum();mare=np.median(abs((p_[abs(m)>1e-9]-m[abs(m)>1e-9])/m[abs(m)>1e-9]))
        arsum=summary[(summary.protocol==protocol)&(summary.fold==fold)];require(len(arsum)==1,'missing archived G5 summary '+tag);z=arsum.iloc[0]
        c=dict(protocol=protocol,fold=fold,events=len(v),archived_events=int(z.starts),r2=rr,archived_r2=z.r2,ratio=ratio,archived_ratio=z.total_ratio,mare=mare,archived_mare=z.median_abs_rel_error,measured_max_abs=float(abs(dm).max()),pred_max_abs=float(abs(dp).max()),pred_event_rmse=float(np.sqrt(np.mean(dp**2))),coverage_max_abs=float(abs(j.covered_s-j.covered_s_arch).max()),deriv_window_s=rs['deriv_window_s'],gas_T_mode=rs['gas_T_mode'],alpha=rs['alpha'],V_m3=rs['V_m3'])
        ok=(c['events']==c['archived_events'] and abs(rr-z.r2)<=CFG['g5_r2_tol'] and abs(ratio-z.total_ratio)<=CFG['g5_ratio_tol'] and abs(mare-z.median_abs_rel_error)<=CFG['g5_mare_tol'] and c['measured_max_abs']<=CFG['g5_measured_abs_tol_Nm3'] and c['pred_max_abs']<=CFG['g5_event_abs_tol_Nm3'] and c['pred_event_rmse']<=CFG['g5_event_rmse_tol_Nm3'] and c['coverage_max_abs']<=CFG['g5_coverage_tol_s'])
        c['status']='PASS' if ok else 'FAIL';checks.append(c);csv(out/'G2_G5_REPRODUCTION_GATE.csv',pd.DataFrame(checks));event_tables.append(j.assign(protocol=protocol,fold=fold));csv(out/'G2_G5_EVENT_PARITY.csv',pd.concat(event_tables,ignore_index=True));js(out/'G2_G5_REPRODUCTION_GATE.json',checks)
        require(ok,'G5 parity failed '+tag+'; review G2_G5_REPRODUCTION_GATE.csv; no Guerrero training authorised')
        log(f'G5 parity PASS: {len(v)} starts, R2={rr:.5f}, ratio={ratio:.5f}')
        # Save keyed outputs. Do not keep full G5 frames or models in memory across folds.
        keep=KEY+['session','year','elapsed_s','sys_event_id','t_since_sys_start_s','start_window','j1','j2','y','g5','g5_seed_sd','ref_static','ref_g5_settled','dt_s']
        results[(protocol,fold)]=te[keep].reset_index(drop=True);del models,te,p,x
        js(out/f'G5_REFERENCE_{tag}.json',refs)
    return results,checks

def gu_train(raw,te,lab,variant,g,fspec,device,out,tag,runhash):
    # Fit only on native-complete, common-QC training target rows. Histories may extend outside
    # S15 operating rows within the SAME file, as the original LSTM sees actual startup history.
    # No 100 s cut in G2 training or evaluation; report cut sensitivity on identical predictions.
    r=raw.session.map(lab);train=r.eq('train').to_numpy();test=r.eq('test').to_numpy()
    X=raw[fspec['s4_columns_in_order']].to_numpy(float);I=raw.I_raw.to_numpy(float);y=raw.y_raw.to_numpy(float)
    fit=train&raw.eligible.to_numpy(bool)&raw.common_qc.to_numpy(bool)&raw.cadence_supported.to_numpy(bool)
    require(fit.sum()>256,'insufficient native training rows '+tag);mu=X[fit].mean(0);sd=X[fit].std(0,ddof=1);sd[sd<1e-12]=1.
    beta=g.beta_ls(I[fit],y[fit]);imin=I[fit].min();imax=I[fit].max();require(np.isfinite(beta) and beta>0,'invalid PSB coefficient')
    mask=raw[variant].to_numpy(bool);ends=np.flatnonzero(fit&mask);K=fspec['K']['hybrid'];require(len(ends)>=256,'insufficient LSTM windows')
    # Test rows selected by exact keys, preserving S15 order. Never use G1 full-family trained weights.
    idx=raw[KEY].assign(raw_idx=np.arange(len(raw),dtype=np.int64));q=te[KEY].merge(idx,on=KEY,how='left',validate='one_to_one');require(q.raw_idx.notna().all(),'lost test keys')
    ix=q.raw_idx.to_numpy(np.int64);require(test[ix].all(),'held-out row role mismatch');native=mask[ix];ev=ix[native]
    # Check all training/evaluation window boundaries with explicit part and role arrays.
    part=raw.part_id.to_numpy();sessions=raw.session.to_numpy()
    for k in range(K):
        require((ends>=k).all() and (ev>=k).all(),'negative history index')
        require(train[ends-k].all() and test[ev-k].all(),'window crosses role boundary')
        require(np.array_equal(part[ends-k],part[ends]) and np.array_equal(part[ev-k],part[ev]),'window crosses part')
        require(np.array_equal(sessions[ends-k],sessions[ends]) and np.array_equal(sessions[ev-k],sessions[ev]),'window crosses session')
    fs={'X':((X-mu)/sd).astype(np.float32),'y':y,'I':I,'beta':beta,'I_min':imin,'I_max':imax,'mu':mu,'sd':sd}
    spec=fspec['spec'];C=dict(g.CONFIG);C['infer_batch']=CFG['inference_batch'];fph=g.data_fingerprint(fs,ends)
    preds=[];timings=[]
    for seed in spec['seeds']:
        h=digest([runhash,tag,variant,seed,fph,spec]);job=g.make_job(C,spec,'hybrid',seed,K,h,ends);ck=out/'GUERRERO_CHECKPOINTS'/tag/variant/str(seed)
        t=time.time();p,reused,_=g.run_model_job(job,fs,device,ck,{'test':ev},C);pr=p['test'];require(len(pr)==len(ev) and finite(pr).all(),'invalid Guerrero predictions')
        # Verify learned model uses no future predictors (same model and batch shape). G1 test does more than needed;
        # only future invariance is a hard criterion, not whether arbitrary extreme current-row perturbation changes output.
        if seed==spec['seeds'][0] and len(ev):
            import torch
            net=g.make_net(14,spec['models']['hybrid']['hidden'],spec['dropout']);net.load_state_dict(torch.load(ck/'FINAL.pt',map_location='cpu',weights_only=True)['net']);net.to(device)
            probe=ev[np.linspace(0,len(ev)-1,min(4,len(ev)),dtype=int)]
            x0=np.nan_to_num(fs['X'],nan=0.0);xd=torch.as_tensor(x0,device=device)
            for e in probe:
                e=np.array([e]);p0=g.predict_windows(net,xd,e,K,device,1);x1=x0.copy();x1[e[0]+1:]+=17.;p1=g.predict_windows(net,torch.as_tensor(x1,device=device),e,K,device,1)
                require(np.array_equal(p0,p1),'Guerrero future perturbation failed')
            del net,xd,x0,x1
        preds.append(pr);timings.append({'seed':seed,'seconds':time.time()-t,'cache_reused':reused});log(f'{tag} {variant} seed {seed}: {timings[-1]["seconds"]:.1f}s')
    te=te.copy();te['psb']=beta*I[ix];te['native']=native;te['gu_native']=np.nan;te['gu_native_sd']=np.nan
    if len(ev):
        p=np.vstack(preds);te.loc[native,'gu_native']=p.mean(0);te.loc[native,'gu_native_sd']=p.std(0,ddof=1)
        outside=(I[ev]<imin)|(I[ev]>imax);require(np.allclose(p[:,outside],beta*I[ev][outside],rtol=0,atol=1e-10),'Guerrero guard failed')
    te['gu_full']=te.gu_native.where(te.native,te.psb);te['fallback']=~te.native;te['coverage_reason']=raw.reason.iloc[ix].to_numpy();te.loc[native,'coverage_reason']='native';te['I_raw']=I[ix];te['native_guard_active']=native&(I[ix]>=imin)&(I[ix]<=imax)
    te['variant']=variant
    js(out/f'GUERRERO_FIT_{tag}_{variant}.json',{'fit_rows':int(fit.sum()),'train_windows':len(ends),'test_native_rows':len(ev),'fit_sessions':sorted(set(raw.session[fit])),'beta':beta,'I_min':imin,'I_max':imax,'mu':mu,'sd':sd,'data_hash':fph,'timings':timings,'no_100s_exclusion':True,'training_scope':'common QC target rows; original 2 s cadence; within-file native history'})
    # Counts outside the S15 valid/QC operating population are reported, not scored.
    outside_s15=test & raw.eligible.to_numpy(bool) & ~raw.common_qc.to_numpy(bool)
    js(out/f'GUERRERO_POPULATION_{tag}_{variant}.json',{'raw_native_eligible_test_rows':int((test&raw.eligible.to_numpy(bool)).sum()),'native_eligible_test_rows_outside_S15_QC':int(outside_s15.sum()),'S15_QC_test_rows':len(te),'native_coverage_rows':int(native.sum()),'note':'Outside S15 QC includes nonoperating/invalid or meter-rejected rows; no G5 comparison.'})
    return te

def eval_tables(allrows,SE,LINK):
    rows=[];events=[];coverage=[];covtime=[];pop=[]
    lookup=SE.set_index('sys_event_id');pol=LINK.set_index('event_id').prev_policy_cat.to_dict() if len(LINK) else {}
    for (variant,protocol,fold),d in allrows.groupby(['variant','protocol','fold'],sort=False):
        d=d.copy();d['policy']=d.sys_event_id.map(pol).fillna('NOT_CLASSIFIABLE');d['cold']=d.sys_event_id.map(lookup.cold_start).eq(True)
        E=d[d.start_window.astype(bool)&d.t_since_sys_start_s.between(0,300,inclusive='left')].copy()
        # Full events require >=60% S15 sampled coverage; apply independently of model native coverage.
        durations=E.groupby('sys_event_id').dt_s.sum();valid=durations[durations>=180].index;E['event_usable']=E.sys_event_id.isin(valid)
        pop.append(dict(variant=variant,protocol=protocol,fold=fold,E2_rows=len(d),E0_rows=len(E),E1_rows=int(E.native.sum()),E0_usable_events=len(valid),E0_events=len(durations),E0_native_fraction=E.native.mean(),E2_native_fraction=d.native.mean()))
        for name,sub in [('E1',E[E.native]),('E0_F',E),('FALLBACK_ONLY',E[~E.native]),('E2_NATIVE',d[d.native]),('E2_FULL',d),('E1_AFTER100',E[E.native&(E.elapsed_s>=100)]),('E0_F_AFTER100',E[E.elapsed_s>=100]),('E0_F_FIRST100',E[E.elapsed_s<100])]:
            for model in ['g5','gu_full','psb']:
                rows.append(dict(variant=variant,protocol=protocol,fold=fold,population=name,model=model,**metric(sub.y,sub[model],sub.dt_s)))
        for eid,ev in E.groupby('sys_event_id',sort=False):
            coverage.append(dict(variant=variant,protocol=protocol,fold=fold,event_id=eid,session=ev.session.iloc[0],policy=ev.policy.iloc[0],rows=len(ev),native_rows=int(ev.native.sum()),native_fraction=ev.native.mean(),covered_s=ev.dt_s.sum(),usable=ev.event_usable.iloc[0],native_first_s=ev.loc[ev.native,'t_since_sys_start_s'].min(),**{'reason_'+str(k):int(v) for k,v in ev.coverage_reason.value_counts().items()}))
            if not ev.event_usable.iloc[0]:continue
            for name,sub in [('E0_F',ev),('E1_PARTIAL',ev[ev.native]),('E0_F_AFTER100',ev[ev.elapsed_s>=100])]:
                if not len(sub): continue
                for model in ['g5','gu_full','psb']:
                    events.append(dict(variant=variant,protocol=protocol,fold=fold,event_id=eid,session=ev.session.iloc[0],policy=ev.policy.iloc[0],cold=ev.cold.iloc[0],low_current=bool(((ev.j1+ev.j2)/2).mean()<=.25),population=name,model=model,**event_stats(sub,model)))
        E['bin_s']=(E.t_since_sys_start_s//2*2).astype(int)
        for (policy,b),v in E.groupby(['policy','bin_s']):covtime.append(dict(variant=variant,protocol=protocol,fold=fold,policy=policy,bin_s=b,rows=len(v),native_rows=int(v.native.sum()),native_fraction=v.native.mean()))
    return map(pd.DataFrame,(rows,events,coverage,covtime,pop))

def statistics(allrows,events):
    pair=[];verdict={}
    for variant,d in allrows.groupby('variant'):
        e=events[(events.variant==variant)&(events.population=='E0_F')]
        # Each event must be scored by both models on identical rows.
        a=e.pivot(index=['protocol','fold','session','event_id'],columns='model',values='deficit_error_Nm3').reset_index();require(a[['g5','gu_full']].notna().all().all(),'unpaired events')
        a['a']=a.g5**2;a['b']=a.gu_full**2;a['n']=1
        r=d[d.start_window.astype(bool)&d.t_since_sys_start_s.between(0,300,inclusive='left')&d.native].copy();r['a']=(r.g5-r.y)**2;r['b']=(r.gu_full-r.y)**2;r['n']=1
        for endpoint,dd in [('A_E1_RMSE',r),('B_E0F_DEFICIT_RMSE',a)]:
            scopes=[('P2',dd[dd.protocol==P2]),('P4_POOLED',dd[dd.protocol==P4]),('P4_WITHOUT_2020',dd[(dd.protocol==P4)&(dd.fold!='test_2020')])]+[(k,dd[(dd.protocol==P4)&(dd.fold==k)]) for k in ['test_2018','test_2019','test_2020','test_2021','test_2023']]
            for i,(name,x) in enumerate(scopes):pair.append(dict(variant=variant,endpoint=endpoint,scope=name,n=len(x),**paired_boot(x,'a','b','n',CFG['bootstrap_seed']+i)))
    p=pd.DataFrame(pair);q=p[(p.variant=='R1')&(p.scope=='P4_POOLED')].copy();q['holm_p']=holm(q.p.to_numpy());p['holm_p']=np.nan;p.loc[q.index,'holm_p']=q.holm_p
    for _,z in q.iterrows():
        yy=p[(p.variant=='R1')&(p.endpoint==z.endpoint)&p.scope.str.startswith('test_')];no=p[(p.variant=='R1')&(p.endpoint==z.endpoint)&(p.scope=='P4_WITHOUT_2020')].iloc[0]
        pos=int((yy.delta>0).sum());neg=int((yy.delta<0).sum());sig=np.isfinite(z.holm_p) and z.holm_p<.05
        # Simultaneous conservative 97.5% intervals, not falsely called Holm-adjusted CIs.
        decision='NOT_DEMONSTRATED_DIFFERENT'
        if sig and z.lo975>0 and pos>=4 and no.delta>0:decision='G5_LOWER_ERROR'
        if sig and z.hi975<0 and neg>=4 and no.delta<0:decision='GUERRERO_LOWER_ERROR'
        verdict[z.endpoint]={'decision':decision,'delta_Guerrero_minus_G5':z.delta,'holm_p':z.holm_p,'simultaneous_CI': [z.lo975,z.hi975],'positive_years':pos,'negative_years':neg,'delta_without_2020':no.delta,'scope':'conditional offline reconstruction; unequal temporal information; no equivalence claim'}
    return p,verdict

def pooled_tables(allrows,ev):
    rr=[];ee=[]
    for variant,d in allrows.groupby('variant'):
        for scope,q in [('P2',d[d.protocol==P2]),('P4_POOLED',d[d.protocol==P4]),('P4_WITHOUT_2020',d[(d.protocol==P4)&(d.fold!='test_2020')])]:
            E=q[q.start_window.astype(bool)&q.t_since_sys_start_s.between(0,300,inclusive='left')]
            for pop,x in [('E1',E[E.native]),('E0_F',E),('FALLBACK_ONLY',E[~E.native]),('E2_NATIVE',q[q.native]),('E2_FULL',q),('E1_AFTER100',E[E.native&(E.elapsed_s>=100)]),('E0_F_AFTER100',E[E.elapsed_s>=100]),('E0_F_FIRST100',E[E.elapsed_s<100])]:
                for model in ['g5','gu_full','psb']:
                    rr.append(dict(variant=variant,scope=scope,population=pop,model=model,**metric(x.y,x[model],x.dt_s)))
        e=ev[ev.variant.eq(variant)]
        scopes=[('P2',e[e.protocol==P2]),('P4_POOLED',e[e.protocol==P4]),('P4_WITHOUT_2020',e[(e.protocol==P4)&(e.fold!='test_2020')])]+[(f,e[(e.protocol==P4)&(e.fold==f)]) for f in ['test_2018','test_2019','test_2020','test_2021','test_2023']]
        for scope,x in scopes:
            for (pop,m),z in x.groupby(['population','model']):
                de=z.deficit_error_Nm3;dt=z.t90_error_s.dropna()
                ee.append(dict(variant=variant,scope=scope,population=pop,model=m,events=len(z),sessions=z.session.nunique(),deficit_rmse_Nm3=np.sqrt(np.mean(de**2)),deficit_mae_Nm3=np.mean(abs(de)),deficit_bias_Nm3=de.mean(),t90_pairs=len(dt),t90_mae_s=np.mean(abs(dt)),t90_bias_s=dt.mean(),t90_pred_not_observed=int(z.t90_pred_s.isna().sum()),t90_measured_not_observed=int(z.t90_measured_s.isna().sum())))
    return pd.DataFrame(rr),pd.DataFrame(ee)

def figures(out,rows,events,cov,pair):
    import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'savefig.facecolor':'white'})
    def save(fig,name):
        fig.tight_layout();fig.savefig(out/(name+'.png'),dpi=CFG['dpi']);fig.savefig(out/(name+'.tiff'),dpi=CFG['dpi'],pil_kwargs={'compression':'tiff_lzw'});plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(11,4.2));p=pair[(pair.variant=='R1')&pair.scope.str.startswith('test_')]
    for ax,(endpoint,d) in zip(axs,p.groupby('endpoint',sort=True)):
        x=np.arange(len(d));ax.axhline(0,color='0.4',ls='--');ax.errorbar(x,d.delta,yerr=[np.maximum(0,d.delta-d.lo95),np.maximum(0,d.hi95-d.delta)],fmt='o',capsize=4,color='#2563a0');ax.set_xticks(x,d.scope.str.replace('test_',''));ax.set_ylabel('Guerrero − G5 RMSE');ax.set_title('Start rows (m³/h)' if endpoint.startswith('A') else 'Event deficit (m³)')
    save(fig,'FIG_G2_1_P4_PAIRED_DIFFERENCES')
    fig,ax=plt.subplots(figsize=(7,4));d=cov[cov.protocol==P4]
    for variant,v in d.groupby('variant'):
        z=v.groupby('bin_s')[['native_rows','rows']].sum();ax.plot(z.index,z.native_rows/z.rows,label=variant)
    ax.set(xlabel='Time since system start (s)',ylabel='Native coverage fraction',ylim=(0,1.05));ax.legend();save(fig,'FIG_G2_2_NATIVE_COVERAGE')
    e=events[(events.variant=='R1')&(events.protocol==P4)&(events.population=='E0_F')];w=e.pivot(index=['fold','event_id','policy'],columns='model',values='deficit_error_Nm3').reset_index()
    fig,ax=plt.subplots(figsize=(5.5,5))
    for policy,z in w.groupby('policy'):ax.scatter(z.g5,z.gu_full,s=17,label=policy,alpha=.75)
    if len(w):lo=min(w.g5.min(),w.gu_full.min());hi=max(w.g5.max(),w.gu_full.max());ax.plot([lo,hi],[lo,hi],'k--',lw=.8)
    ax.set(xlabel='G5 deficit error (m³)',ylabel='Guerrero + PSB deficit error (m³)');ax.legend(fontsize=8);save(fig,'FIG_G2_3_EVENT_DEFICIT')
    fig,axs=plt.subplots(2,1,figsize=(8,7));d=rows[(rows.variant=='R1')&(rows.protocol==P4)&rows.start_window.astype(bool)]
    for ax,policy in zip(axs,['VENT','HOLD']):
        c=e[(e.policy==policy)&(e.model=='g5')].sort_values(['covered_s','event_id'],ascending=[False,True]);
        if c.empty:ax.text(.5,.5,'No eligible '+policy+' event',transform=ax.transAxes,ha='center');continue
        z=c.iloc[0];v=d[(d.fold==z.fold)&(d.sys_event_id==z.event_id)].sort_values('t_since_sys_start_s');t=v.t_since_sys_start_s
        ax.plot(t,v.y,label='Measured',color='black');ax.plot(t,v.g5,label='G5');ax.plot(t,v.gu_full,label='Guerrero + PSB',ls='--');ax.scatter(t[~v.native],v.gu_full[~v.native],label='PSB fallback',s=7,color='#c75b12');ax.set_title(policy+' — longest coverage (not selected by error)');ax.set_ylabel('H₂ flow (m³/h)');ax.legend(fontsize=8)
    axs[-1].set_xlabel('Time since start (s)');save(fig,'FIG_G2_4_EXAMPLE_STARTS')

def pack(out,status,extras):
    files=[p for p in sorted(out.iterdir()) if p.is_file() and p.suffix in ('.csv','.json','.md','.png','.gz','.py') and p.name!='G2_RECEIPT.json']
    rec={'status':status,'version':VERSION,'script_sha256':sha(Path(__file__)),'config':CFG,'artifacts':{p.name:sha(p) for p in files},**extras};js(out/'G2_RECEIPT.json',rec)
    tmp=out/(ZIP+'.tmp');zpath=out/ZIP
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files+[out/'G2_RECEIPT.json']:z.write(p,p.name)
    with zipfile.ZipFile(tmp) as z:require(z.testzip() is None,'review ZIP CRC failed')
    os.replace(tmp,zpath);log('REVIEW ZIP: '+str(zpath));return zpath

def main():
    pa=argparse.ArgumentParser(description=__doc__);pa.add_argument('--root',type=Path,default=Path('.'));pa.add_argument('--cpu',action='store_true');pa.add_argument('--lenient-history',action='store_true');pa.add_argument('--self-test',action='store_true');a=pa.parse_args()
    selftest()
    if a.self_test:return
    root=a.root.resolve();t0=time.time();log('Verifying GitHub and G1 pins ...');pins={k:pin(root,k,v) for k,v in PINS.items()}
    s=module(root/S15_NAME,'frozen_s15');g=module(root/G1_NAME,'frozen_guerrero_v11')
    require(s.cfg_hash()==S15_CONFIG,'S15 configuration mismatch');g.env_preflight(a.cpu);g.check_dependencies()
    fspec=readj(root/G1_RUN/'G1_FROZEN_SPEC_FOR_G2.json');lab=readj(root/G1_RUN/'G1_LABELS.json');require(lab['G2_GATE']=='ELIGIBLE_PENDING_INDEPENDENT_REVIEW' and lab['G1_STOCHASTIC']=='CONSISTENT','G1 not verified');require(fspec['spec']==g.CONFIG['spec'],'G1 model specification mismatch');require(fspec['s4_columns_in_order']==g.s4_columns(g.CONFIG,'SYSTEM','VE_MAKEUP'),'G1 feature order mismatch')
    # Independent deterministic window-boundary probe against the imported G1 implementation.
    toy=pd.DataFrame({'elapsed_s':np.arange(40)*2.,'excel_row':np.arange(40)+4});mask=np.ones(40,bool);mask[20]=False
    ends,_,_,_,_=mask_windows(toy,mask,mask,16,g.chain_runs,.25,CFG['native_dt_range_s']);require(np.flatnonzero(ends).tolist()==list(range(15,20))+list(range(36,40)),'history eligibility probe failed')
    toy.loc[20:,'excel_row']+=1;ends,_,_,_,_=mask_windows(toy,np.ones(40,bool),np.ones(40,bool),16,g.chain_runs,.25,CFG['native_dt_range_s']);require(np.flatnonzero(ends).tolist()==list(range(15,20))+list(range(35,40)),'Excel gap probe failed')
    import torch
    torch.set_num_threads(1);device=torch.device('cpu' if a.cpu or not torch.cuda.is_available() else 'cuda');require(a.cpu or device.type=='cuda','CUDA unavailable; fix environment or intentionally use --cpu')
    if device.type=='cuda':torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False
    env={'python':sys.version,'numpy':np.__version__,'pandas':pd.__version__,'torch':torch.__version__,'cuda':torch.version.cuda,'device':str(device),'gpu':torch.cuda.get_device_name(0) if device.type=='cuda' else None}
    runhash=digest([VERSION,sha(Path(__file__)),pins,CFG,env,a.lenient_history]);out=root/OUT/('RUN_'+runhash[:12]);out.mkdir(parents=True,exist_ok=True)
    with g.RunLock(out/'ACTIVE_RUN.lock',False):
        snap=g.protected_snapshot(root,[OUT]);js(out/'G2_INPUT_PINS.json',pins);js(out/'ENVIRONMENT.json',env);js(out/'G2_CONFIG.json',{'config':CFG,'run_hash':runhash,'lenient_history':a.lenient_history,'G1_spec':fspec});(out/'SCRIPT_COPY.py').write_bytes(Path(__file__).read_bytes())
        try:
            log('[1/5] Prepare original S15 features, native Guerrero inputs and exact folds');f,folds,gpop,raw,D,SE,LINK,common=prepare(root,out,s,g,fspec)
            log('[2/5] Reproduce all six S15 G5 measured-PT folds before Guerrero training');G5,parity=g5_gate(root,out,s,folds,gpop,D,SE,device,runhash);del gpop,D,common
            log('[3/5] Train Guerrero on frozen S15 training sessions');allrows=[];variants=['R1']+(['R2'] if a.lenient_history else [])
            for protocol,fold,roles in folds:
                tag=protocol+'__'+fold
                for variant in variants:
                    te=gu_train(raw,G5[(protocol,fold)],roles,variant,g,fspec,device,out,tag,runhash);te['protocol']=protocol;te['fold']=fold;allrows.append(te)
            allrows=pd.concat(allrows,ignore_index=True);del raw,G5
            log('[4/5] Matched-row metrics, event integrals, coverage and paired session-cluster uncertainty');rm,ev,ce,ct,pop=eval_tables(allrows,SE,LINK);pair,verdict=statistics(allrows,ev);pr,pe=pooled_tables(allrows,ev);csv(out/'G2_POOLED_ROW_METRICS.csv',pr);csv(out/'G2_EVENT_SUMMARY.csv',pe)
            for name,df in [('G2_ROW_METRICS',rm),('G2_EVENT_METRICS',ev),('G2_COVERAGE_BY_EVENT',ce),('G2_COVERAGE_TIME_PROFILE',ct),('G2_POPULATIONS',pop),('G2_PAIRED_DIFFERENCES',pair)]:csv(out/(name+'.csv'),df)
            # Descriptive regime summaries, no multiple-testing claims.
            reg=ev[ev.population.eq('E0_F')].groupby(['variant','protocol','fold','policy','cold','low_current','model'],dropna=False).agg(events=('event_id','size'),deficit_rmse=('deficit_error_Nm3',lambda x:np.sqrt(np.mean(x**2))),deficit_bias=('deficit_error_Nm3','mean'),t90_pairs=('t90_error_s','count'),t90_mae=('t90_error_s',lambda x:np.mean(abs(x)))).reset_index();csv(out/'G2_REGIME_METRICS.csv',reg)
            js(out/'G2_VERDICTS.json',verdict)
            seed=allrows.groupby(['variant','protocol','fold'],dropna=False).agg(g5_mean_seed_sd=('g5_seed_sd','mean'),guerrero_mean_native_seed_sd=('gu_native_sd','mean'),native_rows=('native','sum')).reset_index();csv(out/'G2_SEED_SPREAD.csv',seed)
            # Full row evidence is local Parquet; compact review ZIP includes every start-window row and all aggregate tables.
            allrows.to_parquet(out/'G2_ALL_QC_TEST_ROWS.parquet',index=False,compression='zstd')
            allrows[allrows.start_window.astype(bool)].to_csv(out/'G2_START_ROWS.csv.gz',index=False,compression='gzip')
            info=pd.DataFrame([{'model':'G5','inputs':'S15 dynamic features; measured/repaired j,T,p; centred storage derivative','history':'S15 causal load-history + centred pressure/temperature rate','future':'yes, selected fold-specific centred derivative (see G5 parity table)','training':'S15 exact stride 2, train; validation early stopping','output':'clipped >=0 (frozen)'},{'model':'Guerrero R1','inputs':'G1 frozen 14 measured channels; no repair','history':'16 contiguous eligible 2-s samples, no 100 s cut','future':'none in predictors; label-dependent offline eligibility','training':'native-complete common QC training targets; all eligible windows, 40 epochs; no validation','output':'native guard; no clipping (G1)'},{'model':'Guerrero + PSB fallback','inputs':'same native model where covered; beta times measured total current elsewhere','history':'no history required on fallback','future':'none in predictors','training':'train-only beta','output':'G2 extension, not published model'}]);csv(out/'G2_INFORMATION_TABLE.csv',info)
            figures(out,allrows,ev,ct,pair)
            log('[5/5] Verify frozen inputs and build review package');diff=g.protected_diff(snap,g.protected_snapshot(root,[OUT]));js(out/'PROTECTED_FILES_CHECK.json',diff);require(diff['unchanged'],'protected files changed outside G2 output');require(all(sha(root/k)==v for k,v in pins.items()),'pinned source changed')
            csv(out/'TESTS.csv',pd.DataFrame([{'test':k,'status':'PASS'} for k in ['input_SHA256_pins','G1_supplement_reuse','frozen_S15_fold_assignment_parity','G5_six_fold_event_parity','exact_join_and_target_identity','training_and_test_session_isolation','history_boundary_probes','Guerrero_future_perturbation_where_native_rows_exist','Guerrero_guard_where_out_of_support_native_rows_exist','deficit_cancellation','cluster_bootstrap_and_Holm_synthetic','protected_file_snapshot_and_source_SHA']]))
            report='# S15B-G2: Guerrero versus G5\n\n**Conditional offline hydrogen-flow reconstruction only.** G5 retains centred pressure/temperature differences. G2 is not a causal or prospective comparison.\n\nAll six archived G5 measured-PT parity checks passed. P4 primary, P2 retrospective; P4 excluding 2020 reported because of architecture-development overlap. G1 and S15 model equations unchanged; the G2 train populations differ (Guerrero common-QC native eligibility and full-rate windows versus S15 stride 2). Native start exclusion is not used; first 100 s sensitivity is a scoring subset, not a separately trained model. 2-s cadence only for native Guerrero, fallback elsewhere. Fallback is our extension.\n\nP4 endpoint A uses identical native-covered start rows; B uses >=60% S15 event coverage and paired full-event predictions with PSB fallback. Deficit error is measured minus predicted flow integrated with S15 median-step weights. t90 is first qualifying sampled point, not sustained recovery; no-observed-crossing flags are reported, not imputed.\n\nPaired session-cluster percentile 95% CIs; two primary endpoints use approximate centred-bootstrap p values, Holm adjustment and conservative simultaneous 97.5% intervals. A non-significant result is not equivalence.\n\n'+json.dumps(clean(verdict),indent=2)+'\n\nThe G1 inferred 100 s rule is post hoc, not author-confirmed. Flow uses recorded V2 volume convention; no independent reference-condition confirmation. P4 was examined during model development; not pristine external confirmation. Intervals are conditional on fitted ensembles, and do not include retraining or cross-fold training dependence. No new wind, hydrogen annual yield, SEC, RUL or safety claims.\n'
            (out/'S15B_G2_REPORT.md').write_text(report,encoding='utf-8');(out/'FAILURE.json').unlink(missing_ok=True);pack(out,'COMPLETE_PENDING_INDEPENDENT_REVIEW',{'runtime_s':time.time()-t0,'run_hash':runhash,'environment':env,'verdict':verdict,'full_row_parquet_sha256':sha(out/'G2_ALL_QC_TEST_ROWS.parquet')});log('G2 BENCHMARK COMPLETE — independent scientific review required')
        except BaseException as e:
            js(out/'FAILURE.json',{'error':str(e),'traceback':traceback.format_exc(),'status':'FAILED_NOT_AUTHORISED'});pack(out,'FAILED_DIAGNOSTIC_ONLY',{'runtime_s':time.time()-t0,'run_hash':runhash});raise

if __name__=='__main__':main()
