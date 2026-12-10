# FloView

**A0.06 · alfa 06** — magyar nyelvű, Python-alapú grafikus utófeldolgozó
MODFLOW-2005 strukturált DIS-rácsú modellek eredményeihez.

Fejlesztő: **Feigl András**. Az alkalmazás mesterséges intelligencia
segítségével készült. A modell előkészítését és a szimulációt külön
modellezőszoftverben kell elvégezni; a FloView a fájlokat olvassa és az
elkészült eredményeket jeleníti meg, illetve exportálja.

## Fő funkciók

- Színezett alaprajz, izovonalak és feliratok.
- Sor-, oszlop- és két ponttal kijelölt egyedi metszet.
- WEL-kutak, szikkasztók és LAK-víztestek jelölése.
- Aktív WEL-vízkivétel és betáplálás periódusonként, modell szerinti egységben.
- Mocsárvízszint-változás a LAKG1-adatokból, az első periódus végéhez képest.
- A GUI-ban a rajzfülön belül, a rajztól balra külön jelmagyarázat és adatpanel.
  A beállítások a külön kezelősávban maradnak.
- PNG, PDF, SVG, CSV és Excel export; nézetbeállítások JSON-mentése.
- Minden periódus végi alaprajz és metszet, közös PDF és táblázatok egy ZIP-ben.

## Telepítés Windows alatt

Python **3.11 vagy újabb**, Tcl/Tk komponenssel; ajánlott Python 3.11/3.12.

1. Töltsd le és csomagold ki a repót, vagy klónozd.
2. Futtasd a `TELEPITES.bat` fájlt. Internetkapcsolattal helyi `.venv`
   környezetbe telepíti a `requirements.txt` függőségeit.
3. Indítás: `INDITAS.bat`.

A függőségek telepítése után az alkalmazás helyben, offline is használható.

## Kézi indítás Linux / macOS alatt

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

A Pythonhoz működő Tkinter/Tcl/Tk és grafikus kijelző szükséges. Debian/Ubuntu
alatt a Tkintert például a `python3-tk` rendszer-csomag biztosítja.

## Modellfájlok és használat

1. Válaszd ki az adott modell `.nam` fájlját a hivatkozott `.dis` és külső
   bemeneti fájlokkal együtt. Közvetlen `.dis` is használható, de ilyenkor
   hiányozhatnak a BAS/LPF inaktív- és szárazcella-információi.
2. Válaszd ki ugyanazon futtatás `.bhd` / `.hds` bináris vízszintkimenetét.
3. Opcionálisan add meg a kapcsolódó `.lakg1` víztest-kimenetet.
4. Kattints a **Modell betöltése** gombra. Válassz időpontot és modellréteget.
5. A sor és oszlop 1-től számozott. C–C metszethez jelölj ki két különböző
   pontot az alaprajzon; közben az eszköztár nagyítás/eltolás módja legyen kikapcsolva.
6. A beállításokat a **Nézet frissítése** gombbal érvényesítsd.

A BHD nem tartalmaz teljes rácsgeometriát. Minden hivatkozott külső adatfájlnak
elérhetőnek kell maradnia. A méretellenőrzés önmagában nem bizonyítja, hogy
azonos rácsú fájlok ugyanabból a futtatásból származnak.

A WEL és LAK csomagokat a NAM-ból olvassa a program. DIS-betöltésnél az
azonos nevű `.wel` és `.lak` kísérőket próbálja betölteni.
A vízhozamok előírt térfogatáramok, nem az időszakban kivett össztérfogatok.
Az azonos nevű, több cellát elfoglaló WEL-objektumok hozamait összegezi.

## Export

| Művelet | Tartalom |
| --- | --- |
| Aktuális rajz | Kiválasztott állapot újrarajzolva, PNG/PDF/SVG |
| LAKG1 CSV / Excel | Teljes eredeti víztest-adattábla, kezdeti állapottal együtt |
| Rajzok + LAKG1 közös PDF | Kiválasztott állapot alaprajza és metszetei, teljes LAKG1-táblázat |
| Összes periódus + táblázatok ZIP | Minden periódus utolsó mentett állapotának PNG-ábrái, közös PDF, LAKG1 CSV/Excel és periódus/hozam összesítő Excel |
| Nézetbeállítások JSON | Paraméterek és forrásazonosítók; a már betöltött modellre alkalmazható |

Az export a megadott skála- és metszeti beállításokat használja; az eszköztár
kézi zoom/pan állapotát nem veszi át. A PDF és a képfájlok jelmagyarázata és
adatpanelje a GUI-tól eltérő, nyomtatásra szánt elrendezésben jelenik meg.
A közös ZIP a betöltött eredményfájl periódusait dolgozza fel, nem keres
külön forgatókönyveket. Hiányzó LAKG1 esetén a teljes periódus-export
víztest-táblázat nélkül készül el.

## Jelenlegi korlátok

- MODFLOW 6, DISV és DISU nem támogatott.
- A „Mocsár” elnevezés, az egyetlen LAKG1-adatsor kezelése és az első
  periódus végéhez rögzített referencia jelenleg feladatspecifikus.
- A kúttípusok felismerése részben ModelMuse WEL-megjegyzésekre és magyar
  névrészletekre támaszkodik. Név nélkül pozitív WEL-hozam szikkasztójelölést kap.
- A ModelMuse `.mmZLib` projekt közvetlen beolvasása és az erdők megjelenítése nem támogatott.
- A mocsárkontúr LAK-cellákból készül; a metszeti objektumok a metszett cellákat jelölik.
- Az izovonalak cellaértékek interpolált ábrázolásai; a grafika nem növeli a modell
  számítási felbontását. A metszet magassági torzítása állítható.
- Alfa kiadás. Az automatizált és GUI-próbák Linux környezetben futottak;
  Windows alatt külön helyi ellenőrzés javasolt.

## Fejlesztés és ellenőrzés

```sh
python -m unittest -v test_core.py
```

A hét automatizált ellenőrzés szintetikus modelladatokkal vizsgálja többek között
az adatbeolvasást, rajzolást, objektumokat és exportot. Saját modelladatot a repó
nem tartalmaz. A Tkinter-felület kézi/virtuális kijelzős próbája külön ellenőrzés.

Függőségek: FloPy, NumPy, Matplotlib, Shapely és openpyxl.
A Tkinter a Python/rendszer telepítésének része, nem pip-függőség.

Dokumentáció: [FloPy](https://flopy.readthedocs.io/),
[ModelMuse](https://www.usgs.gov/software/modelmuse-a-graphical-user-interface-groundwater-models).

## Licenc

A FloView saját forráskódja és dokumentációja **MIT licenc** alatt érhető el;
lásd [LICENSE](LICENSE). A külső komponensek saját licencei változatlanul
érvényesek; összefoglaló és hivatalos források:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Ez a repó Python-forrásokat tartalmaz. A könyvtárakat a pip külön telepíti;
függőség-binárisokat, EXE-t vagy EXE-készítő parancsfájlt nem tartalmaz.
A FloView önálló projekt; nem a USGS, a MODFLOW, a ModelMuse vagy a FloPy
hivatalos kiadása.
