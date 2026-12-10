import unittest,tempfile,csv,json
from pathlib import Path
import numpy as np
import flopy
from flopy.utils.binaryfile import BinaryHeader
from core import Run,Lake,Options,draw,combined_pdf

def fixture(folder):
    p=Path(folder);m=flopy.modflow.Modflow('demo',model_ws=str(p))
    flopy.modflow.ModflowDis(m,nlay=3,nrow=8,ncol=10,nper=3,delr=np.linspace(7,13,10),delc=np.linspace(8,12,8),top=100.,botm=[90,70,0],itmuni=4,lenuni=2,steady=True)
    flopy.modflow.ModflowBas(m,ibound=1,strt=96.)
    flopy.modflow.ModflowLpf(m,laytyp=[1,0,0]);m.write_input()
    y,x=np.mgrid[:8,:10]
    with open(p/'demo.bhd','wb') as f:
        for period in range(3):
            for k in range(3):
                h=BinaryHeader.create(bintype='head',precision='single',kstp=1,kper=period+1,pertim=1.,totim=period+1.,text='HEAD',ncol=10,nrow=8,ilay=k+1)
                h.tofile(f);(96.+x*.06-y*.02+k*.12-period*.07).astype('float32').tofile(f)
    (p/'demo.lakg1').write_text('"GAGE No. 1: Lake No. = 1"\n"DATA: Time Stage(H) Volume"\n0 97 1200\n1 96.1 1100\n2 96.03 1090\n3 96.08 1097\n')
    return p

