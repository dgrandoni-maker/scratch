# Simulatore EO/SAR v2 – AOI_Master_UDM_384

Simula un **mese generico** di richieste di acquisizione (AR) e di scene. Non applica nessuna stagionalita'
(illuminazione, meteo, eventi naturali): la data in `config/calendar.yaml` e' solo un'ancora per i timestamp ISO-8601 UTC.

## Esecuzione
```
sh run_all.sh            # crea output/runN_AAAAMMGG_HHMMSS e ci scrive tutto
sh run_all.sh <cartella> # oppure scrive in una cartella a scelta
```
Il flusso esegue, in ordine: `run_simulation.py` (simulazione e calibrazione), `validate_sim.py`, `export_sim.py` (XLSX e KML dei poligoni), `build_explorer.py` (mappa HTML con time bar e controllo di coerenza con CSV, XLSX e KML), `export_kml_time.py` (KML con time bar per Google Earth, AR e scene), `log_run.py` (riga in `output/runs_index.csv`). Per rigenerare la documentazione dei parametri: `python3 -I make_config_docs.py`.

Servono pandas, numpy, PyYAML, xlsxwriter. Con lo stesso seme e la stessa configurazione i risultati sono identici; le config usate sono copiate in `<cartella>/config_used/`.

## Configurazione (tutta la logica e' fuori dal codice)
`config/*.yaml` (calendar, geometry, sensors, coverage, tipcue, events, planning, budget). Ogni parametro e' commentato; la tabella completa e' in `docs/CONFIG.md`. `simulator/config.py` valida i file prima di ogni run.

## Modello
- **Budget**: l'obiettivo e' sulle **scene** (18.000 nel mese, tolleranza 15%); il numero di AR e' un risultato. Un fattore di intensita' globale viene calibrato (`budget.yaml`).
- **Periodo**: il mese piu' 5-10 giorni prima e 5-10 giorni dopo (estratti una volta per run), cosi' a inizio mese ci sono gia' richieste in corso. I KPI sono calcolati sul solo mese.
- **Coverage (CA)**: passaggi ripetuti a bassa risoluzione, ScanSAR per le aree grandi e Stripmap per quelle piu' piccole (soglia in `coverage.yaml`); le scene per passaggio derivano dall'area.
- **Tip&Cue**: circa il 50% delle scene a bassa risoluzione acquisite genera una AR ad alta risoluzione (EO VHR, Spotlight o Stripmap) con TA dentro la scena di origine; finestra 12-24 h (15% dei casi 6-8 h) dall'invio.
- **Trigger di evento**: tipo coerente con l'AOI (`events.aoi_rules`, vince la prima regola). Ogni evento e' una catena di AR collegate, con finestra dall'invio, al massimo 24 h.
- **Planned su siti**: DAILY e EVERY_48H sono materializzati come una AR per revisit (finestra = cadenza); WEEKLY, TWICE_WEEKLY e SINGLE_SHOT come una AR sola con finestra proporzionale a tipo di sensore, priorita' e ripetizioni. Il confronto A/B si fa con `planning.materialization_override`.

## Risultato di riferimento (seme della config; i run non sono piu' nel repository, vedi `tests/golden.json`)
18.114 scene nel mese (+0,6% sul target), 6.668 AR; priorita' 26/42/21/11 (P1-P4); 0 controlli falliti su `validate_sim.py`.

## Limiti
- Gli esiti (scena acquisita o no) usano probabilita' semplici e generiche, senza meteo ne' illuminazione.
- I TA dei cue sono posizionati a caso dentro la scena a bassa risoluzione, non su oggetti reali.
- Le AOI militari non verificate (118) hanno tier "UNSET".
- Il repository e' pubblico e contiene dati su siti militari: valutare se mantenerlo cosi'.
- I file della v1 (`*_udm384*`) hanno ancora "202701" nel nome: e' solo un'etichetta.

## Esploratore (mappa + time bar)
`<cartella>/EO_SAR_Explorer.html` e' un file unico con i dati incorporati: si apre nel browser (serve internet per la base cartografica: Maptoolkit (dati OpenStreetMap, senza chiave) con ripiego automatico su Esri e OpenStreetMap). Date e orari sono in UTC, come nei CSV. `build_explorer.py` lo rigenera dagli stessi CSV e verifica che AR, scene del mese, XLSX e KML siano coerenti.

