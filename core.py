"""Read-only MODFLOW-2005 result viewer. No solver is invoked."""
from pathlib import Path
from dataclasses import dataclass
import csv, json, re, hashlib, warnings, textwrap
import numpy as np
import flopy
from features import Features, section_contours
from matplotlib.figure import Figure
from matplotlib.backends.backend_pdf import PdfPages

LENGTH = {0:'modellhossz-egység',1:'ft',2:'m',3:'cm'}
TIME = {0:'modellidő-egység',1:'s',2:'perc',3:'óra',4:'nap',5:'év'}

def number(s):
    return float(str(s).strip().replace(',', '.').replace('D','E').replace('d','e'))

@dataclass
class Lake:
    path: Path
    columns: list
    data: np.ndarray
    title: str

    @classmethod
    def read(cls, path):
        path=Path(path).resolve()
        lines=path.read_text(encoding='utf-8-sig',errors='replace').splitlines()
        cols=None; rows=[]
        for line in lines:
            if 'DATA:' in line.upper():
                cols=re.split(r'\s+',re.split('DATA:',line,flags=re.I)[1].strip().strip('"').strip())
                continue
            tokens=line.strip().split()
            if not tokens: continue
            try: row=[number(v) for v in tokens]
            except ValueError: continue
            if len(row)<2:continue
            rows.append(row)
        if not rows: raise ValueError('A LAKG1 fájlban nem található számszerű adattábla.')
        n=len(rows[0])
        if any(len(r)!=n for r in rows): raise ValueError('Eltérő hosszúságú LAKG1-adatsorok.')
        if cols is None: cols=['Time','Stage(H)']+[f'Adat_{i+1}' for i in range(2,n)]
        if len(cols)!=n: raise ValueError('A LAKG1 fejléc és az adatsorok oszlopszáma eltér.')
        return cls(path,cols,np.asarray(rows,dtype=float),lines[0].strip().strip('"'))

    def csv(self,path):
        with open(path,'w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(self.columns)
            w.writerows([[format(v,'.12g') for v in r] for r in self.data])

    def xlsx(self,path):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
        wb=Workbook();ws=wb.active;ws.title='LAKG1';ws.append(self.columns)
        for row in self.data:ws.append([float(v) for v in row])
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for c in ws[1]:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='244C62')
        for i,col in enumerate(self.columns,1):ws.column_dimensions[get_column_letter(i)].width=max(16,min(26,len(col)+3))
        for row in ws.iter_rows(min_row=2):
            for c in row:c.number_format='0.0000000'
        meta=wb.create_sheet('Forrás');meta.append(['LAKG1',str(self.path)]);meta.append(['Megjegyzés','Az eredeti kimenet összes sora, a kezdeti állapottal együtt.'])
        wb.save(path)

