r"""Prova dell'interfaccia sul telefono (a mano, NON fa parte di prova.py: il nome non inizia con test_).

Apre l'app in Edge con Playwright a 320, 360, 375, 412 px in verticale e 667 e 812 px in orizzontale, in tema chiaro e scuro,
percorre le cinque sezioni e segnala: pagina più larga dello schermo, elementi che sbordano, etichette della barra tagliate,
voci della barra non cliccabili, controlli più bassi di 44 px, testi sotto il contrasto minimo (4,5; 3 per i testi grandi).
I controlli a segmenti alti 40 px sono voluti (con la cornice sono 48 px).

Playwright NON è in requirements.txt: si installa in un ambiente a parte, fuori dal progetto.
  python -m venv "%TEMP%\pw"
  "%TEMP%\pw\Scripts\python" -m pip install playwright
Usa Edge già installato (channel="msedge"), quindi non scarica browser.

Prima si avvia una COPIA del database, mai quello vero:
  copy dati\patrimonio.db "%TEMP%\copia.db"
  .venv\Scripts\python -m app --db "%TEMP%\copia.db" --porta 8001
Poi, con l'ambiente di Playwright:
  "%TEMP%\pw\Scripts\python" tests\generali\prova_telefono.py [indirizzo]      (predefinito http://127.0.0.1:8001/)
Le schermate del tema chiaro (320x640 e 812x375) finiscono nella cartella temporanea (file chiaro-*.png). Alla fine si ferma la copia sulla porta 8001.
"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

import tempfile
S = Path(tempfile.gettempdir())   # le schermate vanno nella cartella temporanea, non in tests/
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001/"
VISTE = ["Panoramica", "Liquidità", "Investimenti", "Regole", "Dati"]

JS_MISURE = """
(w) => {
  const bar = document.querySelector('.barra-basso');
  const fuori = [...document.querySelectorAll('body *')].filter(e => {
    const b = e.getBoundingClientRect();
    if (!b.width || !b.height) return false;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none') return false;
    if (e.closest('.scorri, .tabella-scorri, [style*="overflow-x"]')) return false;
    return b.right > w + 1;
  }).slice(0, 4).map(e => e.tagName + '.' + e.className + ' ' + Math.round(e.getBoundingClientRect().right));
  const piccoli = [...document.querySelectorAll('button, a[href], input, select, summary, [role=tab]')].filter(e => {
    const b = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    if (!b.width || !b.height || cs.visibility === 'hidden' || e.closest('[hidden]')) return false;
    if (e.type === 'checkbox' || e.type === 'radio') return false;
    return b.height < 43.5 && !e.closest('.collegamento') && e.className.indexOf('collegamento') < 0;
  }).slice(0, 6).map(e => (e.textContent || e.getAttribute('aria-label') || e.tagName).trim().slice(0, 30) + ' h=' + Math.round(e.getBoundingClientRect().height));
  const voci = bar ? [...bar.querySelectorAll('button span')].map(s => s.scrollWidth > s.clientWidth + 0.5 ? s.textContent + '[TAGLIATO]' : null).filter(Boolean) : null;
  return { sw: document.documentElement.scrollWidth, fuori, piccoli, voci, barraAlt: bar ? Math.round(bar.getBoundingClientRect().height) : null };
}
"""

JS_CONTRASTI = """
() => {
  const lum = (c) => { const f = v => { v/=255; return v<=0.03928? v/12.92 : Math.pow((v+0.055)/1.055,2.4); }; return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2]); };
  const parse = (s) => { const m = s.match(/rgba?\\(([^)]+)\\)/); if(!m) return null; const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return [p[0],p[1],p[2], p.length>3? p[3]:1]; };
  const mix = (f,b) => [0,1,2].map(i => f[i]*f[3] + b[i]*(1-f[3]));
  const sfondo = (e) => { const strati=[]; for (let x=e; x; x=x.parentElement) { const c=parse(getComputedStyle(x).backgroundColor); if (c && c[3]>0) { strati.push(c); if (c[3]>=1) break; } } let base=[255,255,255]; for (let i=strati.length-1;i>=0;i--) base=mix(strati[i],base).concat([1]); return base; };
  const out = {};
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = walker.nextNode())) {
    if (!n.textContent.trim()) continue;
    const e = n.parentElement; const b = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    if (!b.width || !b.height || cs.visibility==='hidden' || cs.display==='none' || parseFloat(cs.opacity)===0) continue;
    if (e.closest('svg, [hidden], template')) continue;
    let fg = parse(cs.color); if (!fg) continue;
    const bg = sfondo(e); fg = mix(fg, bg).concat([1]);
    const L1 = lum(fg), L2 = lum(bg); const r = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
    const px = parseFloat(cs.fontSize); const grande = px >= 24 || (px >= 18.66 && parseInt(cs.fontWeight) >= 700);
    const soglia = grande ? 3 : 4.5;
    if (r < soglia) { const k = e.tagName+'.'+e.className+'|'+cs.color+'|'+getComputedStyle(e).backgroundColor; if (!out[k]) out[k] = { r: Math.round(r*100)/100, soglia, testo: n.textContent.trim().slice(0,40), alfx: e.tagName+'.'+e.className, px, vista: location.hash }; }
  }
  return Object.values(out).sort((a,b)=>a.r-b.r).slice(0,12);
}
"""

def apri(p, w, h, scheme, mobile=True, avanzate=False):
    b = p.chromium.launch(channel="msedge")
    ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile,
                        device_scale_factor=2, color_scheme=scheme, locale="it-IT")
    ctx.add_init_script("try{localStorage.setItem('tema','%s')}catch(e){}" % ('chiaro' if scheme=='light' else 'scuro'))
    if avanzate: ctx.add_init_script("try{localStorage.setItem('avanzate','1')}catch(e){}")   # Satellite, Rischio, Timing, Notizie...
    pg = ctx.new_page()
    pg.goto(URL)
    pg.wait_for_selector(".barra-basso")
    pg.wait_for_timeout(1500)
    return b, pg

def giro(pg, w, h, tag, foto=False):
    righe = []
    for v in VISTE:
        problemi = []
        sel = f'.barra-basso button[aria-label="{v}"]'
        try:
            pg.click(sel, timeout=3000)
        except Exception:
            coperto = pg.evaluate("(s)=>{const b=document.querySelector(s).getBoundingClientRect();const e=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);return e?e.tagName+'.'+e.className+' in '+(e.closest('main')?'main':'?')+' barra y='+Math.round(b.y)+' vh='+innerHeight:'nulla'}", sel)
            problemi.append("voce della barra NON cliccabile, coperta da " + coperto)
            pg.evaluate("(s)=>document.querySelector(s).click()", sel)
        pg.wait_for_timeout(700)
        m = pg.evaluate(JS_MISURE, w)
        if m["sw"] > w: problemi.append(f"pagina larga {m['sw']}")
        if m["fuori"]: problemi.append("fuori: " + "; ".join(m["fuori"]))
        if m["piccoli"]: problemi.append("piccoli: " + "; ".join(m["piccoli"]))
        if m["voci"]: problemi.append("barra: " + ", ".join(m["voci"]))
        righe.append((v, problemi))
        if foto: pg.screenshot(path=str(S / f"{tag}-{v}.png"))
    return righe

with sync_playwright() as p:
    rapporto = {}
    configurazioni = [(320, 640), (360, 740), (375, 812), (412, 915), (812, 375), (667, 375)]
    for scheme in ("dark", "light"):
        for (w, h) in configurazioni:
            b, pg = apri(p, w, h, scheme)
            tag = f"{scheme}-{w}x{h}"
            rapporto[tag] = giro(pg, w, h, tag, foto=(scheme == "light" and w in (320, 812)))
            b.close()
    for tag, righe in rapporto.items():
        print("==", tag)
        for v, pr in righe:
            print("  ", v, "OK" if not pr else "")
            for x in pr: print("      -", x)
    # Funzioni avanzate accese: le tre schede di Investimenti e le quattro di Regole non devono allargare la pagina
    print("== FUNZIONI AVANZATE")
    for (w, h) in [(320, 640), (375, 812), (412, 915)]:
        b, pg = apri(p, w, h, "light", avanzate=True)
        for v, comando in [("Investimenti/" + x, "d.vai('investimenti'); d.scegliSchedaInv('%s')" % x) for x in ("posizioni", "rischio", "mercato")] +                           [("Regole/" + x, "d.vai('regole'); d.scegliSchedaReg('%s')" % x) for x in ("patrimonio", "limiti", "titoli")]:
            pg.evaluate("(()=>{const d=window.app; %s})()" % comando); pg.wait_for_timeout(900)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            print("  ", w, v, "OK" if sw <= w else f"PAGINA LARGA {sw}")
        b.close()
    # Scheda di una posizione (con funzioni avanzate): non deve allargare la pagina, restare sotto ALTEZZA_MAX_SCHEDA,
    # avere le sezioni lunghe chiuse e nessun controllo sotto 44 px (i segmenti da 40 px sono voluti)
    ALTEZZA_MAX_SCHEDA = 2600
    print("== SCHEDA POSIZIONE")
    for scheme in ("light", "dark"):
        for (w, h) in [(320, 640), (375, 812), (412, 915)]:
            b, pg = apri(p, w, h, scheme, avanzate=True)
            pg.evaluate("(()=>{const d=window.app; d.vai('investimenti'); d.scegliSchedaInv('posizioni');})()"); pg.wait_for_timeout(600)
            idp = pg.evaluate("(()=>{const d=window.app; const q=(d.dati.posizioni||[]).find(x=>!x.chiusa)||(d.dati.posizioni||[])[0]; return q?q.id:null})()")
            if idp is None:
                print("  ", scheme, w, "nessuna posizione nella copia: prova saltata"); b.close(); continue
            pg.evaluate("(id)=>window.app.apriPosizione(id)", idp); pg.wait_for_timeout(1800)
            m = pg.evaluate(JS_MISURE, w)
            alt = pg.evaluate("document.documentElement.scrollHeight")
            aperte = pg.evaluate("document.querySelectorAll('.piegabile.aperta').length")
            tasti = pg.evaluate("[...document.querySelectorAll('.piega-tasto')].filter(e=>e.getBoundingClientRect().height>0).map(e=>Math.round(e.getBoundingClientRect().height))")
            pr = []
            if m["sw"] > w: pr.append(f"pagina larga {m['sw']}")
            if m["fuori"]: pr.append("fuori: " + "; ".join(m["fuori"]))
            if alt > ALTEZZA_MAX_SCHEDA: pr.append(f"scheda alta {alt} px (massimo {ALTEZZA_MAX_SCHEDA})")
            if aperte: pr.append(f"{aperte} sezioni aperte in partenza")
            if any(t < 43.5 for t in tasti): pr.append(f"tasti di apertura bassi {tasti}")
            piccoli = [x for x in m["piccoli"] if not any(x.startswith(n) for n in ("1 mese", "3 mesi", "6 mesi", "1 anno", "2 anni", "Tutto"))]
            if piccoli: pr.append("piccoli: " + "; ".join(piccoli))
            # aprire una sezione deve renderla visibile
            if tasti:
                pg.evaluate("document.querySelector('.piegabile .piega-tasto').click()"); pg.wait_for_timeout(300)
                if not pg.evaluate("document.querySelector('.piegabile.aperta') !== null"): pr.append("il tasto non apre la sezione")
            print("  ", scheme, w, f"{alt} px", "OK" if not pr else "")
            for x in pr: print("      -", x)
            b.close()
    # Pagine lunghe: Investimenti -> Mercato (con le notizie) e Dati restano sotto un'altezza massima; le carte di Dati sono chiuse in partenza
    ALTEZZA_MAX_MERCATO, ALTEZZA_MAX_DATI = 3800, 1600
    print("== PAGINE ALTE")
    for (w, h) in [(320, 640), (375, 812), (412, 915)]:
        b, pg = apri(p, w, h, "light", avanzate=True)
        pg.evaluate("(()=>{const d=window.app; d.vai('investimenti'); d.scegliSchedaInv('mercato');})()")
        try:
            pg.wait_for_function("window.app.notizieVisibili.length > 0", timeout=20000)
        except Exception:
            pass
        pg.wait_for_timeout(800)
        pr = []
        n = pg.evaluate("window.app.notizieVisibili.length")
        alt = pg.evaluate("document.documentElement.scrollHeight")
        if n == 0: pr.append("nessuna notizia scaricata: altezza non verificabile")
        elif alt > ALTEZZA_MAX_MERCATO: pr.append(f"Mercato alto {alt} px (massimo {ALTEZZA_MAX_MERCATO})")
        if n > 5 and not pg.evaluate("[...document.querySelectorAll('.notizia')].filter(e=>e.getBoundingClientRect().height>0).length === 5"): pr.append("le notizie iniziali non sono 5")
        print("  Mercato", w, f"{alt} px, {n} notizie", "OK" if not pr else "")
        for x in pr: print("      -", x)
        pg.evaluate("window.app.vai('dati')"); pg.wait_for_timeout(800)
        alt = pg.evaluate("document.documentElement.scrollHeight")
        aperte = pg.evaluate("document.querySelectorAll('section .piegabile.aperta').length")
        tasti = pg.evaluate("[...document.querySelectorAll('.piega-tasto')].filter(e=>e.getBoundingClientRect().height>0).map(e=>Math.round(e.getBoundingClientRect().height))")
        pr = []
        if alt > ALTEZZA_MAX_DATI: pr.append(f"Dati alta {alt} px (massimo {ALTEZZA_MAX_DATI})")
        if aperte: pr.append(f"{aperte} carte aperte in partenza")
        if not tasti or any(t < 43.5 for t in tasti): pr.append(f"tasti di apertura mancanti o bassi {tasti}")
        print("  Dati", w, f"{alt} px", "OK" if not pr else "")
        for x in pr: print("      -", x)
        b.close()
    # contrasti, tema chiaro e scuro, su tutte le viste
    for scheme in ("light", "dark"):
        b, pg = apri(p, 375, 812, scheme)
        print("== CONTRASTI", scheme)
        for v in VISTE:
            pg.click(f'.barra-basso button[aria-label="{v}"]'); pg.wait_for_timeout(700)
            for r in pg.evaluate(JS_CONTRASTI):
                print("  ", v, json.dumps(r, ensure_ascii=False))
        b.close()
