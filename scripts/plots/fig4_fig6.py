"""Figures 4 and 6 from the aggregate tables in data/aggregates/ -- package copy of the study's plotting script
plot_revision_candidate.py (see PORTING.md). No inference, matching, bootstrap or access to original video/GT files.

Usage (repository root): python -B scripts/plots/fig4_fig6.py [--data-dir data/aggregates] [--out plots_out]
Writes PNG/SVG/EPS, a JSON record (.txt) and a plot-values CSV per figure; never overwrites.
"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from fractions import Fraction
from decimal import Decimal, ROUND_HALF_UP
import argparse, csv, hashlib, json, platform, re, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'data' / 'aggregates'  # replaced by --data-dir
MODELS = ['YOLO11n','RT-DETR-L','Faster R-CNN']
WINDOWS = {'IPATCH':['RGB11','RGB12','RGB14'], 'SMD':['MVI1451','MVI1470','MVI1622']}
COLORS = ['#0072B2','#D55E00','#009E73']
MARKERS = ['o','s','^']
SPLITS = ['H2','H2buf15','I4']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.labelsize':9,'axes.titlesize':10,'legend.fontsize':8,'svg.fonttype':'none','pdf.fonttype':42,'ps.fonttype':42})

def load(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def require(v,msg):
    if not v: raise ValueError(msg)
def save(fig, stem, inputs, out, extra):
    out.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%dT%H%M%S%f%z')
    base=out/f'{stem}_{stamp}'
    for ext in ['png','svg','eps']:
        path=Path(str(base)+'.'+ext); require(not path.exists(),'refusing overwrite'); fig.savefig(path,dpi=450,facecolor='white')
    config={'status':'CANDIDATE_NOT_FORMAL_RUN','time':stamp,'python':platform.python_version(),'numpy':np.__version__,'matplotlib':matplotlib.__version__,'command':sys.argv,'inputs':{str(Path(p)):sha(p) for p in inputs},'script_sha256':sha(__file__),'settings':extra,'formats':['png','svg','eps'],'png_dpi':450}
    Path(str(base)+'.txt').write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf-8')
    plt.close(fig); print(base)

def fig6(out):
    p=ROOT/'scoring_policy_full_table_en.csv'; rows=load(p)
    key={(r['Threshold'],r['Detector']):r for r in rows}; require(len(rows)==len(key)==6,'table10 rows')
    fig,axs=plt.subplots(1,2,figsize=(7.1,3.05),sharey=True)
    for ax,t,panel in zip(axs,['0.25','0.65'],['a','b']):
        x=np.arange(3); width=.32
        for j,(col,label,c,hatch) in enumerate([('Target-oriented GT F1 (rank)','Target-oriented GT','#7893AC','//'),('SMD-Plus F1 (rank)','SMD-Plus','#235C91',None)]):
            y=[float(re.split('[（(]',key[t,m][col])[0]) for m in MODELS]
            bars=ax.bar(x+(j-.5)*width,y,width,color=c,edgecolor='#223A50',linewidth=.55,hatch=hatch,label=label)
            ax.bar_label(bars,fmt='%.3f',padding=3,fontsize=8)
        ax.set_title(f'({panel}) Confidence threshold = {t}',loc='left',fontweight='bold'); ax.set_xticks(x,MODELS,fontsize=8);ax.set_ylim(0,1.06);ax.yaxis.set_major_locator(MultipleLocator(.2));ax.grid(axis='y',color='#DDDDDD',lw=.6);ax.set_axisbelow(True)
    axs[0].set_ylabel('F1 score'); handles,labels=axs[0].get_legend_handles_labels();fig.legend(handles,labels,loc='lower center',ncol=2,frameon=False,bbox_to_anchor=(.5,.005));fig.subplots_adjust(left=.085,right=.985,bottom=.23,top=.88,wspace=.12)
    save(fig,'Fig6_designA_thr025_065_iou050',[p],out,{'thresholds':[.25,.65],'iou':.5,'frames':864,'source':'original Table 10 rounded values, unchanged','width_inches':7.1})

def draw_signs(ax,rows):
    x=np.arange(3); left=np.zeros(3); n=np.array([int(r['n_complete']) for r in rows]); require(np.all(n>0),'n>0')
    counts=np.array([[int(r[k]) for r in rows] for k in ['positive','zero','negative']]);require(np.all(counts.sum(axis=0)==n),'sign counts != complete cases')
    for cnt,c,lab in zip(counts,['#167D73','#BFC6CC','#B75D49'],['Positive','Zero','Negative']):
        val=cnt/n*100;ax.barh(x,val,left=left,height=.55,color=c,edgecolor='white',label=lab)
        for i,(a,b,k) in enumerate(zip(left,val,cnt)):
            if b>=9: ax.text(a+b/2,i,f'{k} ({(Decimal(int(k))*100/Decimal(int(n[i]))).quantize(Decimal("0.1"),rounding=ROUND_HALF_UP)}%)',ha='center',va='center',color='white' if lab!='Zero' else '#202020',fontsize=8)
        left+=val
    ax.set_yticks(x,[f'{m}\n(n={k}; zero={z})' for m,k,z in zip(MODELS,n,counts[1])]);ax.invert_yaxis();ax.set_xlim(0,100);ax.set_xlabel('Share of complete-case videos (%)');ax.xaxis.set_major_locator(MultipleLocator(20)); ax.grid(axis='x',color='#E1E1E1',lw=.6);ax.set_axisbelow(True)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.24),ncol=3,frameon=False)
    ax.set_title('(c) Sign of held-out F1 differences (H2)',loc='left',fontweight='bold')

def fig5c(out):
    p=ROOT/'data/figure5_H2_from_manuscript.csv'; rows=load(p);require([r['detector'] for r in rows]==MODELS,'model order')
    fig,ax=plt.subplots(figsize=(7.1,2.8));draw_signs(ax,rows)
    fig.subplots_adjust(left=.26,right=.98,top=.85,bottom=.35)
    save(fig,'Fig5c_H2_signs_iou050',[p],out,{'split':'H2','iou':.5,'CI':'not calculated','zero_counts':[int(r['zero']) for r in rows],'source':'Table 9 sign counts'})

def fig4optima(out):
    p=ROOT/'data/figure4_optima_from_manuscript.csv'; rows=load(p); key={(r['detector'],r['window']):int(r['k_star']) for r in rows};require(len(key)==18,'18 optima')
    fig,axs=plt.subplots(1,2,figsize=(7.1,2.9),sharex=True)
    for ax,(dataset,wins) in zip(axs,WINDOWS.items()):
        for j,m in enumerate(MODELS):
            y=np.arange(3)+(j-1)*.19; xs=[key[m,w]/100 for w in wins]
            for xx,yy in zip(xs,y):
                ax.scatter(xx,yy,marker=MARKERS[j],s=45,facecolor='none' if xx==.95 else COLORS[j],edgecolor=COLORS[j],zorder=3)
        ax.set_yticks(np.arange(3),wins);ax.invert_yaxis();ax.set_title(dataset,loc='left',fontweight='bold');ax.set_xlim(.03,.98);ax.set_xticks([.05,.25,.45,.65,.95]);ax.grid(axis='x',lw=.6,color='#DDDDDD');ax.set_xlabel('Selected confidence threshold')
        for t in [.25,.65]: ax.axvline(t,color='#999999',lw=.7,ls=':')
    fig.legend([Line2D([],[],ls='',marker=mk,color=c) for mk,c in zip(MARKERS,COLORS)],MODELS,ncol=3,loc='lower center',frameon=False);fig.subplots_adjust(left=.14,right=.98,top=.86,bottom=.32,wspace=.30)
    save(fig,'Fig4_optima_preview_iou050',[p],out,{'source':'manuscript §4.2 k* only','note':'Not the F1 curves; open markers indicate upper grid bound. Not a replacement for Figure 4.'})

def fig4_curves(p,out):
    rows=load(p); q=ROOT/'figure4_optima_from_manuscript.csv'; opt={(r['detector'],r['dataset'],r['window']):int(r['k_star']) for r in load(q)}
    group={}
    for r in rows:
        key=(r['detector'],r['dataset'],r['window']);require(key in opt,f'unexpected group {key}')
        k=int(r['k']);require(5<=k<=95,'k out of bounds'); v=[int(r[x]) for x in ['tp','fp','fn']];require(min(v)>=0,'negative count'); tp,fp,fn=v; den=2*tp+fp+fn;require(den>0,'undefined F1');
        g=group.setdefault(key,{});require(k not in g,'duplicate grid point');g[k]=Fraction(2*tp,den)
    require(set(group)==set(opt),'missing groups')
    for key,g in group.items():
        require(set(g)==set(range(5,96)),f'grid missing {key}'); require(max(g.values())>0,f'undefined optimum {key}');require(min(k for k,v in g.items() if v==max(g.values()))==opt[key],f'optimum disagrees {key}')
    fig,axs=plt.subplots(2,3,figsize=(7.1,4.5),sharex=True,sharey=True)
    for i,(dataset,wins) in enumerate(WINDOWS.items()):
        for j,m in enumerate(MODELS):
            ax=axs[i,j];ax.set_title(f'({chr(97+i*3+j)}) {m}',loc='left',fontsize=9)
            for t in [.25,.65]:ax.axvline(t,color='#AAAAAA',ls=':',lw=.7)
            for w,c,mk in zip(wins,COLORS,MARKERS):
                key=(m,dataset,w);g=group[key];xx=np.arange(5,96)/100;yy=[float(g[k]) for k in range(5,96)]; k=opt[key]
                ax.plot(xx,yy,color=c,marker=mk,markevery=15,ms=2.6,lw=1.4,ls='-' if i==0 else '--',label=w)
                ax.scatter(k/100,float(g[k]),marker=mk,s=38,facecolor='white' if k==95 else c,edgecolor='#171717' if k!=95 else c,zorder=4,linewidth=1,clip_on=False)
            ax.set_xlim(.035,.98);ax.set_ylim(0,1.035);ax.set_xticks([.05,.25,.45,.65,.95]);ax.tick_params(axis='x',labelsize=7);ax.yaxis.set_major_locator(MultipleLocator(.2));ax.grid(axis='y',color='#E3E3E3',lw=.5);ax.set_axisbelow(True)
            if j==0:ax.set_ylabel(f'{dataset}\nF1 score')
            if j==1:ax.legend(loc='lower center',bbox_to_anchor=(.5,-.22 if i==0 else -.37),ncol=3,frameon=False,fontsize=7)
    fig.supxlabel('Confidence threshold',y=.015,fontsize=9);fig.subplots_adjust(left=.12,right=.975,bottom=.21,top=.94,hspace=.48,wspace=.13)
    save(fig,'Fig4_redesign_iou050_grid005_095',[p,q],out,{'grid_k':list(range(5,96)),'iou':.5,'source':'user-provided aggregate counts, local verification still required','tie_rule':'exact fraction maximum, lowest k'})

def fig5_full(p,out):
    """Final-layout candidate from aggregate IQR and M1 outputs; no CI inference here."""
    rows=load(p); key={(r['detector'],r['split'],r['statistic']):r for r in rows}
    expected={(m,s,'heldout') for m in MODELS for s in SPLITS}|{(m,'H2','selection') for m in MODELS}
    require(len(rows)==len(key)==12 and set(key)==expected,'expected 12 distinct model/split/statistic rows')
    q=ROOT/'data/figure5_H2_from_manuscript.csv'; h2=load(q); known={r['detector']:r for r in h2}
    for (m,s,stat),r in key.items():
        n=int(r['n_complete']); med,l,u,cl,cu=[float(r[a]) for a in ['median','q25','q75','ci_low','ci_high']]
        require(n>0 and np.all(np.isfinite([med,l,u,cl,cu])) and -1<=l<=med<=u<=1 and -1<=cl<=cu<=1,'invalid summary')
        if s=='H2':
            require(n==int(known[m]['n_complete']),'H2 n disagrees')
            for v,k in [(med,'median'),(l,'q25'),(u,'q75')]: require(abs(v-float(known[m][stat+'_'+k]))<=.000051,'H2 original rounded statistic disagrees')
    # IQR and CI drawn at separate x locations; neither is substituted for the other.
    fig=plt.figure(figsize=(7.1,5.8)); gs=fig.add_gridspec(2,2,height_ratios=[2,1.15]); axa=fig.add_subplot(gs[0,0]);axb=fig.add_subplot(gs[0,1],sharey=axa); axc=fig.add_subplot(gs[1,:]);
    def marks(ax,series):
        ticks=[]
        for i,m in enumerate(MODELS):
            ns=[]
            for j,(split,stat,lab,c,mk) in enumerate(series):
                r=key[m,split,stat];n=int(r['n_complete']);ns.append(str(n));x=i+(j-(len(series)-1)/2)*.22
                med,l,u,cl,cu=[float(r[a]) for a in ['median','q25','q75','ci_low','ci_high']]
                ax.vlines(x-.035,l,u,color=c,lw=3);ax.scatter(x-.035,med,color=c,marker=mk,s=22,zorder=4)
                ax.vlines(x+.035,cl,cu,color=c,lw=.8);ax.hlines([cl,cu],x+.008,x+.062,color=c,lw=.8)
            ticks.append(m+'\n'+ 'n='+('/'.join(ns) if len(set(ns))>1 else ns[0]))
        ax.set_xticks(range(3),ticks,fontsize=7);ax.axhline(0,color='#666666',lw=.7,ls='--');ax.grid(axis='y',lw=.5,color='#E3E3E3');ax.set_axisbelow(True)
        ax.legend([Line2D([],[],color=c,marker=mk,lw=2) for _,_,_,c,mk in series],[lab for _,_,lab,_,_ in series],loc='upper center',bbox_to_anchor=(.5,-.21),frameon=False,fontsize=7,ncol=1)
    marks(axa,[('H2','selection','Selection segment',COLORS[0],'o'),('H2','heldout','Held-out segment',COLORS[1],'s')]);axa.set_title('(a) Selection and held-out gains',loc='left');axa.set_ylabel('F1 difference')
    marks(axb,[('H2','heldout','H2 (contiguous)',COLORS[1],'s'),('H2buf15','heldout','H2buf15 (buffered)',COLORS[2],'^'),('I4','heldout','I4 (interleaved)','#9B6500','D')]);axb.set_title('(b) Temporal partitioning',loc='left');axb.tick_params(labelleft=False)
    draw_signs(axc,h2);axc.legend(loc='upper center',bbox_to_anchor=(.5,-.45),ncol=3,frameon=False);axc.set_title('(c) Sign of held-out F1 differences (H2)',loc='left');
    fig.text(.50,.965,'Thick: interquartile range (Q25–Q75); thin with caps: nominal 95% bootstrap CI',ha='center',fontsize=8)
    fig.subplots_adjust(left=.20,right=.98,top=.88,bottom=.19,hspace=.9,wspace=.13)
    save(fig,'Fig5_abc_H2_I4_buffer_iou050_M1',[p,q],out,{'CI_method':'M1, ordinary video-level percentile bootstrap, supplied verified summary only','note':'CI endpoints and IQR are shown separately; signs from locked manuscript summaries','splits':SPLITS})

# ------------------------------------------------------------------------------------------------ package driver
# The artist checks below are the checks of the study's wrapper plot_and_verify_candidate.py (package copy, paths
# parameterised); they run before anything is saved. Each figure also writes a plot-values CSV of what was drawn.
def _text_outside(fig):
    fig.canvas.draw(); renderer = fig.canvas.get_renderer(); bounds = fig.bbox; clipped = []
    for a in fig.findobj():
        if hasattr(a, 'get_text') and a.get_visible() and a.get_text().strip():
            b = a.get_window_extent(renderer)
            if b.width and b.height and (b.x0 < -1 or b.x1 > bounds.width+1 or b.y0 < -1 or b.y1 > bounds.height+1):
                clipped.append(a.get_text())
    return clipped


def _write_values(path, header, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('x', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(header); w.writerows(rows)


def fig4_checked(p, out):
    global save
    original = save
    def checked_save(fig, stem, inputs, out_, extra):
        clipped = _text_outside(fig)
        require(not clipped, f'text outside figure: {clipped}')
        data = load(p)
        windows = [WINDOWS['IPATCH'], WINDOWS['SMD']]
        total, values = 0, []
        for i, ax in enumerate(fig.axes):
            m = MODELS[i % 3]; wins = windows[i // 3]
            lines = [ln for ln in ax.lines if len(ln.get_xdata()) == 91]
            require(len(lines) == 3, 'three curves per panel')
            for ln, w in zip(lines, wins):
                rr = sorted([r for r in data if r['detector'] == m and r['window'] == w], key=lambda r: int(r['k']))
                expect = np.array([2*int(r['tp'])/(2*int(r['tp'])+int(r['fp'])+int(r['fn'])) for r in rr])
                require(np.array_equal(ln.get_xdata(), np.arange(5, 96)/100), 'x grid')
                require(np.array_equal(ln.get_ydata(), expect), f'y values {m} {w}')
                total += len(expect)
                values += [[chr(97+i), m, w, int(r['k']), repr(float(x)), repr(float(y))]
                           for r, x, y in zip(rr, ln.get_xdata(), ln.get_ydata())]
            require(len(ax.collections) == 3, 'three optimum markers per panel')
            refs = [ln for ln in ax.lines if len(ln.get_xdata()) == 2]
            require(sorted(float(ln.get_xdata()[0]) for ln in refs) == [.25, .65], 'reference lines 0.25 / 0.65')
        require(total == 1638 and len(fig.axes) == 6, '6 panels, 1638 points')
        opt_rows = []
        q = ROOT/'figure4_optima_from_manuscript.csv'
        opt = {(r['detector'], r['window']): int(r['k_star']) for r in load(q)}
        for m in MODELS:
            for w in WINDOWS['IPATCH'] + WINDOWS['SMD']:
                rr = {int(r['k']): r for r in data if r['detector'] == m and r['window'] == w}
                f1 = {k: Fraction(2*int(r['tp']), 2*int(r['tp'])+int(r['fp'])+int(r['fn'])) for k, r in rr.items()}
                k = opt[m, w]
                opt_rows.append([m, w, k, repr(float(f1[k])), int(k == 95)])
        _write_values(Path(out_)/'figure4_plot_values.csv', ['panel', 'detector', 'window', 'k', 'x', 'F1'], values)
        _write_values(Path(out_)/'figure4_optima.csv', ['detector', 'window', 'k_star', 'Fmax', 'upper_boundary'], opt_rows)
        extra['artist_validation'] = '6 panels, 18 curves, all 1638 x/y values, two reference lines per panel; visible text within figure bounds'
        extra['plot_values'] = ['figure4_plot_values.csv', 'figure4_optima.csv']
        original(fig, stem, inputs, out_, extra)
    save = checked_save
    try:
        fig4_curves(p, out)
    finally:
        save = original


def fig6_checked(out):
    global save
    original = save
    def checked_save(fig, stem, inputs, out_, extra):
        clipped = _text_outside(fig)
        require(not clipped, f'text outside figure: {clipped}')
        rows = load(ROOT/'scoring_policy_full_table_en.csv'); key = {(r['Threshold'], r['Detector']): r for r in rows}
        values = []
        for ax, t, panel in zip(fig.axes, ['0.25', '0.65'], ['a', 'b']):
            bars = [b for b in ax.patches]
            require(len(bars) == 6, 'six bars per panel')
            labels = [tx.get_text() for tx in ax.texts]
            for j, col in enumerate(['Target-oriented GT F1 (rank)', 'SMD-Plus F1 (rank)']):
                for i, m in enumerate(MODELS):
                    b = bars[j*3 + i]; v = float(re.split('[（(]', key[t, m][col])[0])
                    require(b.get_height() == v, f'bar height {t} {m} {col}')
                    values.append([panel, t, m, col.replace(' F1 (rank)', ''), repr(float(b.get_height())), labels[j*3 + i]])
        _write_values(Path(out_)/'figure6_plot_values.csv', ['panel', 'threshold', 'detector', 'ground_truth', 'F1', 'label'], values)
        extra['artist_validation'] = '2 panels, 12 bars equal to the table values, 12 value labels; visible text within figure bounds'
        extra['plot_values'] = ['figure6_plot_values.csv']
        original(fig, stem, inputs, out_, extra)
    save = checked_save
    try:
        fig6(out)
    finally:
        save = original


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--data-dir',type=Path,default=ROOT);ap.add_argument('--out',type=Path,default=REPO/'plots_out');args=ap.parse_args()
    ROOT=args.data_dir.resolve()
    fig4_checked(ROOT/'figure4_curve_input_VERIFIED.csv',args.out/'fig4')
    fig6_checked(args.out/'fig6')
