"""Optional WEL/LAK objects and triangulation-free cross-section contours."""
from pathlib import Path
import re, unicodedata
import numpy as np
import flopy
from shapely.geometry import Polygon
from shapely.ops import unary_union

def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))

class Features:
    def __init__(self,run):
        self.run=run;self.wel=None;self.lak=None;self.names={};self.notes=[]
        self.welpath=None
        g=run.geometry
        if g.suffix.lower()=='.nam':
            available={}
            # shlex posix=False preserves Windows backslashes; quoted filenames supported.
            import shlex
            for l in g.read_text(errors='replace').splitlines():
                try:v=shlex.split(l,comments=True,posix=False)
                except ValueError:continue
                if len(v)>=3:available[v[0].upper()]=g.parent/v[2].strip('"\'')
            for name in ['WEL','LAK']:
                if name not in available:continue
                try:
                    m=flopy.modflow.Modflow.load(g.name,model_ws=str(g.parent),load_only=['DIS',name],check=False,forgive=True,verbose=False)
                    pkg=m.get_package(name)
                    if pkg is None:raise ValueError('A csomag betöltése nem sikerült.')
                    if name=='WEL':self.wel=pkg;self.welpath=available[name]
                    else:self.lak=pkg
                except Exception as e:self.notes.append(f'{name}-objektumok nem olvashatók: {e}')
        else:
            # Same-stem companions only; never choose an arbitrary scenario's package.
            for name,loader in [('WEL',flopy.modflow.ModflowWel),('LAK',flopy.modflow.ModflowLak)]:
                p=g.with_suffix('.'+name.lower())
                if not p.exists():continue
                try:
                    pkg=loader.load(str(p),run.model)
                    if name=='WEL':self.wel=pkg;self.welpath=p
                    else:self.lak=pkg
                except Exception as e:self.notes.append(f'{name}-objektumok nem olvashatók: {e}; próbáld a NAM-betöltést.')
        if self.welpath is not None:
            for l in self.welpath.read_text(errors='replace').splitlines():
                m=re.search(r'Intersected by\s+(.+?)\s+with formula:',l,flags=re.I)
                vals=l.split('#',1)[0].split()
                if m and len(vals)>=4:
                    try:self.names[tuple(int(v)-1 for v in vals[:3])]=m.group(1).strip()
                    except ValueError:pass
        self.catalog={};self.lake_cache={};self.polygon_cache={}
        if self.wel is not None:
            for per in range(run.model.dis.nper):
                for key,q in self.wells_at(per).items():
                    self.catalog.setdefault(key,{'name':self.names.get(key,''),'flows':[]})['flows'].append(q)
        if self.wel is None:self.notes.append('Nincs olvasható WEL: a kutak/szikkasztó jelölése nem áll rendelkezésre.')
        if self.lak is None:self.notes.append('Nincs olvasható LAK: a LAKG1 önmagában nem tartalmaz mocsárkontúrt.')

    def wells_at(self,period):
        if self.wel is None:return {}
        records=self.wel.stress_period_data[period]
        if records is None or isinstance(records,(int,np.integer)):return {}
        result={}
        for r in records:
            key=tuple(int(r[c]) for c in ['k','i','j']);result[key]=result.get(key,0.)+float(r['flux'])
        return result

    def well_style(self,key):
        item=self.catalog[key];name=item['name'];n=normalized(name)
        if 'szikk' in n or (not name and any(q>0 for q in item['flows'])):
            return 'Szikkasztó','#23965d','s'
        if 'parti' in n or 'part' in n:return 'Parti szűrésű kút','#194e88','o'
        if 'ontoz' in n:return 'Öntözőkút','#c73932','^'
        return (name or 'Vízkivételi kút'),'#92539e','o'

    def lake_array(self,period):
        if period not in self.lake_cache:
            a=None
            if self.lak is not None:
                try:a=np.asarray(self.lak.lakarr[period].array,dtype=int)
                except Exception as e:self.notes.append(f'LAK {period+1}. periódus: {e}')
            self.lake_cache[period]=a
        return self.lake_cache[period]

    def polygons(self,period):
        if period in self.polygon_cache:return self.polygon_cache[period]
        a=self.lake_array(period);result=[]
        if a is not None:
            top=a.max(axis=0)
            for id in np.unique(top[top>0]):
                parts=[Polygon(self.run.grid.get_cell_vertices(int(i),int(j))) for i,j in np.argwhere(top==id)]
                geom=unary_union(parts)
                geoms=[geom] if geom.geom_type=='Polygon' else list(geom.geoms)
                result.extend((int(id),g) for g in geoms if g.geom_type=='Polygon')
        self.polygon_cache[period]=result;return result

    def map(self,ax,period,labels=True):
        seen=set()
        for id,poly in self.polygons(period):
            x,y=poly.exterior.xy
            label='Mocsár (LAK)' if 'lake' not in seen else '_nolegend_'
            from shapely.plotting import patch_from_polygon
            ax.add_patch(patch_from_polygon(poly,facecolor='#9edfee',alpha=.8,edgecolor='#147e9a',lw=1.5,zorder=6,label=label))
            for ring in poly.interiors:
                xx,yy=ring.xy;ax.plot(xx,yy,color='#147e9a',lw=.8,zorder=7)
            if labels:
                c=poly.representative_point();ax.annotate('Mocsár' if id==1 else f'Mocsár {id}',(c.x,c.y),ha='center',fontsize=8,fontweight='bold',zorder=10,bbox={'facecolor':'white','edgecolor':'none','alpha':.8})
            seen.add('lake')
        flows=self.wells_at(period)
        for key in self.catalog:
            k,i,j=key;title,color,marker=self.well_style(key);q=flows.get(key,0.);active=abs(q)>1e-12
            x=self.run.grid.xcellcenters[i,j];y=self.run.grid.ycellcenters[i,j]
            legend=title+(' (inaktív)' if not active else '')
            ax.scatter([x],[y],s=65,marker=marker,edgecolor=color,facecolor=color if active else 'white',linewidth=1.5,zorder=12,label=legend if legend not in seen else '_nolegend_');seen.add(legend)
            if labels:
                name=self.catalog[key]['name']
                suffix=''
                if title=='Parti szűrésű kút':
                    match=re.search(r'(\d+)$',name)
                    suffix=' '+(match.group(1) if match else str(sum(1 for kk in self.catalog if kk<=key and self.well_style(kk)[0]==title)))
                text=title+suffix+(' (inaktív)' if not active else '')
                ax.annotate(text,(x,y),xytext=(7,8),textcoords='offset points',fontsize=8,zorder=13,bbox={'facecolor':'white','edgecolor':'none','alpha':.8})

    def section(self,ax,view,period,labels=True,time=None):
        nrow,ncol=self.run.grid.nrow,self.run.grid.ncol
        flows=self.wells_at(period);seen=set()
        for key in self.catalog:
            k,i,j=key;node=(k*nrow+i)*ncol+j
            if node not in view.projpts:continue
            pts=np.asarray(view.projpts[node]);x=pts[:,0].mean();z=pts[:,1].max()
            title,color,marker=self.well_style(key);active=abs(flows.get(key,0))>1e-12
            ax.scatter([x],[z],s=55,marker=marker,edgecolor=color,facecolor=color if active else 'white',zorder=15,label=title if title not in seen else '_nolegend_');seen.add(title)
            if labels:ax.annotate(title+(' (inaktív)' if not active else ''),(x,z),xytext=(4,-14),textcoords='offset points',fontsize=7,zorder=15,bbox={'facecolor':'white','edgecolor':'none','alpha':.8})
        lake=self.lake_array(period)
        if lake is not None:
            hits=[]
            for node,pts in view.projpts.items():
                k,rem=divmod(node,nrow*ncol);i,j=divmod(rem,ncol)
                if lake[k,i,j]>0:
                    pts=np.asarray(pts);hits.append((pts[:,0].min(),pts[:,0].max(),pts[:,1].max()))
            stage=None
            if self.run.lake is not None and time is not None:
                match=re.search(r'Lake No\.\s*=\s*(\d+)',self.run.lake.title,re.I)
                lake_id=int(match.group(1)) if match else None
                found=np.flatnonzero(np.isclose(self.run.lake.data[:,0],time,rtol=1e-6,atol=1e-7))
                ids=np.unique(lake[lake>0])
                if len(found) and len(ids)==1 and (lake_id is None or lake_id==ids[0]):
                    stage=float(self.run.lake.data[found[-1],1])
            if stage is not None:hits=[(a,b,stage) for a,b,z in hits]
            for a,b,z in hits:
                ax.plot([a,b],[z,z],color='#147e9a',lw=4,zorder=14,label=('Mocsár (LAKG1-vízszint)' if stage is not None else 'LAK-cellák felső határa') if 'lake' not in seen else '_nolegend_');seen.add('lake')
            if hits and labels:
                a,b,z=hits[len(hits)//2];ax.annotate('Mocsár',((a+b)/2,z),xytext=(0,-25),textcoords='offset points',ha='center',fontsize=8,zorder=16,bbox={'facecolor':'white','edgecolor':'none','alpha':.8})
        if seen:ax.legend(loc='lower right',fontsize=7,framealpha=.95)

def section_contours(ax,view,a,levels,**kwargs):
    """Use ordered chainage × layer arrays; no Delaunay/Qhull triangulation.

    Exact cell intersections come from FloPy. Zero-width slivers are discarded.
    No jitter or invented head values are added to the model output.
    """
    nlay,nrow,ncol=a.shape;nc=nrow*ncol
    spans=[];edges=[]
    spanlength=max((max(x for x,z in pts) for pts in view.projpts.values()),default=1.)
    tolerance=max(spanlength,1.)*1e-10
    for node,poly in view.projpts.items():
        pts=np.asarray(poly,dtype=float);left=float(pts[:,0].min());right=float(pts[:,0].max())
        if right-left<=tolerance:continue
        k=int(node)//nc
        val=a.ravel()[node]
        zlo=float(pts[:,1].min());zhi=float(pts[:,1].max())
        if not np.ma.is_masked(val):zhi=min(zhi,float(val))
        spans.append((k,left,right,zlo,zhi,val));edges.extend([left,right])
    if not spans:return None
    edges=np.sort(np.asarray(edges));edges=edges[np.r_[True,np.diff(edges)>tolerance]]
    x=(edges[:-1]+edges[1:])/2
    if len(x)<2:return None
    values=np.ma.masked_all((nlay,len(x)));z=np.zeros((nlay,len(x)))
    lower=np.zeros((nlay,len(x)));upper=np.zeros((nlay,len(x)))
    for k in range(nlay):
        candidates=[(lo+hi)/2 for kk,_,_,lo,hi,v in spans if kk==k and np.isfinite(lo+hi)]
        z[k,:]=np.median(candidates) if candidates else 0.
    for k,left,right,zlo,zhi,val in spans:
        idx=(x>=left-tolerance)&(x<=right+tolerance)
        if not np.isfinite(zlo+zhi) or zhi<=zlo or np.ma.is_masked(val):continue
        z[k,idx]=(zlo+zhi)/2;lower[k,idx]=zlo;upper[k,idx]=zhi;values[k,idx]=float(val)
    if values.count()<2:return None
    if nlay==1:
        values=np.ma.repeat(values,2,axis=0);z=np.vstack([lower[0],upper[0]])
    # Masked columns retain finite geometric coordinates for Matplotlib's regular contour API.
    if np.ma.max(values)-np.ma.min(values)<1e-12:return None
    X=np.broadcast_to(x,z.shape)
    return ax.contour(X,z,values,levels=levels,**kwargs)