class TestViewer(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td);r=Run(p/'demo.nam',p/'demo.bhd',p/'demo.lakg1')
            self.assertEqual(r.head(2).shape,(3,8,10));self.assertEqual(len(r.records),3)
            self.assertEqual(r.lake.columns,['Time','Stage(H)','Volume'])
            o=Options(index=1,row=3,column=4,interval=.1,line=((15,15),(80,65)))
            for kind in ['map','row','column','line']:
                fig=draw(r,o,kind);fig.savefig(p/(kind+'.png'));self.assertGreater((p/(kind+'.png')).stat().st_size,5000)
            combined_pdf(r,o,p/'combined.pdf',True);self.assertGreater((p/'combined.pdf').stat().st_size,5000)
            r.lake.csv(p/'lake.csv');r.lake.xlsx(p/'lake.xlsx')
            self.assertIn('Stage(H)',(p/'lake.csv').read_text(encoding='utf-8-sig'))
            self.assertEqual(len(r.provenance()['head']['sha256']),64)
            r.close()
            r=Run(p/'demo.dis',p/'demo.bhd');self.assertEqual(r.unit,'m');r.close()
    def test_bad_geometry(self):
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td)
            m=flopy.modflow.Modflow('wrong',model_ws=td);flopy.modflow.ModflowDis(m,nlay=2,nrow=2,ncol=2);m.write_input()
            with self.assertRaisesRegex(ValueError,'Nem egyező rács'):Run(p/'wrong.dis',p/'demo.bhd')
    def test_lake_bad_rows(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.lakg1';p.write_text('"DATA: Time Stage"\n0 97\n1 96 10\n')
            with self.assertRaises(ValueError):Lake.read(p)
    def test_settings_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td);r=Run(p/'demo.nam',p/'demo.bhd')
            with self.assertRaises(ValueError):draw(r,Options(interval=0))
            with self.assertRaises(ValueError):draw(r,Options(layer=9))
            with self.assertRaises(ValueError):draw(r,Options(interval=1e-8))
            r.close()

    def test_features_and_qhull_free_sections(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td)
            m=flopy.modflow.Modflow.load('demo.nam',model_ws=td,check=False)
            wells={0:[[0,1,1,-10],[0,6,1,-10],[0,4,1,-10]],
                   1:[[0,1,1,-10],[0,6,1,-10],[0,4,1,-10],[0,3,7,-20]],
                   2:[[0,1,1,-10],[0,6,1,-10],[0,4,1,-10],[0,3,7,-20],[0,4,3,3]]}
            flopy.modflow.ModflowWel(m,stress_period_data=wells)
            lake=np.zeros((3,8,10),dtype=int);lake[0,2:5,4:6]=1
            flopy.modflow.ModflowLak(m,lakarr=lake,bdlknc=.001,stages=np.array([96.1]),
                    stage_range=[[90.,100.]],flux_data={i:{0:([0,0,0,0] if i==0 else [0,0,0,0,90,100])} for i in range(3)})
            m.write_input()
            wp=p/'demo.wel';lines=[]
            names={(1,2,2):'Parti_szuresu_kut_1',(1,7,2):'Parti_szuresu_kut_2',
                   (1,5,2):'Parti_szuresu_kut_3',(1,4,8):'ontozoviz_kut',(1,5,4):'Szikkaszto'}
            for l in wp.read_text().splitlines():
                v=l.split()
                try:key=tuple(int(x) for x in v[:3])
                except ValueError:key=None
                if key in names and len(v)>=4:l+=' # Intersected by '+names[key]+' with formula: 1'
                lines.append(l)
            wp.write_text('\n'.join(lines)+'\n')
            r=Run(p/'demo.nam',p/'demo.bhd',p/'demo.lakg1')
            self.assertEqual(len(r.features.catalog),5)
            self.assertEqual(len(r.features.polygons(0)),1)
            self.assertEqual(len(r.features.wells_at(0)),3)
            self.assertEqual(len(r.features.wells_at(2)),5)
            fig=draw(r,Options())
            legend=[t.get_text() for t in fig.axes[0].get_legend().get_texts()]
            self.assertIn('Öntözőkút (inaktív)',legend)
            self.assertIn('Szikkasztó (inaktív)',legend)
            self.assertIn('Mocsár (LAK)',legend)
            # Irregular diagonals, grid corner hits, very short sections, dry cells.
            lines=[((1.,1.),(95.,72.)),((7.,0.),(7.,80.)),((7.,70.),(84.,7.))]
            with patch('matplotlib.tri.Triangulation',side_effect=AssertionError('Qhull must not be used')):
                for line in lines:
                    fig=draw(r,Options(line=line),'line');fig.savefig(p/'section.png')
                for kind in ['row','column']:draw(r,Options(),'row' if kind=='row' else 'column')
            with self.assertRaises(ValueError):draw(r,Options(line=((12.,12.),(12.,12.))),'line')
            r.close()


    def test_reference_change_and_colour_note(self):
        from core import lake_change
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td);r=Run(p/'demo.nam',p/'demo.bhd',p/'demo.lakg1')
            v=lake_change(r,1)
            self.assertAlmostEqual(v['cm'],7.,places=7)
            self.assertAlmostEqual(lake_change(r,0)['cm'],0.)
            fig=draw(r,Options(index=1))
            self.assertTrue(any('7,00 cm' in t.get_text() for a in fig.axes for t in a.texts))
            for filled in [False,True]:
                fig=draw(r,Options(filled=filled),'row')
                notes=[t.get_text() for a in fig.axes for t in a.texts if 'Barna:' in t.get_text()]
                self.assertEqual(bool(notes),filled)
            r.lake.data=r.lake.data[[0,2,3]]
            self.assertIn('referencia',lake_change(r,1)['error'])
            r.close()

if __name__=='__main__':unittest.main()


class TestBatchExport(unittest.TestCase):
    def test_batch_and_active_flows(self):
        import zipfile
        from core import export_all,flow_rows,period_end_indices
        with tempfile.TemporaryDirectory() as td:
            p=fixture(td)
            m=flopy.modflow.Modflow.load('demo.nam',model_ws=td,check=False)
            flopy.modflow.ModflowWel(m,stress_period_data={0:0,1:[[0,1,1,-20]],2:[[0,1,1,-20],[0,2,2,3]]})
            m.write_input()
            r=Run(p/'demo.nam',p/'demo.bhd',p/'demo.lakg1')
            self.assertEqual(flow_rows(r,0),[])
            self.assertEqual(sorted(q for _,q in flow_rows(r,2)),[-20.,3.])
            self.assertEqual(period_end_indices(r),[0,1,2])
            export_all(r,Options(row=3,column=4),p/'all.zip')
            with zipfile.ZipFile(p/'all.zip') as z:
                for period in [1,2,3]:self.assertIn(f'P{period}_map.png',z.namelist())
                self.assertIn('LAKG1.xlsx',z.namelist())
                self.assertIn('Periodusok_es_vizforgalom.xlsx',z.namelist())
            r.close()
