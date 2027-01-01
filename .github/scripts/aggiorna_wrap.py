# -*- coding: utf-8 -*-
"""Aggiorna i numeri del riepilogo 2026 (anno-2026/index.html) da dati/statistiche.json.

    python aggiorna_wrap.py            aggiorna la pagina (non fa commit)
    python aggiorna_wrap.py --push     aggiorna, poi git pull + commit + push se cambia qualcosa
    python aggiorna_wrap.py --prova    mostra cosa cambierebbe, non scrive

Creato il 20/12/2026 su richiesta del Presidente: aggiornamento automatico ogni giorno
fino al 01/01/2027. Gira su GitHub Actions (.github/workflows/aggiorna-riepilogo-2026.yml),
ogni mattina: non serve nessun PC acceso. A mano: python .github/scripts/aggiorna_wrap.py --prova

statistiche.json lo riscrive ogni notte (verso le 2:45) l'automazione Apps Script del
gestionale missioni. Da li' arrivano SOLO i numeri aggregati:
  - uscite 118 dell'anno (gettonate comprese) e per mese, uscite a Selvino, top 5 comuni;
  - barre anno per anno, confronto con lo stesso periodo del 2025;
  - ore di turno (tutti / volontari) contro il 2025.
Tutto il resto (codici, tempi di partenza, km, notte, ospedale, servizi extra, classifiche
per persona) resta come calcolato a mano: per quei numeri il JSON non basta.

Ogni sostituzione cerca un pezzo di testo preciso: se la pagina e' stata ritoccata e il
pezzo non c'e' piu', lo script si ferma senza scrivere niente (meglio una pagina vecchia
che una rotta).
"""
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys

ANNO = 2026
QUI = os.path.dirname(os.path.abspath(__file__))
SITO = os.path.normpath(os.path.join(QUI, "..", ".."))   # .github/scripts -> radice del sito
PAGINA = os.path.join(SITO, "anno-2026", "index.html")
JSON = os.path.join(SITO, "dati", "statistiche.json")
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]
LETTERE = "GFMAMGLASOND"
# righe GET del foglio missioni 2026: 08/08 Vertova, 09/08 Aviatico, 13/08 Selvino
GETTONATE = {"mesi": {8: 3}, "comuni": {"Vertova": 1, "Aviatico": 1, "Selvino": 1}}
# uscite 118 del 2025 dal 1 gennaio al giorno di dicembre indicato (foglio missioni 2025)
AL_GIORNO_2025 = {19: 492, 20: 492, 21: 493, 22: 497, 23: 498, 24: 500, 25: 504, 26: 504,
                  27: 505, 28: 509, 29: 512, 30: 512, 31: 519}


# ore di turno del 2025, anno chiuso: dal 01/01/2027 il JSON porta solo 2026 e 2027
ORE_2025 = {"anno": 2025, "ore": 14326, "oreTutti": 23833}


def it(n):
    return "{:,}".format(int(round(n))).replace(",", ".")


def per_anno(lista, anno):
    for x in lista:
        if x.get("anno") == anno:
            return x
    raise SystemExit("Nel JSON manca l'anno %d" % anno)


def sub1(h, pat, nuovo, nome, flags=re.S):
    """Sostituisce UNA occorrenza; se non la trova si ferma."""
    h2, n = re.subn(pat, nuovo, h, count=1, flags=flags)
    if n != 1:
        raise SystemExit("Non trovo il pezzo '%s' nella pagina: niente scritto." % nome)
    return h2