## Copertura completa delle CA
Ogni CA deve avere almeno una copertura completa (tutte le celle acquisite) entro la fine del periodo simulato; puo' cadere anche nei giorni prima o dopo il mese. Se nessun passaggio e' completo, il passaggio con meno celle mancanti riceve richieste di recupero (AR planned di coverage con piano `COVERAGE_RECOVERY`, parent = richiesta precedente) solo per le celle mancanti, fino a `max_retries` volte e con la finestra entro la fine del periodo (parametri in `config/coverage.yaml`, sezione `recovery`). Il validatore verifica la copertura completa per tutte le CA. Nell'ultima esecuzione: 238 CA su 238 complete, 205 con una copertura interamente nel mese e 33 solo nei margini; 30 AR di recupero.

## Output e KML/KMZ
Gli output stanno in `output/` (una sottocartella per esecuzione, regole in `config/output.yaml`; `run1` e `run2` sono le esecuzioni archiviate della v1). I file KML sopra la soglia `kml.max_kml_mb` (5 MB) vengono scritti come KMZ, che si apre direttamente in Google Earth. Con la configurazione attuale: `EO_SAR_Simulation.kml` (2,3 MB), `EO_SAR_AR_TimeBar.kmz` e `EO_SAR_Scenes_TimeBar.kmz`. In `EO_SAR_AR_TimeBar` ogni AR e' visibile dall'invio alla chiusura della finestra; in `EO_SAR_Scenes_TimeBar` ogni scena e' visibile all'istante di acquisizione e per 6 h (grigio = non acquisita). Orari in UTC, dagli stessi CSV.


## Miglioramenti (run5)

- **Validazione e schema degli input** – `simulator/schema.py` valida tutti gli YAML (errori di battitura, tipi, intervalli); `validate_inputs.py` controlla AOI CSV/KML e profili finestra (colonne, ID, coordinate, tier, regole trigger, categorie senza profilo) e viene eseguito da `run_all.sh`. `Run_Summary.json` registra gli checksum degli input; `config_used/` contiene la configurazione effettiva (base + scenario).
- **Scenari** – file YAML con solo i parametri da cambiare (`scenarios/`), usati con `--scenario file.yaml` o `SCENARIO=file.yaml sh run_all.sh`.
- **Finestre dai profili** – `planning.window_profiles`: durata della finestra delle richieste planned estratta (triangolare) da `Acquisition_Window_Profiles.csv` per categoria/sottocategoria. Singola = profilo; serie "split" = profilo, al massimo la cadenza; piano ricorrente in una richiesta = profilo + (revisit-1) x cadenza. `enabled: false` ripristina la regola precedente.
- **Domanda correlata** – `events.clustering`: quota di eventi "successivi" (stessa AOI, decadimento esponenziale, posizione vicina) senza cambiare i totali; `planning.submission_rhythm`: invio planned con ritmo orario/settimanale.
- **Interfaccia web** – `python3 -I web_ui.py` (http://127.0.0.1:8765): form generato dagli YAML con i commenti come aiuto, differenze rispetto alla base, validazione, salvataggio scenari, lancio run e elenco dei risultati con link.

## Mappa AOI nell'interfaccia web

Lo sfondo di default e' **Maptoolkit** (tile vettoriali OpenStreetMap senza chiave, come nell'Explorer, disegnate con MapLibre da jsDelivr; serve internet) con i **toponimi in inglese** (`name:en`, con ripiego sui campi internazionali/locali); se non e' raggiungibile passa da solo a OpenStreetMap raster, e restano disponibili satellite Esri e nessuno sfondo. La scheda "Mappa AOI" mostra le AOI di un *set* (di default i file originali in `../input`, mai modificati) e permette di: spostarsi/zoomare (pulsanti, rotella, trascinamento, frecce da tastiera), modificare i vertici (trascina; clic sul punto arancione di un lato per aggiungerne uno; Maiusc+clic o tasto destro per eliminarlo), disegnare nuove AOI (poligono o rettangolo), importare poligoni da KML (con o senza `ExtendedData`; il nome diventa ID/nome), definire gli attributi (modulo con elenchi di categorie e sottocategorie esistenti, tier, UDM, paese, regione, padre, hazard, note; pannello per assegnarli in blocco alle AOI importate), eliminare AOI e annullare. Area, centro e bounding box sono ricalcolati dalla geometria. "Salva set AOI" scrive `aoi_sets/<nome>/AOI.csv` e `AOI.kml` (stesso schema dei master) e mostra i controlli degli input; il set scelto e' quello usato dai run lanciati dall'interfaccia (`run_all.py --aoi-set <nome>`), e il run ne conserva una copia in `aoi_used/`. Le categorie/sottocategorie nuove richiedono una regola in `events.yaml` (`aoi_rules`) e, per le finestre planned, un profilo in `Acquisition_Window_Profiles.csv` (altrimenti vale il ripiego).

