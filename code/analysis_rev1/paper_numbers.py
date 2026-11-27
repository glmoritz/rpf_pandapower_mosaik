"""In-text numbers of the paper that are not table cells.

paper_tables.py prints the table bodies; this prints everything the text quotes around them:
paired reductions at every storage level with Wilcoxon p-values, marginal gains, the constant
kWh/kW ratio, per-network monotonicity, the decomposition at every PV level, xi, export volumes,
the cohort's size and phase mix, the control-law comparisons and the EULV feeder.
Reads only the published dataset.

    python paper_numbers.py --data <dataset dir> > paper_numbers.txt
"""
import argparse, os, sys, json, numpy as np, pandas as pd, scipy.stats as ss, warnings
warnings.filterwarnings('ignore'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats as st, paper_tables as pt
pd.set_option('display.width',220); pd.set_option('display.max_columns',40)
_ap = argparse.ArgumentParser(description=__doc__); _ap.add_argument('--data', required=True)
D = os.path.join(_ap.parse_args().data, '')
def _read(pub, raw):
    f = D + pub + '.parquet'
    return pd.read_parquet(f if os.path.exists(f) else D + raw + '.parquet')
T=_read('results_transformer','trafo'); Dc=_read('results_decomposition','decomp'); H=_read('results_household','household')
s=pt.seed_level(T,['RevJ-Smooth']); acc=st.accepted_seeds(s); ids=sorted(acc.seed.unique())
print('cohort',len(ids),'cells',acc.groupby('seed').size().unique(),'seeds',ids[0],ids[-1])
# seed_level() keys networks as 'J62001'; the result tables carry the integer seed
ids=[int(str(i).lstrip('J')) for i in ids]
def ci(x,sc=100,nd=1):
    x=pd.Series(x).dropna(); lo,hi=st.boot_ci(x); return f"{x.mean()*sc:.{nd}f} [{lo*sc:.{nd}f}, {hi*sc:.{nd}f}]"
w=acc.pivot_table(index='seed',columns=['solar','storage'],values=st.METRICS)
E=[5,10,20,30,40,50,60,70,80,90,100]
def red(m,pv,e): return 1-w[m][(pv,e)]/w[m][(pv,0)]
print('\n== reductions all levels (tau, E, peak, rho), wilcoxon p, improved/worse')
pmax=0
for m in ('inv_time','inv_kwh','peak','energy_ratio'):
    for pv in (5,10,20):
        row=[]
        for e in E:
            r=red(m,pv,e); p=ss.wilcoxon(r).pvalue; pmax=max(pmax,p) if m in('inv_time','inv_kwh') else pmax
            row.append(f"{e}:{ci(r)} p={p:.1e} up={int((r>0).sum())} dn={int((r<0).sum())}")
        print(m,pv,' | '.join(row))
print('max wilcoxon p over tau/E reductions',pmax)
print('\n== marginal: is mean at level k inside CI of level k-1 (beyond 50)')
for m in ('inv_time','inv_kwh','peak'):
    for pv in (5,10,20):
        out=[]
        for a,b in zip(E[:-1],E[1:]):
            ra,rb=red(m,pv,a),red(m,pv,b); lo,hi=st.boot_ci(ra); dd=rb-ra; l2,h2=st.boot_ci(dd)
            out.append(f"{a}->{b}: +{100*dd.mean():.2f}pp [{100*l2:.2f},{100*h2:.2f}] in={lo<=rb.mean()<=hi}")
        print(m,pv,'; '.join(out))
print('\n== constant ratio 4 kWh/kW (20/40/80)')
for m in ('inv_time','inv_kwh','peak'): print(m,[ci(red(m,pv,e)) for pv,e in ((5,20),(10,40),(20,80))])
print('\n== monotonicity per network (consecutive storage levels, incl 0->5)')
L=[0]+E
for m,sc,thr in (('inv_time',100,0.1),('inv_kwh',1,0.01),('peak',1,0.001)):
    for pv in (5,10,20):
        x=w[m].xs(pv,axis=1,level=0)[L]*sc; d=x.diff(axis=1).iloc[:,1:]
        print(m,pv,'mean-curve rises at',[c for c in d.columns if d[c].mean()>0],'nets any rise>1e-9',int((d>1e-9).any(axis=1).sum()),f'>{thr}',int((d>thr).any(axis=1).sum()),'max %.3f'%d.max().max(),
              'worst step',d.max().idxmax(),'count at worst step',int((d[d.max().idxmax()]>thr).sum()))
print('\n== decomposition PV all, E 0/100')
d=Dc[Dc.campaign=='RevJ-Smooth']; d=d[d.seed.isin(ids)]
g=d.groupby(['solar','storage','seed'])[['avg_phase','worst_phase','agg','phase_only']].mean()
g['any']=g['agg']+g.phase_only; g['spo']=g.phase_only/g['any'].replace(0,np.nan)
for pv in (5,10,20):
    for e in (0,50,100):
        x=g.xs((pv,e),level=('solar','storage')); print(pv,e,{c:ci(x[c]) for c in x.columns})
x0=g.xs((20,0),level=('solar','storage')); x1=g.xs((20,100),level=('solar','storage'))
print('PV20 tau_any change pp',ci(x1['any']-x0['any']),'tau_sigma change rel',ci(1-x1['agg']/x0['agg']),'nets where po grows',int((x1.phase_only>x0.phase_only).sum()))
print('\n== xi'); pt.table_xi(H,['RevJ-Smooth'],accepted=set('J'+str(i) for i in ids))
print('\n== baseline rho, tau etc'); pt.table_baseline(acc)
print('\n== peak absolute and scale (days of export)')
b=acc[acc.storage==0].groupby('solar').inv_kwh.mean(); print('E+ per phase baseline',b.round(1).to_dict())
tr=T[(T.campaign=='RevJ-Smooth')&T.seed.isin(ids)&(T.storage==0)].groupby(['solar','seed','trafo']).inv_kwh.sum().groupby('solar').mean()
print('E+ per LV feeder (sum of phases) over 30 days',tr.round(1).to_dict(),'days of 100 kWh',(100/(tr/30)).round(1).to_dict())
print('\n== households cohort (allocation)')
try:
    hh=pd.read_parquet(D+'households.parquet'); hh=hh[(hh.campaign=='RevJ-Smooth')&hh.seed.isin(ids)]
    for pv in (5,10,20):
        h=hh[hh.solar_kw==pv]; n=h.groupby('seed').size()
        ip=h.installation_phases.str.count(',')+1; vp=h.inverter_phases.str.count(',')+1
        print(pv,'hh/net',n.min(),n.max(),round(n.mean(),2),'inst',(ip.value_counts(normalize=True)*100).round(1).to_dict(),'inv',(vp.value_counts(normalize=True)*100).round(1).to_dict(),'rows',len(h))
    h=hh.drop_duplicates(['seed','bus_id']); n=h.groupby('seed').size(); print('all PV unique bus: hh/net',n.min(),n.max(),round(n.mean(),2))
    ip=hh.installation_phases.str.count(',')+1; vp=hh.inverter_phases.str.count(',')+1
    print('pooled over PV inst',(ip.value_counts(normalize=True)*100).round(1).to_dict(),'inv',(vp.value_counts(normalize=True)*100).round(1).to_dict())
    bu=pd.read_parquet(D+'buses.parquet'); li=pd.read_parquet(D+'lines.parquet')
    nb=bu.groupby('network').size(); nl=li.groupby('network').size()
    c=pd.DataFrame({'b':nb,'l':nl}); c=c[c.index.str.startswith('medium')]; c['seed']=c.index.str.extract(r'(\d+)$',expand=False).astype(int)
    c=c[c.seed.isin(ids)]; print('buses',c.b.describe().round(1).to_dict(),'lines',c.l.describe().round(1).to_dict())
    print('networks with 28 buses and 22 lines',c[(c.b==28)&(c.l==22)].seed.tolist()[:15])
except Exception as ex: print('households failed',ex)
print('\n== control laws'); pt.table_control_modes(Dc)
for pv in (5,10,20):
    print('PV',pv,'E100 tau_po',{c:ci(Dc[(Dc.campaign==c)&(Dc.solar==pv)&(Dc.storage==100)].groupby('seed').phase_only.mean()) for c in ('RevJ-Paper','RevJ-PPI','RevJ-PB')})
    print('PV',pv,'E100 n',{c:Dc[(Dc.campaign==c)&(Dc.solar==pv)&(Dc.storage==100)].seed.nunique() for c in ('RevJ-Paper','RevJ-PPI','RevJ-PB')})
# laws identical at PV5 ?
k=['solar','storage','seed','trafo']
A=Dc[Dc.campaign=='RevJ-Paper'].set_index(k)[['avg_phase','agg','phase_only']]
for c in ('RevJ-PPI','RevJ-PB'):
    B=Dc[Dc.campaign==c].set_index(k)[['avg_phase','agg','phase_only']]; j=A.join(B,rsuffix='_b',how='inner')
    dd=(j[['avg_phase','agg','phase_only']].values-j[['avg_phase_b','agg_b','phase_only_b']].values)
    diff=np.abs(dd).max(axis=1)>1e-12; j['diff']=diff
    print(c,'vs equal: transformers differing by PV',j.groupby(level='solar')['diff'].mean().round(3).to_dict())
P1=Dc[Dc.campaign=='RevJ-PPI'].set_index(k); P2=Dc[Dc.campaign=='RevJ-PB'].set_index(k); j=P1.join(P2,rsuffix='_b',how='inner')
for col in ('avg_phase','agg','phase_only'): j['d_'+col]=(j[col]-j[col+'_b']).abs()
j['any']=j[['d_avg_phase','d_agg','d_phase_only']].max(axis=1)>1e-12
print('PPI vs PB: share of transformers differing, by PV',j.groupby(level='solar')['any'].mean().round(3).to_dict(),'PV20E100 max po diff',j.xs((20,100),level=('solar','storage')).d_phase_only.max())
jn=j.groupby(level=['solar','storage','seed'])[['avg_phase','agg','phase_only','avg_phase_b','agg_b','phase_only_b']].mean()
print('PPI vs PB network-level max diff pp',{c:round(100*float((jn[c]-jn[c+'_b']).abs().max()),3) for c in ('avg_phase','agg','phase_only')})
try:
    ref=Dc[(Dc.campaign=='RevJ-Paper')&(Dc.solar==20)&(Dc.storage==100)].groupby('seed').phase_only.mean()
    alt=Dc[(Dc.campaign=='RevJ-PPI')&(Dc.solar==20)&(Dc.storage==100)].groupby('seed').phase_only.mean()
    dpo=(ref-alt).dropna()*100
    hh2=pd.read_parquet(D+'households.parquet'); hh2=hh2[(hh2.campaign=='RevJ-PPI')&(hh2.solar_kw==20)]
    mp=hh2[hh2.inverter_phases.str.count(',')>=1].groupby('seed').pv_kw.sum().reindex(dpo.index).fillna(0)
    print('corr d_po vs multiphase PV kW',round(np.corrcoef(dpo,mp)[0,1],3),'n',len(dpo),'nets zero',int((dpo.abs()<1e-9).sum()),'nets with no multiphase inv',int((mp==0).sum()))
    for pv in (5,20):
        h=pd.read_parquet(D+'households.parquet'); h=h[(h.campaign=='RevJ-PPI')&(h.solar_kw==pv)&h.seed.isin(dpo.index)]
        print('PV',pv,'households',len(h),'multiphase inverters',int((h.inverter_phases.str.count(',')>=1).sum()))
except Exception as ex: print('corr failed',ex)
print('\n== EULV'); pt.table_eulv(T,Dc,H)
e=Dc[Dc.campaign=='RevJ-EULV'].groupby(['solar','storage','seed'])[['avg_phase']].mean()
print('EULV tau PV5 E0',ci(e.xs((5,0),level=('solar','storage')).avg_phase))