def calcola(d):
    m = per_anno(d["missioni"], ANNO)
    # le gettonate (servizi estemporanei AREU) contano come uscite 118: decisione del
    # Presidente del 20/12/2026. Dal 23/12/2026 il JSON le comprende gia' (gettonateIncluse);
    # in un JSON senza quel segno mancano da totale, mesi e comuni e si aggiungono qui.
    gett = int(m.get("gettonate") or 0)
    incluse = bool(d.get("gettonateIncluse"))
    if not incluse and gett != sum(GETTONATE["mesi"].values()):
        raise SystemExit("Gettonate nel JSON: %d, attese %d. Aggiornare GETTONATE (righe GET "
                         "del foglio missioni, tab 118)." % (gett, sum(GETTONATE["mesi"].values())))
    tot = m["totale"] + (0 if incluse else gett)
    mesi = list(m["mesi"])
    for k, v in ({} if incluse else GETTONATE["mesi"]).items():
        mesi[k - 1] += v
    if sum(mesi) != tot:
        raise SystemExit("Mesi (%d) e totale (%d) non tornano" % (sum(mesi), tot))
    comuni = sorted(((c["comune"], c["valori"][d["anni"].index(ANNO)]
                      + (0 if incluse else GETTONATE["comuni"].get(c["comune"], 0))) for c in d["comuni"]),
                    key=lambda x: -x[1])
    ore = per_anno(d["oreEmergenza"], ANNO)
    ore25 = next((x for x in d["oreEmergenza"] if x.get("anno") == ANNO - 1), ORE_2025)
    al = dt.date.fromisoformat(ore["al"])
    # data dei dati missioni: il JSON di stanotte copre fino a ieri
    agg = dt.datetime.fromisoformat(d["aggiornato"]).date()
    fino = min(agg - dt.timedelta(days=1), dt.date(ANNO, 12, 31))
    anni = [(x["anno"], tot if x["anno"] == ANNO else x["totale"]) for x in d["missioni"]
            if x["anno"] <= ANNO]
    prec25 = None
    if d.get("annoCorrente") == ANNO and d.get("confronto"):
        # il "prec" del JSON arriva al giorno in cui gira (un giorno oltre "fino"):
        # per dicembre si usa il totale 2025 allo stesso giorno, letto dal foglio 2025
        prec25 = AL_GIORNO_2025.get(fino.day) if fino.month == 12 else None
        prec25 = prec25 or d["confronto"]["missioni"]["prec"]
    if fino >= dt.date(ANNO, 12, 31):
        prec25 = per_anno(d["missioni"], ANNO - 1)["totale"]
    return dict(tot=tot, mesi=mesi, comuni=comuni, ore=ore, ore25=ore25, al=al, fino=fino,
                anni=anni, prec25=prec25)


def data_it(g):
    return "%d %s" % (g.day, MESI[g.month - 1])


