# Simulatore EO/SAR v2 – AOI_Master_UDM_384

Simula un **mese generico** di richieste di acquisizione (AR) e di scene. Non applica nessuna stagionalita'
(illuminazione, meteo, eventi naturali): la data in `config/calendar.yaml` e' solo un'ancora per i timestamp ISO-8601 UTC.

## Esecuzione
```
python3 -I run_simulation.py ../input/AOI_Master_UDM_384.csv ../input/AOI_Master_UDM_384.kml output_v2   # [--config config] [--eligible-only]
python3 -I validate_sim.py   ../input/AOI_Master_UDM_384.csv output_v2
python3 -I export_sim.py     ../input/AOI_Master_UDM_384.csv output_v2      # XLSX + KML
python3 -I build_explorer.py ../input/AOI_Master_UDM_384.csv output_v2   # mappa + time bar (HTML) e controllo di coerenza con CSV/XLSX/KML
python3 -I export_kml_time.py output_v2                                      # KML/KMZ con time bar per Google Earth (AR e scene)
python3 -I make_config_docs.py                                              # rigenera docs/CONFIG.md dai commenti YAML
```
Servono pandas, numpy, PyYAML, xlsxwriter. Con lo stesso seme e la stessa configurazione i risultati sono identici; le config usate sono copiate in `output_v2/config_used/`.

## Configurazione (tutta la logica e' fuori dal codice)
`config/*.yaml` (calendar, geometry, sensors, coverage, tipcue, events, planning, budget). Ogni parametro e' commentato; la tabella completa e' in `docs/CONFIG.md`. `simulator/config.py` valida i file prima di ogni run.

## Modello
- **Budget**: l'obiettivo e' sulle **scene** (18.000 nel mese, tolleranza 15%); il numero di AR e' un risultato. Un fattore di intensita' globale viene calibrato (`budget.yaml`).
- **Periodo**: il mese piu' 5-10 giorni prima e 5-10 giorni dopo (estratti una volta per run), cosi' a inizio mese ci sono gia' richieste in corso. I KPI sono calcolati sul solo mese.
- **Coverage (CA)**: passaggi ripetuti a bassa risoluzione, ScanSAR per le aree grandi e Stripmap per quelle piu' piccole (soglia in `coverage.yaml`); le scene per passaggio derivano dall'area.
- **Tip&Cue**: circa il 50% delle scene a bassa risoluzione acquisite genera una AR ad alta risoluzione (EO VHR, Spotlight o Stripmap) con TA dentro la scena di origine; finestra 12-24 h (15% dei casi 6-8 h) dall'invio.
- **Trigger di evento**: tipo coerente con l'AOI (`events.aoi_rules`, vince la prima regola). Ogni evento e' una catena di AR collegate, con finestra dall'invio, al massimo 24 h.
- **Planned su siti**: DAILY e EVERY_48H sono materializzati come una AR per revisit (finestra = cadenza); WEEKLY, TWICE_WEEKLY e SINGLE_SHOT come una AR sola con finestra proporzionale a tipo di sensore, priorita' e ripetizioni. Il confronto A/B si fa con `planning.materialization_override`.

## Risultato di riferimento (`output_v2`, seme della config)
18.114 scene nel mese (+0,6% sul target), 6.668 AR; priorita' 26/42/21/11 (P1-P4); 0 controlli falliti su `validate_sim.py`.

## Limiti
- Gli esiti (scena acquisita o no) usano probabilita' semplici e generiche, senza meteo ne' illuminazione.
- I TA dei cue sono posizionati a caso dentro la scena a bassa risoluzione, non su oggetti reali.
- Le AOI militari non verificate (118) hanno tier "UNSET".
- Il repository e' pubblico e contiene dati su siti militari: valutare se mantenerlo cosi'.
- I file della v1 (`*_udm384*`) hanno ancora "202701" nel nome: e' solo un'etichetta.

## Esploratore (mappa + time bar)
`output_v2/EO_SAR_Explorer.html` e' un file unico con i dati incorporati: si apre nel browser (serve internet per la base cartografica: Maptoolkit (dati OpenStreetMap, senza chiave) con ripiego automatico su Esri e OpenStreetMap). Date e orari sono in UTC, come nei CSV. `build_explorer.py` lo rigenera dagli stessi CSV e verifica che AR, scene del mese, XLSX e KML siano coerenti.

## KML con time bar (Google Earth)
`export_kml_time.py` scrive `EO_SAR_AR_TimeBar.kmz` (ogni AR e' visibile dall'invio alla chiusura della finestra) e `EO_SAR_Scenes_TimeBar.kmz` (ogni scena e' visibile all'istante di acquisizione e per 6 h, parametro opzionale; grigio = non acquisita). Orari in UTC, dagli stessi CSV; lo script verifica che i placemark siano quanti le righe dei CSV.

I file KML vengono generati solo in formato KMZ (KML compresso, si apre direttamente in Google Earth). `sh run_all.sh [cartella]` esegue l'intero flusso: simulazione, validazione, XLSX e KMZ, esploratore HTML, KMZ con time bar.