class Run:
    def __init__(self, geometry, headfile, lake=None, xoff=0., yoff=0., rotation=0.):
        self.geometry=Path(geometry).resolve();self.path=Path(headfile).resolve();self.notes=[]
        self.model=flopy.modflow.Modflow(modelname='viewer',model_ws=str(self.geometry.parent),verbose=False)
        if self.geometry.suffix.lower()=='.dis':
            flopy.modflow.ModflowDis.load(str(self.geometry),self.model)
            self.notes.append('Csak DIS-geometria: BAS inaktívcellák és LPF szárazcellakódok nélkül. A szokásos szélsőértékek maszkolva.')
        elif self.geometry.suffix.lower()=='.nam':
            # Include only geometry and optional masking; unrelated packages are not needed for viewing.
            entries=[]
            for l in self.geometry.read_text(errors='replace').splitlines():
                v=l.split()
                if v and not v[0].startswith('#'):entries.append(v[0].upper())
            packages=[x for x in ['DIS','BAS6','LPF'] if x in entries]
            self.model=flopy.modflow.Modflow.load(self.geometry.name,model_ws=str(self.geometry.parent),
                         load_only=packages,check=False,forgive=False,verbose=False)
        else: raise ValueError('MODFLOW-2005 .nam vagy .dis fájlt válassz. A .mmZLib nem MODFLOW-bemenet.')
        if self.model is None or self.model.dis is None:raise ValueError('Nem olvasható a DIS-geometria.')
        if not np.isfinite([xoff,yoff,rotation]).all():raise ValueError('Érvénytelen koordináta vagy elforgatás.')
        self.model.modelgrid.set_coord_info(xoff=xoff,yoff=yoff,angrot=rotation)
        self.grid=self.model.modelgrid
        self.unit=LENGTH.get(int(self.model.dis.lenuni), 'modellhossz-egység')
        self.timeunit=TIME.get(int(self.model.dis.itmuni),'modellidő-egység')
        self.reader=None
        try:
            self.reader=flopy.utils.HeadFile(str(self.path),precision='auto')
            self.records=self.reader.get_kstpkper();self.times=self.reader.get_times()
            if not self.records:raise ValueError('Üres vízszintkimenet.')
            if len(self.records)!=len(self.times):raise ValueError('Eltérő számú idő és periódusrekord.')
            self.cache={};self.head(0)
            if max(p for _,p in self.records)>=self.model.dis.nper:
                raise ValueError('A BHD periódusszáma nem illeszkedik a DIS fájlhoz.')
            self.lake=Lake.read(lake) if lake else None
        except Exception:
            self.close();raise
        if self.lake is not None:
            lt=self.lake.data[:,0]
            if not all(np.any(np.isclose(lt,t,rtol=1e-6,atol=1e-7)) for t in self.times):
                self.notes.append('A LAKG1 és BHD időpontjai nem egyeznek teljesen; ellenőrizd a futtatásazonosságot.')
            if self.lake.path.parent!=self.path.parent:self.notes.append('A LAKG1 másik könyvtárból származik; kézzel választott kapcsolat.')
        self.features=Features(self)
        self.notes.extend(self.features.notes)
        self.notes.append('A geometriai méretek ellenőrizve. Azonos rácsméret önmagában nem bizonyítja a fájlok közös futtatási eredetét.')

    def close(self):
        if self.reader is not None:self.reader.close();self.reader=None

    def head(self,index):
        if index in getattr(self,'cache',{}):return self.cache[index]
        a=np.asarray(self.reader.get_data(kstpkper=self.records[index]),dtype=float)
        if a.shape!=(self.model.dis.nlay,self.model.dis.nrow,self.model.dis.ncol):
            raise ValueError(f'Nem egyező rács: BHD {a.shape}, DIS {(self.model.dis.nlay,self.model.dis.nrow,self.model.dis.ncol)}. Válaszd az adott modell rácsát.')
        mask=~np.isfinite(a)|(np.abs(a)>=1e20)
        bas=self.model.get_package('BAS6');lpf=self.model.get_package('LPF')
        if bas is not None:
            mask|=bas.ibound.array==0
            mask|=np.isclose(a,float(bas.hnoflo),rtol=0,atol=1e-4)
        if lpf is not None:mask|=np.isclose(a,float(lpf.hdry),rtol=0,atol=1e-4)
        a=np.ma.array(a,mask=mask)
        if a.count()==0:raise ValueError('Nincs érvényes vízszint az adott rekordban.')
        # Bounded cache: time series can be very large.
        if len(self.cache)>=3:self.cache.pop(next(iter(self.cache)))
        self.cache[index]=a;return a

    def labels(self):
        return [f'{p+1}. periódus / {s+1}. lépés – t={t:g} {self.timeunit}' for (s,p),t in zip(self.records,self.times)]

    def provenance(self):
        def info(p):
            with open(p,'rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
            return {'path':str(p),'bytes':p.stat().st_size,'sha256':digest}
        return {'geometry':info(self.geometry),'head':info(self.path),
                'lake':info(self.lake.path) if self.lake else None,
                'notes':self.notes}

@dataclass
class Options:
    index:int=0
    layer:int=0
    row:int=0
    column:int=0
    interval:float=.1
    minimum:float|None=None
    maximum:float|None=None
    cmap:str='viridis'
    filled:bool=True
    grid:bool=False
    labels:bool=True
    title:str=''
    exaggeration:float=5.
    zmin:float|None=None
    zmax:float|None=None
    line:tuple|None=None
    objects:bool=True
    objectlabels:bool=True

def levels_for(a,o):
    if not np.isfinite(o.interval) or o.interval<=0:raise ValueError('Az izovonal-lépésköz pozitív szám legyen.')
    if a.count()==0:raise ValueError('Az adott rétegben/metszetben nincs érvényes adat.')
    lo=float(a.min()) if o.minimum is None else o.minimum
    hi=float(a.max()) if o.maximum is None else o.maximum
    if not np.isfinite([lo,hi]).all() or hi<lo:raise ValueError('Hibás színskála-határok.')
    if hi==lo:lo-=o.interval/2;hi+=o.interval/2
    n=int(np.ceil((hi-lo)/o.interval))+3
    if n>1000:raise ValueError('Túl sok izovonal (1000 felett). Növeld a lépésközt vagy szűkítsd a skálát.')
    levels=np.arange(np.floor(lo/o.interval)*o.interval,np.ceil(hi/o.interval)*o.interval+o.interval*.5,o.interval)
    return lo,hi,levels

def lake_change(run,index):
    """Lake stage difference from end of stress period 1; never from initial state."""
    if run.lake is None:return {'error':'Nincs betöltött LAKG1-táblázat.'}
    factor={1:30.48,2:100.,3:1.}.get(int(run.model.dis.lenuni))
    if factor is None:return {'error':'A modell hosszúságegysége ismeretlen; cm-re nem váltható.'}
    reference_time=float(run.model.dis.perlen.array[0])
    current_time=float(run.times[index])
    def stage_at(time):
        data=run.lake.data
        valid=np.isfinite(data[:,0]) & np.isfinite(data[:,1])
        rows=np.flatnonzero(valid)
        if not len(rows):return None
        nearest=rows[np.argmin(np.abs(data[rows,0]-time))]
        if abs(data[nearest,0]-time)>max(1e-6,abs(time)*5e-7):return None
        return float(data[nearest,1])
    ref=stage_at(reference_time);current=stage_at(current_time)
    if ref is None:return {'error':f'Az 1. periódus végi referencia (t={reference_time:g}) nincs a LAKG1-ben.'}
    if current is None:return {'error':f'A kiválasztott állapot (t={current_time:g}) nincs a LAKG1-ben.'}
    return {'reference':ref,'current':current,'cm':(ref-current)*factor,
            'reference_time':reference_time,'current_time':current_time}

def draw_lake_panel(ax,run,index):
    ax.axis('off');v=lake_change(run,index)
    ax.text(0,.98,'Mocsárvízszint\nLAKG1 alapján',va='top',fontsize=11,fontweight='bold',color='#244c62')
    if 'error' in v:
        ax.text(0,.80,'\n'.join(textwrap.wrap(v['error'],23)),va='top',fontsize=9,color='#884121')
        return
    fmt=lambda x,n=5:format(x,f'.{n}f').replace('.',',')
    ax.text(0,.82,'Referencia – 1. periódus vége',fontsize=8,wrap=True)
    ax.text(0,.76,fmt(v['reference'])+' '+run.unit,fontsize=11)
    ax.text(0,.64,'Kiválasztott állapot',fontsize=9)
    ax.text(0,.58,fmt(v['current'])+' '+run.unit,fontsize=11)
    ax.text(0,.44,'Vízszintcsökkenés',fontsize=10,fontweight='bold')
    ax.text(0,.35,fmt(v['cm'],2)+' cm',fontsize=18,fontweight='bold',color='#b33730' if v['cm']>0 else '#18734b')
    text='A negatív érték vízszintemelkedést jelent.' if v['cm']<0 else 'A referencia és az aktuális mocsárvízszint különbsége.'
    ax.text(0,.26,'\n'.join(textwrap.wrap(text,25)),va='top',fontsize=8,color='#465563')
    if abs(v['cm'])<1e-8:ax.text(0,.14,'Referenciaállapot',fontsize=9,color='#18734b')
    ax.text(0,.04,'\n'.join(textwrap.wrap(run.lake.path.name,25)),va='bottom',fontsize=8,color='#465563')

def flow_rows(run,index):
    period=run.records[index][1]
    groups={}
    for key,q in run.features.wells_at(period).items():
        if abs(q)<=1e-12:continue
        name=run.features.catalog[key]['name'] or run.features.well_style(key)[0]
        # Same named object may occupy many cells/layers. Keep opposite signs separate.
        group=(name,q>0);groups[group]=groups.get(group,0.)+float(q)
    return [(name,q) for (name,_),q in groups.items()]


def draw_flows(ax,run,index):
    ax.axis('off')
    unit=f'{run.unit}³/{run.timeunit}'
    rows=flow_rows(run,index)
    lines=['Aktív WEL-vízforgalom',f'{run.records[index][1]+1}. periódus [{unit}]']
    if run.features.wel is None:lines+=['Nincs olvasható WEL-adat.']
    elif not rows:lines+=['Nincs aktív kút / szikkasztó.']
    for name,q in rows:
        lines+=textwrap.wrap(name.replace('_',' '),28)
        lines.append(('Kivétel: ' if q<0 else 'Betáplálás: ')+f'{abs(q):.6g} {unit}')
    if rows:
        lines += [f'Összes kivétel: {sum(-q for _,q in rows if q<0):.6g}',
                  f'Összes betáplálás: {sum(q for _,q in rows if q>0):.6g}']
    ax.text(0,1,'\n'.join(lines),va='top',fontsize=max(6,min(9,130/max(len(lines),1))),linespacing=1.35)


def draw(run,o,kind='map',fig=None,gui=False):
    fig=fig or Figure(figsize=(10.5,7.2),layout='constrained')
    fig.clear();fig.set_layout_engine('constrained',rect=(0.01,0.02,0.96,0.96))
    if kind=='map' and not gui:
        gs=fig.add_gridspec(1,2,width_ratios=[4.3,1.35],wspace=.08)
        ax=fig.add_subplot(gs[0]);right=gs[1].subgridspec(2,1,height_ratios=[1,1.15],hspace=.15)
        panel=fig.add_subplot(right[0]);draw_lake_panel(panel,run,o.index)
        draw_flows(fig.add_subplot(right[1]),run,o.index)
    else:ax=fig.add_subplot(111)
    a=run.head(o.index)
    if not (0<=o.layer<a.shape[0] and 0<=o.row<a.shape[1] and 0<=o.column<a.shape[2]):raise ValueError('A réteg/sor/oszlop a rácson kívül van.')
    if not np.isfinite(o.exaggeration) or o.exaggeration<=0:raise ValueError('A magassági torzítás pozitív legyen.')
    plotted=a[o.layer] if kind=='map' else a
    lo,hi,levels=levels_for(plotted,o)
    if kind=='map':
        view=flopy.plot.PlotMapView(model=run.model,layer=o.layer,ax=ax)
        if o.filled:pc=view.plot_array(a,cmap=o.cmap,vmin=lo,vmax=hi)
        c=view.contour_array(a,levels=levels,colors='#203345',linewidths=.65)
        if o.grid:view.plot_grid(colors='#546777',linewidths=.25,alpha=.4)
        g=run.grid
        # Exactly the row/column centre lines in the grid's world coordinates.
        ax.plot(g.xcellcenters[o.row,:],g.ycellcenters[o.row,:],color='#c23d35',ls='--',lw=1,label=f'A–A: {o.row+1}. sor')
        ax.plot(g.xcellcenters[:,o.column],g.ycellcenters[:,o.column],color='#5845b0',ls='--',lw=1,label=f'B–B: {o.column+1}. oszlop')
        if o.line:
            pts=np.asarray(o.line);ax.plot(pts[:,0],pts[:,1],color='#d77a00',ls='--',label='C–C: egyedi metszet')
        if o.objects:run.features.map(ax,run.records[o.index][1],o.objectlabels)
        ax.legend(loc='lower right',fontsize=8,framealpha=.95)
        ax.set_aspect('equal');ax.set_xlabel(f'X [{run.unit}]');ax.set_ylabel(f'Y [{run.unit}]')
        subtitle=f'Alaprajz – {o.layer+1}. modellréteg'
    else:
        line={'row':o.row} if kind=='row' else {'column':o.column} if kind=='column' else {'line':list(o.line or [])}
        if kind=='line' and (not o.line or len(o.line)!=2 or np.allclose(o.line[0],o.line[1])):raise ValueError('Adj meg két különböző metszeti végpontot az alaprajzon.')
        view=flopy.plot.PlotCrossSection(model=run.model,line=line,ax=ax)
        if o.filled:pc=view.plot_array(a,head=a.filled(np.nan),cmap=o.cmap,vmin=lo,vmax=hi)
        # Draw heads at model cell centres; contours are piezometric heads, not layer elevations.
        c=section_contours(ax,view,a,levels,colors='#203345',linewidths=.65)
        view.plot_surface(run.model.dis.top.array,color='#5a4432',lw=1.3)
        for bottom in run.model.dis.botm.array:view.plot_surface(bottom,color='#6e6e6e',lw=.65)
        wt=flopy.utils.postprocessing.get_water_table(a.filled(1e30))
        view.plot_surface(wt,color='#087db5',lw=1.5)
        if o.grid:view.plot_grid(colors='#657482',linewidths=.25,alpha=.4)
        ax.set_aspect(o.exaggeration)
        if o.zmin is not None or o.zmax is not None:
            if o.zmin is not None and o.zmax is not None and o.zmin>=o.zmax:raise ValueError('A metszet alsó magassága legyen kisebb a felsőnél.')
            ax.set_ylim(bottom=o.zmin,top=o.zmax)
        ax.set_xlabel(f'Távolság a metszet kezdetétől [{run.unit}]');ax.set_ylabel(f'Magasság [{run.unit}]')
        if o.objects:run.features.section(ax,view,run.records[o.index][1],o.objectlabels,time=float(run.times[o.index]))
        subtitle=({'row':f'A–A metszet – {o.row+1}. sor','column':f'B–B metszet – {o.column+1}. oszlop','line':'C–C egyedi metszet'}[kind]+f' | magassági torzítás: {o.exaggeration:g}×')
        if o.filled:ax.text(.01,.02,'Barna: terep; szürke: réteghatárok; kék: talajvíztükör',transform=ax.transAxes,fontsize=8,bbox={'facecolor':'white','alpha':.85,'edgecolor':'none'})
    if o.labels and c is not None:
        ax.clabel(c,inline=True,fontsize=7,fmt='%.2f')
    if o.filled:fig.colorbar(pc,ax=ax,pad=.02,shrink=.82,label=f'Hidraulikus emelkedési magasság [{run.unit}]')
    fig.suptitle('\n'.join(textwrap.wrap(o.title or run.path.parent.name,95))+'\n'+'\n'.join(textwrap.wrap(subtitle,95)),x=.055,ha='left',fontsize=12,fontweight='bold')
    fig.supxlabel(f'{run.labels()[o.index]} | izovonal: {o.interval:g} {run.unit} | {run.path.name}',fontsize=9)
    if gui:
        fig._external_legend=ax.get_legend_handles_labels()
        legend=ax.get_legend()
        if legend is not None:legend.remove()
        fig.set_layout_engine('constrained',rect=(0,0,1,1))
        fig._suptitle.set_fontsize(10)
        fig._supxlabel.set_fontsize(8)
    for spine in ax.spines.values():spine.set_color('#78858c')
    ax.tick_params(labelsize=9)
    return fig

def lake_figure(lake,start=0,size=22):
    fig=Figure(figsize=(11.69,8.27),layout='constrained');ax=fig.add_subplot(111);ax.axis('off')
    rows=lake.data[start:start+size]
    table=ax.table(cellText=[[f'{v:.7g}' for v in r] for r in rows],colLabels=lake.columns,loc='upper center',cellLoc='right')
    table.auto_set_font_size(False);table.set_fontsize(7);table.scale(1,1.8)
    for (r,c),cell in table.get_celld().items():
        cell.set_edgecolor('#d0d9df')
        if r==0:cell.set_facecolor('#244c62');cell.set_text_props(color='white',weight='bold')
        elif r%2==0:cell.set_facecolor('#f0f5f8')
    ax.set_title(f'Mocsárvízszintek – LAKG1\n{lake.path.name} | {start+1}–{start+len(rows)}. adatsor',loc='left',fontsize=13,pad=20)
    fig.supxlabel('A kimenet eredeti oszlopai és időértékei; a kezdeti állapot sora is szerepel.\n'+str(lake.path),fontsize=8)
    return fig

def combined_pdf(run,o,path,include_line=False):
    if run.lake is None:raise ValueError('A közös PDF-hez válaszd ki az adott futtatás LAKG1-fájlját.')
    with PdfPages(path) as pdf:
        for kind in ['map','row','column']+(['line'] if include_line else []):
            fig=draw(run,o,kind);pdf.savefig(fig);fig.clear()
        for start in range(0,len(run.lake.data),22):
            fig=lake_figure(run.lake,start);pdf.savefig(fig);fig.clear()


def period_end_indices(run):
    ends={}
    for i,(_,period) in enumerate(run.records):
        if period not in ends or run.times[i]>=run.times[ends[period]]:ends[period]=i
    return [ends[p] for p in sorted(ends)]


def export_all(run,o,path,include_line=False):
    """One ZIP: period-end PNGs, combined PDF, original lake table and flow summary."""
    from dataclasses import replace
    import tempfile,zipfile
    from openpyxl import Workbook
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);wb=Workbook();ws=wb.active;ws.title='Periódusok'
        ws.append(['Periódus','Idő ['+run.timeunit+']','Mocsárvízszint ['+run.unit+']','Süllyedés [cm]','Objektum','WEL előjeles hozam ['+run.unit+'³/'+run.timeunit+']'])
        kinds=['map','row','column']+(['line'] if include_line else [])
        with PdfPages(root/'Osszes_periodus.pdf') as pdf:
            for index in period_end_indices(run):
                opt=replace(o,index=index);period=run.records[index][1]+1
                for kind in kinds:
                    fig=draw(run,opt,kind);fig.savefig(root/f'P{period}_{kind}.png',dpi=200,bbox_inches='tight');pdf.savefig(fig);fig.clear()
                lake=lake_change(run,index)
                for name,q in flow_rows(run,index) or [('',None)]:
                    ws.append([period,float(run.times[index]),lake.get('current'),lake.get('cm'),name,q])
            if run.lake is not None:
                for start in range(0,len(run.lake.data),22):
                    fig=lake_figure(run.lake,start);pdf.savefig(fig);fig.clear()
                run.lake.csv(root/'LAKG1.csv');run.lake.xlsx(root/'LAKG1.xlsx')
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for column in ws.columns:ws.column_dimensions[column[0].column_letter].width=28
        wb.save(root/'Periodusok_es_vizforgalom.xlsx')
        (root/'Forrasok.json').write_text(json.dumps(run.provenance(),ensure_ascii=False,indent=2),encoding='utf-8')
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.iterdir()):z.write(f,f.name)