def applica(h, c):
    tot, fino = c["tot"], c["fino"]
    finito = fino >= dt.date(ANNO, 12, 31)
    giorni_mancano = (dt.date(ANNO, 12, 31) - fino).days

    # 1. "Quest'anno il 118 ci ha chiamato"
    selv = dict(c["comuni"]).get("Selvino", 0)
    h = sub1(h, r'(<p class="k">Quest\'anno il 118 ci ha chiamato</p>\s*<p class="big">)\d+(</p>)',
             r'\g<1>%d\g<2>' % tot, "uscite totali")
    h = sub1(h, r'E \d+ volte la chiamata era proprio a Selvino\.',
             "E %d volte la chiamata era proprio a Selvino." % selv, "volte a Selvino")
    h, n = re.subn(r'content="\d+ uscite, ', 'content="%d uscite, ' % tot, h)   # anteprima del link
    if n != 2:
        raise SystemExit("Non trovo le descrizioni dell'anteprima: niente scritto.")

    # 2. mesi (grafico) e mese record
    mx = max(c["mesi"])
    imx = c["mesi"].index(mx)
    arr = ",".join("['%s',%d]" % (LETTERE[i], v) for i, v in enumerate(c["mesi"]))
    h = sub1(h, r"const M=\[.*?\];", "const M=[%s];" % arr, "dati dei mesi")
    h = sub1(h, r"\$\{i==\d+\?'hi':''\}\"><i style=\"height:\$\{v/\d+\*100\}%",
             "${i==%d?'hi':''}\"><i style=\"height:${v/%d*100}%%" % (imx, mx), "grafico dei mesi")
    h = sub1(h, r'<h2>\w+: \d+ uscite</h2>(\s*<div class="months" id="months">)',
             r'<h2>%s: %d uscite</h2>\g<1>' % (MESI[imx].capitalize(), mx), "mese record")

    # 3. comuni (top 5)
    top = c["comuni"][:5]
    righe = "\n".join('   <div class="bar"><span>%s</span><i style="width:%d%%"></i><span>%d</span></div>'
                      % (n, round(v / top[0][1] * 100), v) for n, v in top)
    h = sub1(h, r'(<h2>Sull\'Altopiano, prima di tutto\.</h2>\s*<div class="bars" style="color:#ffd23f">\n).*?(\n  </div>)',
             lambda m: m.group(1) + righe + m.group(2), "barre comuni")

    # 4. anno per anno
    def barra(a, v):
        hgt = max(0, round((v - 290) / 266 * 100))   # stessa scala della pagina del 19/12
        return '<div class="%s"><b>%d</b><i style="height:%d%%"></i>%02d</div>' % (
            "hi" if a == ANNO else "", v, hgt, a % 100)
    h = sub1(h, r'(<div class="months yr">).*?(</div></div>\s*<small)',
             lambda m: m.group(1) + "".join(barra(a, v) for a, v in c["anni"])[:-6] + m.group(2),
             "barre anno per anno")
    rec = dict(c["anni"]).get(ANNO - 1)
    if tot > rec:
        coda = "il record del 2025 (%d) è già battuto, di %d uscite." % (rec, tot - rec)
        tit = "Mai così tante"
    elif tot == rec:
        coda = "abbiamo eguagliato il record del 2025 (%d)." % rec
        tit = "Mai così tante, o quasi"
    else:
        coda = "il record del 2025 (%d) è a sole %d uscite." % (rec, rec - tot)
        tit = "Mai così tante, o quasi"
    if finito:
        mezzo = "Nel 2026 sono state <b>%d</b>: " % tot
    else:
        mezzo = "Quest'anno siamo già a <b>%d</b>, e mancano ancora %d giorni: " % (tot, giorni_mancano)
    h = sub1(h, r'(<p class="k">Anno dopo anno · uscite 118</p>\s*<h2>)[^<]*(</h2>)',
             r'\g<1>%s\g<2>' % tit, "titolo anno per anno")
    h = sub1(h, r'<p>Erano 333 nel 2019\. .*?</p>', "<p>Erano 333 nel 2019. %s%s</p>" % (mezzo, coda),
             "testo anno per anno")

    # 5. 2026 contro 2025, uscite
    p = c["prec25"]
    if p:
        diff = tot - p
        perc = round(diff / p * 100)
        quando = "In tutto il 2025 erano" if finito else "Al %s del 2025 erano" % data_it(fino)
        h = sub1(h, r'(<p class="k">2026 contro 2025 · uscite 118</p>\s*<p class="big">)[^<]*(</p>)',
                 r'\g<1>%+d\g<2>' % diff, "differenza uscite")
        h = sub1(h, r'(<h2>uscite rispetto )[^<]*(</h2>)',
                 r'\g<1>%s\g<2>' % ("al 2025" if finito else "allo stesso periodo del 2025"), "sottotitolo")
        fine = "" if finito else " E l'anno non è ancora finito."
        h = sub1(h, r'<p>Al \d+ \w+ del 2025 erano.*?</p>|<p>In tutto il 2025 erano \d+, .*?</p>',
                 "<p>%s %d, quest'anno sono <b>%d</b>: il %d%% in più.%s</p>" % (quando, p, tot, perc, fine),
                 "testo confronto uscite")

    # 6. ore
    o, o25 = c["ore"], c["ore25"]
    alq = "nel 2026" if o["al"] >= "%d-12-31" % ANNO else "al %s" % data_it(c["al"])
    pt = round((o["oreTutti"] / o25["oreTutti"] - 1) * 100)
    pv = round((o["ore"] / o25["ore"] - 1) * 100)
    h = sub1(h, r'(<p class="big" data-k="ore-turno">)[^<]*(</p>)',
             r'\g<1>+%d%%\g<2>' % pt, "percentuale ore")
    dt_ore = o["oreTutti"] - o25["oreTutti"]
    h = sub1(h, r'<p>In tutto il 2025 erano <b>[\d.]+</b>\. .*?</p>',
             "<p>In tutto il 2025 erano <b>%s</b>. %s <b>%s</b>: più di %s ore in più%s</p>"
             % (it(o25["oreTutti"]), "Nel 2026 siamo arrivati a" if finito else "Quest'anno, %s, siamo già a" % alq, it(o["oreTutti"]), it(dt_ore // 100 * 100),
                "." if o["al"] >= "%d-12-31" % ANNO else ", e l'anno non è ancora finito."),
             "testo ore")
    h = sub1(h, r'(<p class="big" data-k="ore-vol">)[^<]*(</p>)',
             r'\g<1>+%d%%\g<2>' % pv, "percentuale ore volontari")
    h = sub1(h, r'<p>Da <b>[\d.]+</b> in tutto il 2025 a <b>[\d.]+</b> [^.]*\. Più di [\d.]+ ore in più, tutte donate\.</p>',
             "<p>Da <b>%s</b> in tutto il 2025 a <b>%s</b> %s. Più di %s ore in più, tutte donate.</p>"
             % (it(o25["ore"]), it(o["ore"]), alq, it((o["ore"] - o25["ore"]) // 100 * 100)),
             "testo ore volontari")

    # 7. riepilogo
    lab = "Uscite 118 nell'anno" if finito else "Uscite 118 al %s" % data_it(fino)
    if p:
        h = sub1(h, r'<li style="font-size:19px">Uscite 118 [^<]*<b>\d+ → \d+</b></li>',
                 '<li style="font-size:19px">%s<b>%d → %d</b></li>' % (lab, p, tot), "riepilogo uscite")
    h = sub1(h, r'(Ore di turno coperte<b>)[\d.]+ → [\d.]+(</b>)',
             r'\g<1>%s → %s\g<2>' % (it(o25["oreTutti"]), it(o["oreTutti"])), "riepilogo ore")
    h = sub1(h, r'(Ore dei volontari<b>)[\d.]+ → [\d.]+(</b>)',
             r'\g<1>%s → %s\g<2>' % (it(o25["ore"]), it(o["ore"])), "riepilogo ore volontari")
    quarto = "più di un quarto di ore in più" if pt >= 25 else "il %d%% di ore in più" % pt
    h = sub1(h, r'<p>Al \d+ \w+ abbiamo già coperto .*?</p>|<p>Nel 2026 abbiamo coperto .*?</p>',
             "<p>%s <b>%s</b> di tutto il 2025, e i volontari ne hanno regalate il %d%% in più.</p>"
             % ("Nel 2026 abbiamo coperto" if o["al"] >= "%d-12-31" % ANNO
                else "Al %s abbiamo già coperto" % data_it(c["al"]), quarto, pv),
             "riepilogo testo")
    h = sub1(h, r'<small>Ore 2025: anno intero\. Ore 2026: [^<]*</small>',
             "<small>Ore 2025: anno intero. Ore 2026: %s. Dati della dashboard del registro missioni</small>"
             % ("anno intero" if o["al"] >= "%d-12-31" % ANNO else "fino al %s" % data_it(c["al"])),
             "nota riepilogo")

    return h


def git(*a):
    return subprocess.run(["git"] + list(a), cwd=SITO, capture_output=True, text=True, encoding="utf-8")


def main():
    prova = "--prova" in sys.argv
    push = "--push" in sys.argv
    if push:
        r = git("pull", "-q", "--rebase", "--autostash")
        if r.returncode:
            raise SystemExit("git pull fallito: " + r.stderr)
    d = json.load(io.open(JSON, encoding="utf-8"))
    c = calcola(d)
    h = io.open(PAGINA, encoding="utf-8").read()
    nuovo = applica(h, c)
    print("Dati fino al %s: %d uscite 118, ore %s / volontari %s"
          % (c["fino"], c["tot"], it(c["ore"]["oreTutti"]), it(c["ore"]["ore"])))
    if nuovo == h:
        print("Niente da cambiare.")
        return
    if prova:
        import difflib
        for l in difflib.unified_diff(h.splitlines(), nuovo.splitlines(), lineterm="", n=0):
            print(l)
        return
    io.open(PAGINA, "w", encoding="utf-8", newline="\n").write(nuovo)
    print("Pagina aggiornata.")
    if push:
        git("add", "anno-2026/index.html")
        r = git("commit", "-q", "-m", "Riepilogo 2026: numeri aggiornati al %s (automatico)"
                % c["fino"].strftime("%d/%m/%Y"))
        if r.returncode:
            raise SystemExit("commit fallito: " + r.stderr + r.stdout)
        r = git("push", "-q")
        if r.returncode:
            raise SystemExit("push fallito: " + r.stderr)
        print("Pubblicato.")


if __name__ == "__main__":
    main()