## Editor dei parametri: aggiungere, eliminare, validare

- **Voci aggiungibili/eliminabili**: in ogni scheda le mappe di voci omogenee (trigger, piani di monitoraggio, modi dei sensori, pesi per tier/priorita', ...) hanno "+ Aggiungi voce" (nome + copia da una voce esistente, oppure il valore per le mappe numeriche) e una ✕ per eliminarle; le liste di regole (es. `events.aoi_rules`, dove l'ordine conta) hanno ↑ ↓ duplica ✕ e "+ Aggiungi elemento". La validazione parte da sola dopo ogni modifica (schema, coerenza tra parametri e controlli sugli input con l'AOI set selezionato) e segnala per esempio un trigger nuovo senza regola `aoi_rules` o un piano eliminato ancora usato nei pesi.
- **Scenari**: salvano solo le differenze. Una voce eliminata dalla configurazione base e' scritta come `__DELETE__`.
- **Profili finestre di acquisizione**: nella scheda `planning`, "Apri editor profili" mostra e modifica la tabella (aggiungi/duplica/elimina righe, filtro, controlli min <= nominale <= max, ID univoci, categorie delle AOI senza profilo con "Aggiungi profili mancanti" precompilati con la mediana della categoria). Il file originale non cambia: "Salva e usa nel run" crea `profile_sets/<nome>.csv` e imposta `planning.window_profiles.file` nello scenario. Il run conserva copia e checksum del file usato (`config_used/Acquisition_Window_Profiles.csv`).

## Help (wiki) nell'interfaccia web

Il pulsante **Help** apre una guida in stile wiki (19 pagine con indice, ricerca e link incrociati) che spiega la logica del simulatore: classi di richiesta, periodo simulato, sensori ed esiti, planned sui siti, coverage e recupero, eventi e clustering, tip&cue, priorita', calibrazione, casualita', file prodotti, validazione, uso dell'interfaccia, esempi e glossario. I numeri in azzurro sono i **valori attuali della configurazione aperta** (evidenziati in giallo se diversi dalla base). Il testo sta in `help.html` (una `<article>` per pagina) ed e' servito da `/help`: per aggiornare la guida basta modificare quel file.

## Test automatici e sicurezza dell'interfaccia locale

- **Test**: `python3 -I run_tests.py -v` (solo libreria standard, circa 16 s; su Windows `TEST.bat` nel pacchetto). Verificano: determinismo (stesso seme = stessi risultati), confronto con i valori di riferimento in `tests/golden.json` (KPI e hash dei file; il confronto esatto e' saltato se cambia la versione di numpy, perche' numpy non garantisce gli stessi flussi casuali tra versioni), tolleranza del budget, `validate_sim.py` senza fallimenti, schema e `__DELETE__` degli scenari, e la sicurezza dell'interfaccia. Dopo una modifica *voluta* dei risultati si rigenera il riferimento con `python3 -I tests/make_golden.py`. Su GitHub i test girano a ogni push (`.github/workflows/tests.yml`).
- **Sicurezza** (`web_ui.py`): il server ascolta solo su 127.0.0.1 e inoltre (1) accetta solo richieste con `Host` localhost (blocca il DNS rebinding); (2) per ogni POST richiede `Content-Type: application/json`, un token di sessione nell'intestazione `X-CSRF-Token` (inserito solo nella pagina servita, quindi non leggibile da altri siti), un `Origin` uguale alla pagina e nessun `Sec-Fetch-Site` cross-site; il preflight CORS non e' mai concesso; (3) limita la dimensione del corpo (20 MB) e risponde 400 a JSON non valido; (4) aggiunge `X-Frame-Options: DENY`, `nosniff` e `no-store`; (5) uno scenario salvato dall'interfaccia non puo' indicare un file profili fuori da `profile_sets/` o dal file originale, e un run accetta solo set di AOI esistenti. Il token cambia a ogni avvio: dopo un riavvio del server ricarica la pagina (F5).
- **Output fuori dal repository**: `eo_sar_sim/output/` e' in `.gitignore` (i run restano sul disco ma non vengono piu' versionati).

