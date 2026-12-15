"""
Prueba del visor en GitHub Actions (spec 008). Versión reducida de la prueba local (spec 006):
solo usa lo que está en el repositorio público, sin datos ni configuración del PC.

Controles: errores de JavaScript · estaciones por matriz, código por código · portada plegada ·
biota ausente · sección «cordillera → mar» completa · modo oscuro.
Uso: python .github/pruebas/prueba_visor_ci.py index.html   (código 0 = OK, 1 = falla)
"""
import json
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

MATRICES = {"sup": "Superficial", "sub": "Subterránea", "sed": "Sedimento"}
MARCADORES = ".leaflet-overlay-pane path.leaflet-interactive"
PLAZO = 20000
JS_CODIGOS = """() => {
  const out = [];
  for (const p of document.querySelectorAll('%s')) {
    p.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
    const t = [...document.querySelectorAll('.leaflet-tooltip:not(.etq-est) b')].pop();
    out.push(t ? t.textContent.trim() : null);
    p.dispatchEvent(new MouseEvent('mouseout', {bubbles: true}));
  }
  return out;
}""" % MARCADORES


def main(html: Path) -> int:
    res, errores = [], []

    def anotar(ok, control, detalle):
        res.append(("OK" if ok else "ERROR", control, detalle))

    with sync_playwright() as p:
        nav = p.chromium.launch()
        pg = nav.new_page(viewport={"width": 1400, "height": 900})
        pg.on("pageerror", lambda e: errores.append(f"excepción: {e}"))
        pg.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource")
              and errores.append(f"consola: {m.text}"))
        pg.goto(html.resolve().as_uri(), wait_until="load")
        try:
            pg.wait_for_selector(MARCADORES, timeout=PLAZO)
            datos = json.loads(pg.locator("#datos").text_content())

            abierto = pg.locator("#boletin").get_attribute("open")
            anotar(abierto is None, "portada", "«Qué cambió» plegado" if abierto is None else "«Qué cambió» abierto")

            for cod, m in MATRICES.items():
                esperadas = Counter(e["c"] for e in datos["estaciones"]
                                    if e.get("m") == m and e.get("lat") is not None and e.get("lon") is not None)
                pg.click(f"#m-{cod}")
                try:
                    pg.wait_for_function("([b, n, s]) => document.getElementById(b).getAttribute('aria-pressed') === 'true'"
                                         " && document.querySelectorAll(s).length === n",
                                         arg=[f"m-{cod}", sum(esperadas.values()), MARCADORES], timeout=PLAZO)
                except Exception:
                    pass
                dibujadas = Counter(pg.evaluate(JS_CODIGOS))
                anotar(bool(esperadas) and dibujadas == esperadas, f"mapa {m}",
                       f"{sum(dibujadas.values())} de {sum(esperadas.values())} estaciones")

            visible = pg.locator("#sec-biota").is_visible()
            anotar(datos.get("biota") is None and not visible, "biota", "ausente" if not visible else "visible")

            params = (datos.get("firma") or {}).get("params") or []
            n_bar = pg.locator("#sec-firma g.barra").count()
            anotar(bool(params) and n_bar == len(params), "cordillera-mar", f"{n_bar} de {len(params)} barras")

            antes = pg.evaluate("document.documentElement.getAttribute('data-theme')")
            pg.click("#tema-btn")
            pg.wait_for_timeout(500)
            despues = pg.evaluate("document.documentElement.getAttribute('data-theme')")
            anotar(antes != despues, "modo oscuro", f"{antes} → {despues}")
        except Exception as exc:
            anotar(False, "recorrido", f"{type(exc).__name__}: {str(exc)[:300]}")
        finally:
            nav.close()
    anotar(not errores, "JavaScript", "sin errores" if not errores else " | ".join(errores)[:800])
    for nivel, control, detalle in res:
        print(f"{nivel:<6} {control}: {detalle}")
    return 1 if any(n == "ERROR" for n, _, _ in res) else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "index.html")))
