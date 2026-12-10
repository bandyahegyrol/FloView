"""Hungarian desktop GUI. Run with Python 3.11+ and the supplied requirements."""
import sys, traceback, json, queue, threading, copy
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from dataclasses import asdict
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from core import Run, Options, draw, combined_pdf, export_all, number

class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title('FloView A0.06 — alfa 06');self.geometry('1600x1000');self.minsize(1000,700)
        self.run=None;self.busy=False;self.messages=queue.Queue();self.pending_points=[];self.pick=False;self.line=None
        self.variables={};self.plots={};self.rendered={};self.kind='map'
        self.configure(bg='#eef2f5');style=ttk.Style(self)
        if 'clam' in style.theme_names():style.theme_use('clam')
        style.configure('TButton',padding=(8,5));style.configure('TLabel',font=('Segoe UI',10));style.configure('TLabelframe.Label',font=('Segoe UI',10,'bold'))
        title=tk.Frame(self,bg='#17384b');title.pack(fill='x')
        tk.Label(title,text='FloView A0.06',font=('Segoe UI',15,'bold'),bg='#17384b',fg='white').pack(side='left',padx=12,pady=4)
        tk.Label(title,text='Alaprajz  /  metszetek  /  mocsárvízszintek',font=('Segoe UI',11),bg='#17384b',fg='#ccdae3').pack(side='left',padx=18)
        sources=ttk.LabelFrame(self,text='1. Az adott futtatás fájljai');sources.pack(fill='x',padx=12,pady=8)
        for row,(key,label,ext) in enumerate([('geometry','Rácsgeometria (.nam / .dis)','*.nam *.dis'),('head','Vízszintek (.bhd / .hds)','*.bhd *.hds *.hed *.bin'),('lake','Mocsár (.lakg1, opcionális)','*.lakg1 *.gage *.gag')]):
            v=tk.StringVar();self.variables[key]=v;ttk.Label(sources,text=label).grid(row=row,column=0,sticky='w',padx=7,pady=2)
            ttk.Entry(sources,textvariable=v).grid(row=row,column=1,sticky='ew',padx=5)
            ttk.Button(sources,text='Tallózás...',command=lambda k=key,e=ext:self.browse(k,e)).grid(row=row,column=2,padx=5)
        sources.columnconfigure(1,weight=1)
        self.loadbutton=ttk.Button(sources,text='Modell betöltése',command=self.load);self.loadbutton.grid(row=0,column=3,rowspan=2,padx=8)
        ttk.Button(sources,text='Súgó',command=self.help).grid(row=2,column=3,padx=8)
        self.status=tk.StringVar(value='Válaszd ki a futtatás rácsgeometriáját és vízszintkimenetét.');ttk.Label(self,textvariable=self.status,wraplength=1250).pack(side='bottom',fill='x',padx=14,pady=7)
        body=ttk.Panedwindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=12,pady=3)
        # Scrollable sidebar keeps all controls reachable on small laptop displays.
        side=ttk.Frame(body,width=285);body.add(side,weight=0)
        sc=tk.Canvas(side,width=285,highlightthickness=0,bg='#eef2f5');sb=ttk.Scrollbar(side,orient='vertical',command=sc.yview)
        sb.pack(side='right',fill='y');sc.pack(side='left',fill='both',expand=True);sc.configure(yscrollcommand=sb.set)
        inner=ttk.Frame(sc);sc.create_window((0,0),window=inner,anchor='nw');inner.bind('<Configure>',lambda e:sc.configure(scrollregion=sc.bbox('all')))
        self.side=inner
        self.box('2. Eredmény és metszet')
        self.combo('record','Időpont / periódus',[],width=30)
        for k,t in [('layer','Réteg (1-től)'),('row','A-A metszet: sor (1-től)'),('column','B-B metszet: oszlop (1-től)')]:self.entry(k,t,'1')
        ttk.Button(self.boxframe,text='C-C: két pont az alaprajzon',command=self.start_pick).pack(fill='x',padx=6,pady=4)
        self.linelabel=ttk.Label(self.boxframe,text='Egyedi metszet nincs megadva.',wraplength=255);self.linelabel.pack(padx=6)
        self.box('3. Rajzi beállítások')
        for k,t,v in [('title','Ábra címe',''),('interval','Izovonal lépésköze','0.1'),('minimum','Skála minimum (üres: automatikus)',''),('maximum','Skála maximum (üres: automatikus)',''),('exaggeration','Metszet magassági torzítása','5'),('zmin','Metszet alsó magassága (opcionális)',''),('zmax','Metszet felső magassága (opcionális)','')]:self.entry(k,t,v)
        self.combo('cmap','Színskála',['viridis','terrain','cividis','Blues','turbo','RdYlBu_r'],value='viridis')
        for k,t,v in [('filled','Színezett háttér',True),('labels','Izovonalfeliratok',True),('grid','Számítási rácsháló',False),('objects','Mocsár, kutak és szikkasztó',True),('objectlabels','Objektumfeliratok',True)]:
            x=tk.BooleanVar(value=v);self.variables[k]=x;ttk.Checkbutton(self.boxframe,text=t,variable=x).pack(anchor='w',padx=6,pady=2)
        self.box('4. Koordináták (betöltéskor)')
        for k,t,v in [('xoff','Bal alsó sarok X','0'),('yoff','Bal alsó sarok Y','0'),('rotation','Rács elforgatása [°]','0')]:self.entry(k,t,v)
        self.box('5. Megjelenítés és export')
        for label,cmd in [('Összes periódus + táblázatok ZIP...',self.export_all_periods),('Nézet frissítése',self.refresh),('Aktuális rajz mentése...',self.export_image),('LAKG1 CSV / Excel...',self.export_lake),('Rajzok + LAKG1 közös PDF...',self.export_pdf),('Nézetbeállítások mentése...',self.save_settings),('Nézetbeállítások betöltése...',self.read_settings)]:ttk.Button(self.boxframe,text=label,command=cmd).pack(fill='x',padx=6,pady=3)
        self.notebook=ttk.Notebook(body);body.add(self.notebook,weight=1)
        self.tabs={};self.info_panels={}
        for kind,name in [('map','Alaprajz'),('row','A-A sormetszet'),('column','B-B oszlopmetszet'),('line','C-C egyedi metszet')]:
            frame=ttk.Frame(self.notebook);self.notebook.add(frame,text=name);self.tabs[str(frame)]=kind
            # Information belongs to the view, separate from the settings sidebar.
            info=ttk.Frame(frame,width=270);info.pack(side='left',fill='y',padx=(4,8))
            info.pack_propagate(False)
            isc=tk.Canvas(info,width=260,highlightthickness=0)
            isb=ttk.Scrollbar(info,orient='vertical',command=isc.yview)
            isb.pack(side='right',fill='y');isc.pack(side='left',fill='both',expand=True)
            isc.configure(yscrollcommand=isb.set)
            contents=ttk.Frame(isc);isc.create_window((0,0),window=contents,anchor='nw')
            contents.bind('<Configure>',lambda e,c=isc:c.configure(scrollregion=c.bbox('all')))
            legendbox=ttk.LabelFrame(contents,text='Jelmagyarázat – aktuális nézet')
            legendbox.pack(fill='x',pady=4)
            legendfigure=Figure(figsize=(2.5,1.8),dpi=100)
            legendcanvas=FigureCanvasTkAgg(legendfigure,master=legendbox)
            legendcanvas.get_tk_widget().pack(fill='x')
            infotext=tk.StringVar(value='A modell betöltése után itt láthatók az adatok.')
            ttk.Label(contents,textvariable=infotext,wraplength=245,justify='left').pack(fill='x',padx=4,pady=8)
            self.info_panels[kind]=(legendfigure,legendcanvas,infotext)
            plotframe=ttk.Frame(frame);plotframe.pack(side='left',fill='both',expand=True)
            fig=Figure(figsize=(10.5,7.2),layout='constrained');canvas=FigureCanvasTkAgg(fig,master=plotframe)
            toolbar=NavigationToolbar2Tk(canvas,plotframe,pack_toolbar=False);toolbar.pack(side='bottom',fill='x');canvas.get_tk_widget().pack(fill='both',expand=True)
            if kind=='map':canvas.mpl_connect('button_press_event',self.clicked)
            self.plots[kind]=(fig,canvas)
        lf=ttk.Frame(self.notebook);self.notebook.add(lf,text='LAKG1 táblázat');self.tabs[str(lf)]='lake'
        self.tree=ttk.Treeview(lf,show='headings');ys=ttk.Scrollbar(lf,orient='vertical',command=self.tree.yview);xs=ttk.Scrollbar(lf,orient='horizontal',command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);ys.pack(side='right',fill='y');xs.pack(side='bottom',fill='x');self.tree.pack(fill='both',expand=True)
        self.notebook.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.protocol('WM_DELETE_WINDOW',self.on_close);self.after(100,self.poll)

    def box(self,title):
        self.boxframe=ttk.LabelFrame(self.side,text=title);self.boxframe.pack(fill='x',padx=4,pady=5)
    def entry(self,k,label,value):
        ttk.Label(self.boxframe,text=label).pack(anchor='w',padx=6,pady=(4,0));v=tk.StringVar(value=value);self.variables[k]=v
        ttk.Entry(self.boxframe,textvariable=v,width=31).pack(fill='x',padx=6,pady=2)
    def combo(self,k,label,values,value='',width=28):
        ttk.Label(self.boxframe,text=label).pack(anchor='w',padx=6,pady=(4,0));v=tk.StringVar(value=value);self.variables[k]=v
        cb=ttk.Combobox(self.boxframe,textvariable=v,values=values,state='readonly',width=width);cb.pack(fill='x',padx=6,pady=2)
        if k=='record':
            self.recordbox=cb
            cb.bind('<<ComboboxSelected>>',lambda event:self.refresh())
    def get(self,k):return self.variables[k].get()
    def error(self,e):
        self.status.set('Hiba: '+str(e));messagebox.showerror('FloView',str(e),parent=self)
    def browse(self,k,ext):
        file=filedialog.askopenfilename(parent=self,title='Fájl kiválasztása',filetypes=[('Modellfájl',ext),('Minden fájl','*.*')])
        if not file:return
        self.variables[k].set(file)
        if k=='head':
            # Clear former lake association on every head change.
            self.variables['lake'].set('');p=Path(file)
            exact=p.with_suffix('.lakg1')
            if exact.is_file():self.variables['lake'].set(str(exact))
            if not self.get('geometry'):
                for ext in ['.nam','.dis']:
                    candidate=p.with_suffix(ext)
                    if candidate.is_file():self.variables['geometry'].set(str(candidate));break
    def load(self):
        if self.busy:return
        try:
            if not self.get('geometry') or not self.get('head'):raise ValueError('Válassz rácsgeometriát és vízszintfájlt.')
            args=(self.get('geometry'),self.get('head'),self.get('lake') or None,number(self.get('xoff')),number(self.get('yoff')),number(self.get('rotation')))
            if args[2] and Path(args[2]).parent!=Path(args[1]).parent:
                if not messagebox.askyesno('LAKG1 kapcsolat','A LAKG1 másik könyvtárban van. Biztosan ehhez a futtatáshoz tartozik?',parent=self):return
            self.busy=True;self.loadbutton.configure(state='disabled');self.status.set('Modell és eredmények betöltése...')
            def worker():
                try:self.messages.put(('ok',Run(*args)))
                except Exception as e:self.messages.put(('error',str(e)))
            threading.Thread(target=worker,daemon=True).start()
        except Exception as e:self.error(e)
    def poll(self):
        try:
            kind,value=self.messages.get_nowait();self.busy=False;self.loadbutton.configure(state='normal')
            if kind=='error':self.error(value)
            else:
                if self.run:self.run.close()
                self.run=value;self.rendered={};self.line=None;self.pick=False;self.linelabel.configure(text='Egyedi metszet nincs megadva.')
                self.recordbox.configure(values=value.labels());self.variables['record'].set(value.labels()[0])
                for k,v in [('layer',1),('row',(value.model.dis.nrow+1)//2),('column',(value.model.dis.ncol+1)//2)]:self.variables[k].set(str(v))
                self.populate_lake();self.notebook.select(0);self.refresh()
                messagebox.showinfo('Betöltés kész',f'Rács: {value.grid.nlay} réteg × {value.grid.nrow} sor × {value.grid.ncol} oszlop\nHosszegység: {value.unit}; időegység: {value.timeunit}\n\n'+'\n\n'.join(value.notes),parent=self)
        except queue.Empty:pass
        self.after(100,self.poll)
    def populate_lake(self):
        self.tree.delete(*self.tree.get_children())
        lake=self.run.lake
        if lake is None:self.tree.configure(columns=['info']);self.tree.heading('info',text='Nincs LAKG1 betöltve');return
        cols=[str(i) for i in range(len(lake.columns))];self.tree.configure(columns=cols)
        for i,col in zip(cols,lake.columns):self.tree.heading(i,text=col);self.tree.column(i,width=max(130,len(col)*9),anchor='e',stretch=False)
        for row in lake.data:self.tree.insert('', 'end',values=[f'{v:.10g}' for v in row])
    def options(self):
        if not self.run:raise ValueError('Előbb tölts be egy modellt.')
        kwargs={}
        for k in ['interval','exaggeration']:kwargs[k]=number(self.get(k))
        for k in ['minimum','maximum','zmin','zmax']:kwargs[k]=number(self.get(k)) if self.get(k).strip() else None
        for k in ['layer','row','column']:kwargs[k]=int(self.get(k))-1
        kwargs['index']=self.run.labels().index(self.get('record'))
        for k in ['cmap','filled','grid','labels','title','objects','objectlabels']:kwargs[k]=self.get(k)
        return Options(**kwargs,line=self.line)
    def tab_changed(self,event=None):
        self.kind=self.tabs.get(self.notebook.select(),'map')
        if self.run and self.kind!='lake':self.refresh()
    def refresh(self):
        if self.busy:return
        try:
            if self.kind=='lake':return
            o=self.options()
            if self.kind=='line' and not self.line:
                fig,canvas=self.plots['line'];fig.clear();ax=fig.add_subplot(111);ax.axis('off');ax.text(.5,.5,'Az alaprajzon jelölj ki két metszeti végpontot.',ha='center');canvas.draw();return
            # Render into a new figure. On error the old, correctly labelled view remains intact.
            fig=draw(self.run,o,self.kind,fig=self.plots[self.kind][0],gui=True)
            self.update_side_info(fig,o)
            self.show_figure(self.kind,fig)
            self.rendered[self.kind]=asdict(o)
            self.status.set(f'{self.run.path} | {self.run.labels()[o.index]} | LAKG1: {self.run.lake.path.name if self.run.lake else "nincs"}')
        except Exception as e:self.error(e)
    def update_side_info(self,fig,o):
        from core import lake_change,flow_rows
        legendfigure,legendcanvas,infotext=self.info_panels[self.kind]
        handles,labels=getattr(fig,'_external_legend',([],[]))
        legendfigure.clear()
        if handles:
            legendfigure.legend(handles,labels,loc='center left',fontsize=8,frameon=False)
        legendcanvas.get_tk_widget().configure(height=max(70,len(labels)*21+16))
        legendcanvas.draw()
        v=lake_change(self.run,o.index)
        lines=[self.run.labels()[o.index]]
        if 'error' not in v:
            lines += [f"Mocsár: {v['current']:.5f} {self.run.unit}",
                      f"Referencia (1. periódus vége): {v['reference']:.5f} {self.run.unit}",
                      f"Vízszintcsökkenés: {v['cm']:.2f} cm"]
        else:lines += [v['error']]
        unit=f'{self.run.unit}³/{self.run.timeunit}'
        lines += ['','Aktív WEL-vízforgalom:']
        for name,q in flow_rows(self.run,o.index):
            lines += [name.replace('_',' '),('Kivétel' if q<0 else 'Betáplálás')+f': {abs(q):.6g} {unit}']
        if self.run.features.wel is None:lines+=['Nincs olvasható WEL-adat.']
        elif not flow_rows(self.run,o.index):lines+=['Nincs aktív kút / szikkasztó.']
        infotext.set('\n'.join(lines))

    def show_figure(self,kind,fig):
        previous,canvas=self.plots[kind]
        w,h=canvas.get_tk_widget().winfo_width(),canvas.get_tk_widget().winfo_height()
        fig.set_size_inches(w/fig.dpi,h/fig.dpi,forward=False)
        fig._canvas_callbacks=previous._canvas_callbacks
        fig.set_canvas(canvas);canvas.figure=fig;self.plots[kind]=(fig,canvas)
        if canvas.toolbar:canvas.toolbar.update()
        canvas._tkphoto.configure(width=w,height=h)
        canvas._tkphoto.blank()
        canvas._tkcanvas.delete('all')
        canvas._tkcanvas_image_region=canvas._tkcanvas.create_image(w/2,h/2,image=canvas._tkphoto)
        fig.set_facecolor('white')
        canvas.draw()
        if previous is not fig:previous.clear()
    def start_pick(self):
        if not self.run:self.error('Előbb tölts be egy modellt.');return
        self.notebook.select(0);self.pending_points=[];self.pick=True;self.status.set('Kattints az alaprajzon a C-C metszet kezdő-, majd végpontjára (bal egérgomb).')
    def clicked(self,event):
        if not self.pick or event.button!=1 or event.xdata is None:return
        fig,canvas=self.plots['map']
        if not fig.axes or event.inaxes is not fig.axes[0]:return
        if canvas.toolbar and canvas.toolbar.mode:return
        x,y=float(event.xdata),float(event.ydata)
        try:
            row,col=self.run.grid.intersect(x,y,local=False)
            if not (0<=row<self.run.grid.nrow and 0<=col<self.run.grid.ncol):return
        except Exception:return
        self.pending_points.append((x,y))
        if len(self.pending_points)==1:self.status.set('Most kattints a C-C metszet végpontjára.');return
        if self.pending_points[0]==self.pending_points[1]:self.pending_points.pop();return
        self.line=tuple(self.pending_points);self.pick=False;self.linelabel.configure(text=f'C-C: ({self.line[0][0]:.1f}; {self.line[0][1]:.1f}) -> ({x:.1f}; {y:.1f})');self.refresh();self.notebook.select(3)
    def export_image(self):
        try:
            if self.kind=='lake':raise ValueError('A táblázatot a CSV / Excel vagy a közös PDF gombbal mentsd.')
            o=self.options();out=filedialog.asksaveasfilename(parent=self,defaultextension='.png',initialfile=f'{self.run.path.stem}_{self.kind}_P{self.run.records[o.index][1]+1}',filetypes=[('PNG kép','*.png'),('PDF rajz','*.pdf'),('SVG vektorgrafika','*.svg')])
            if not out:return
            # Export uses its own figure and the established PDF/image layout.
            fig=draw(self.run,o,self.kind)
            fig.savefig(out,dpi=300,facecolor='white',bbox_inches='tight')
            fig.clear()
            self.status.set('Rajz elmentve: '+out)
        except Exception as e:self.error(e)
    def export_lake(self):
        try:
            if not self.run or not self.run.lake:raise ValueError('Nincs betöltött LAKG1-táblázat.')
            out=filedialog.asksaveasfilename(parent=self,defaultextension='.xlsx',initialfile=self.run.path.stem+'_LAKG1',filetypes=[('Excel munkafüzet','*.xlsx'),('CSV táblázat','*.csv')])
            if out:
                if Path(out).suffix.lower()=='.xlsx':self.run.lake.xlsx(out)
                else:self.run.lake.csv(out)
                self.status.set('Táblázat elmentve: '+out)
        except Exception as e:self.error(e)
    def export_pdf(self):
        try:
            o=self.options()
            if not self.run.lake:raise ValueError('A közös PDF-hez töltsd be az adott futtatás LAKG1-fájlját.')
            out=filedialog.asksaveasfilename(parent=self,defaultextension='.pdf',initialfile=self.run.path.stem+'_rajzok_es_LAKG1',filetypes=[('PDF dokumentum','*.pdf')])
            if not out:return
            combined_pdf(self.run,o,out,include_line=self.line is not None)
            self.status.set('Közös PDF elmentve: '+out)
        except Exception as e:self.error(e)
    def export_all_periods(self):
        try:
            o=self.options()
            out=filedialog.asksaveasfilename(parent=self,defaultextension='.zip',initialfile=self.run.path.stem+'_osszes_periodus',filetypes=[('ZIP csomag','*.zip')])
            if not out:return
            export_all(self.run,o,out,include_line=self.line is not None)
            self.status.set('Minden periódus és táblázat elmentve: '+out)
        except Exception as e:self.error(e)
    def save_settings(self):
        try:
            o=self.options();out=filedialog.asksaveasfilename(parent=self,defaultextension='.json',filetypes=[('Nézetbeállítás','*.json')])
            if out:
                data={'options':asdict(o),'sources':{k:self.get(k) for k in ['geometry','head','lake','xoff','yoff','rotation']},'provenance':self.run.provenance()}
                Path(out).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');self.status.set('Beállítások elmentve: '+out)
        except Exception as e:self.error(e)
    def read_settings(self):
        try:
            if not self.run:raise ValueError('Előbb töltsd be a kívánt futtatást. A nézetbeállítások a már betöltött modellre alkalmazódnak.')
            path=filedialog.askopenfilename(parent=self,filetypes=[('Nézetbeállítás','*.json')])
            if not path:return
            data=json.loads(Path(path).read_text(encoding='utf-8'));opts=data['options'];opts.pop('forest',None);current=Options(**opts)
            # Validate before touching widgets; index must exist in the current run.
            if not 0<=current.index<len(self.run.records):raise ValueError('A beállítás időpontja nincs a betöltött modellben.')
            for k,v in opts.items():
                if k=='index':self.variables['record'].set(self.run.labels()[v])
                elif k=='line':
                    self.line=tuple(map(tuple,v)) if v else None
                    self.linelabel.configure(text=('C-C: '+str(self.line)) if self.line else 'Egyedi metszet nincs megadva.')
                elif k in self.variables:self.variables[k].set(str(v+1) if k in ['layer','row','column'] else '' if v is None else v)
            self.refresh()
        except Exception as e:self.error(e)
    def help(self):
        messagebox.showinfo('Használat',
            '1. Válaszd ki a lefutott MODFLOW-2005 modell .nam vagy .dis fájlját.\n'
            '2. Válaszd ki ugyanezen futtatás .bhd/.hds vízszintfájlját és .lakg1 táblázatát.\n'
            '3. Modell betöltése; majd időpont, réteg, sor és oszlop kiválasztása.\n'
            '4. A nézet frissítése után ments PNG/PDF/SVG rajzot. A közös PDF az alaprajzot, két metszetet és a teljes LAKG1-táblázatot tartalmazza.\n\n'
            'A .dis minden OPEN/CLOSE vagy EXTERNAL hivatkozásának fájlja is legyen elérhető. EXTERNAL adatokhoz .nam használata ajánlott.\n'
            'A .mmZLib önmagában nem olvasható: a ModelMuse-ból exportált MODFLOW-bemenetek szükségesek.\n'
            'A koordináták alapból lokálisak (bal alsó sarok 0,0). EOV/adott koordináta-rendszer esetén add meg a tényleges eltolást és elforgatást.\n'
            'Metszet: a színezés és izovonal a hidraulikus emelkedési magasság. A kék görbe a legfelső érvényes réteg talajvíztükre.\n'
            'A mocsárkontúr a LAK, a kutak és szikkasztó a WEL csomagból származnak. Ezekhez NAM betöltés javasolt. Inaktív kutak üres jelölést kapnak. Metszeten csak a ténylegesen metszett cellák objektumai jelennek meg.\n'
            'A program olvas és exportál, a modellt nem futtatja újra. Részletek: README.md.',parent=self)
    def on_close(self):
        if self.run:self.run.close()
        self.destroy()

if __name__=='__main__':
    App().mainloop()