## Orbite e ora del giorno (opzionale)
`config/orbit.yaml` (tab `orbit`): orbita eliosincrona circolare (default 550 km, inclinazione ~97,6°). Piani EO: discendente 10:30 (peso 0,6) e 13:30 (0,4); SAR dawn/dusk con LTAN 18:00, passaggi ascendenti e discendenti. Il modello serve solo a dare orari di acquisizione realistici alle scene richieste: non modella i singoli satelliti né cambia il numero di scene. Se nella finestra non c'è un passaggio, la scena mantiene un orario uniforme e `Pass_Aligned=False`. Nuove colonne: `Local_Solar_Time`, `Pass_Aligned`. Si disattiva con `enabled: false`.

## Stagionalita' e clima (opzionale)
`config/season.yaml` (tab `season`), spento di default: i risultati restano quelli del mese generico. Acceso, con un mese di riferimento (default aprile) agisce su tre effetti separati: numero e posizione degli eventi (Flood, Wildfire, Cyclone per fascia di latitudine), nuvolosita' tipica del luogo che scala il successo delle scene EO, elevazione solare minima per le scene EO allineate a un passaggio. Nuove colonne EO: `Sun_Elevation_Deg`, `Cloud_Climatology_pct`. Lo scenario `scenarios/stagione_aprile.yaml` accende tutto.

## Stile Leonardo / e-GEOS
L'interfaccia usa un tema in `brand/brand.css` (colori approssimati, modificabili) e mostra in alto i loghi se in `brand/` ci sono `logo_leonardo.svg|png` e `logo_egeos.svg|png`. I loghi ufficiali non sono inclusi: copiali dalla comunicazione aziendale (vedi `brand/LEGGIMI.txt`).

## Import KML con controllo delle sovrapposizioni
Nell'editor AOI, "Importa KML" confronta ogni poligono nuovo con le AOI del set aperto e con gli altri del file (`simulator/overlap.py`, Python puro). Se ci sono duplicati, AOI contenute, contenitori, sovrapposizioni parziali o ID gia' usati, un wizard mostra il riepilogo e propone per ciascuna un'azione modificabile: mantieni entrambe, mantieni come figlia (`Parent_AOI_ID`), scarta la nuova, sostituisci la geometria dell'esistente. Niente si salva finche' non premi "Salva set AOI".

## Statistiche nell'Explorer
Pannello sulla mappa con AR aperte, scene, quota acquisita, ripartizione per classe e sensore e AOI con piu' scene, calcolato su intervallo e filtri. Si puo' restringere all'area inquadrata ("Area visibile") e passare da barre a torte.

## Mix dei modi nel budget
`budget.mode_mix.pct`: quota % delle scene del mese per ogni modo di `sensors.yaml` (somma 100); un modo nuovo compare da solo in tutti i tab che elencano modi. Il tab budget mostra le scene obiettivo per modo e i km2 ottici equivalenti. Con `calibrate: true` la calibrazione corregge i pesi dei modi (e l'intensita' della coverage per ScanSAR) oltre al totale. Il risultato (obiettivo, effettivo, scostamento, limiti strutturali) e' in `Run_Summary.json` e nella vista Budget dell'Explorer, che ha anche una Help propria.

## Versioni, aggiornamenti e dati (dalla 2.14)
- `VERSION` e `CHANGELOG.md`; ogni versione ha un tag git `vX.Y` e un pacchetto completo `EO_SAR_Simulator_vX.Y.zip` (`python3 -I windows/make_package.py [dest]`, con `MANIFEST.json`).
- Dati dell'utente separati dal programma (`simulator/paths.py`): `$EO_SAR_DATA`, altrimenti `../dati` se esiste (pacchetto Windows), altrimenti la cartella del programma (sviluppo). Contiene `output`, `scenarios`, `aoi_sets`, `profile_sets`.
- `tools/datamgr.py`: `migrate` (sposta in `dati` i dati della vecchia struttura), `import` (copia da un'altra installazione, run rinumerati se serve), `manifest`, `changed`.
- Windows: `AGGIORNA.bat` (backup in `versioni\` e aggiornamento da zip), `RIPRISTINA.bat`, `IMPORTA_DATI.bat`.
