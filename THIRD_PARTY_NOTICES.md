# Külső komponensek és licencek

A FloView LICENSE fájlja a projekt saját forráskódjára és dokumentációjára
vonatkozik. Nem licenceli át a külön telepített külső összetevőket.
A repó nem tartalmazza ezek forrásait, wheeljeit vagy binárisait.

## Közvetlen függőségek

| Komponens | Licenc | Hivatalos forrás |
| --- | --- | --- |
| FloPy | CC0-1.0 | https://github.com/modflowpy/flopy és https://pypi.org/project/flopy/ |
| NumPy | BSD-3-Clause; a bináris kiadások további komponenseket is tartalmazhatnak | https://numpy.org/doc/stable/license.html |
| Matplotlib | Saját, PSF-alapú Matplotlib licenc és mellékelt komponenslicencek | https://matplotlib.org/stable/project/license.html |
| Shapely | BSD-3-Clause | https://github.com/shapely/shapely és https://shapely.readthedocs.io/ |
| openpyxl | MIT | https://openpyxl.readthedocs.io/en/stable/ és https://pypi.org/project/openpyxl/ |

## Futásidejű és közvetett összetevők

- Python: PSF licenc és a Python-kiadásban felsorolt további feltételek;
  https://docs.python.org/3/license.html.
- Tkinter a Python része; a Tcl/Tk futtatókörnyezet saját licencekkel érkezik:
  https://www.tcl-lang.org/software/tcltk/license.html.
- A Shapely GEOS-t használ. A GEOS LGPL 2.1 licencű;
  https://libgeos.org/ és https://github.com/libgeos/geos/blob/main/COPYING.
- A pip további függőségeket telepíthet (például pandas, Pillow, contourpy,
  fonttools, python-dateutil és et-xmlfile). Ezekre saját licenceik vonatkoznak.
  A pontos lista a választott verzióktól és platformtól függ.

A függőséglista a requirements.txt-ben található. Az ottani verziótartományok
nem rögzítik a teljes közvetett függőségi fát. A ténylegesen telepített csomagok
és licencszövegek a helyi környezet csomagmetaadataiban érhetők el.

Ha később telepített könyvtárakat, Python-futtatókörnyezetet vagy GEOS-binárist
is tartalmazó kiadás készül, annak saját, verzió- és platformfüggő licencjegyzéket
és az adott licencek által előírt licencszövegeket/egyéb anyagokat kell tartalmaznia.
Ez az összefoglaló nem egy bináris disztribúció teljes licenccsomagja.

A megnevezések és védjegyek az érintett jogosultakhoz tartoznak.
