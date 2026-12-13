# Riferimento della configurazione

Generato da `make_config_docs.py` a partire dai commenti dei file in `config/`. Non modificare a mano: per cambiare una descrizione, modifica il commento nel file YAML e rigenera.

## `calendar.yaml`

CALENDARIO DELLA SIMULAZIONE  
Il mese simulato e' un mese GENERICO: la data serve solo come ancora per i timestamp ISO-8601 UTC.  
Il modello non applica nessuna stagionalita' (illuminazione, meteo, eventi naturali): ogni mese e' equivalente.

| Parametro | Valore | Descrizione |
|---|---|---|
| `reference_month_start` | 2027-01-01 | Primo giorno (UTC) del mese simulato. I KPI mensili sono calcolati su [inizio, inizio + month_days). |
| `month_days` | 31 | Durata del mese simulato, in giorni. |
| `warmup_days` | [5, 10] | Giorni simulati PRIMA dell'inizio del mese: intervallo [min, max], estratto a caso una volta per run. Servono perche' a inizio mese ci siano gia' richieste in corso (nessuna rampa iniziale). |
| `cooldown_days` | [5, 10] | Giorni simulati DOPO la fine del mese: intervallo [min, max], estratto a caso una volta per run. Le richieste del mese possono chiudersi dopo il suo termine; scene e AR dei margini restano nei file con un flag. |
| `seed` | 20270201 | Seme del generatore casuale: stesso seme e stessa configurazione danno gli stessi risultati. |

## `geometry.yaml`

GEOMETRIA: COME DALLE AOI SI DERIVANO TARGET AREA (TA) E COVERAGE AREA (CA)

| Parametro | Valore | Descrizione |
|---|---|---|
| `disaster_category` | Disaster Monitoring | Categoria delle AOI di tipo disaster (vengono monitorate solo con richieste triggered). |
| `site_max_area_km2` | 1000 | AOI non disaster con area <= soglia (km2) sono "siti": 1 TA coincide con il poligono dell'AOI. |
| `coverage_cell_target_km2` | 100000 | AOI piu' grandi della soglia sono "estese": vengono divise in CA a griglia. Dimensione indicativa di un CA in km2 (numero di CA per AOI = area / valore, arrotondato per eccesso). |
| `max_ca_per_aoi` | 10 | Numero massimo di CA per singola AOI estesa. |
| `event_ta_km2` | (sezione) | Dimensione (km2) del TA evento, posto a caso dentro una AOI estesa quando arriva un trigger (non tip&cue). |
| `event_ta_km2.default` | 100 | Valore usato se il trigger non e' elencato sotto. |
| `event_ta_km2.Military Escalation` | 1000 |  |
| `event_ta_km2.Naval Deployment` | 2000 |  |
| `event_ta_km2.Missile Launch` | 100 |  |
| `event_ta_km2.Cable Cut` | 300 |  |
| `event_ta_km2.Oil Spill` | 500 |  |
| `event_ta_km2.Port Disruption` | 100 |  |

## `sensors.yaml`

MODELLO DEI SENSORI E DELL'ESITO DELLE ACQUISIZIONI

| Parametro | Valore | Descrizione |
|---|---|---|
| `modes` | (sezione) | Parametri per modo di acquisizione. |
| `modes.EO_VHR` | (sezione) |  |
| `modes.EO_VHR.sensor` | EO | Tipo di sensore (EO o SAR). |
| `modes.EO_VHR.gsd_m` | 0.3 | Risoluzione a terra in metri. |
| `modes.EO_VHR.swath_km` | 8 | Larghezza di swath in km. |
| `modes.EO_VHR.scene_km2` | 64 | Area nominale di una scena in km2. |
| `modes.EO_VHR.scenes_per_revisit_target` | 1 | Scene per revisit quando il modo e' usato su un Target (framework: EO 1, Spotlight 1, Stripmap 2). |
| `modes.SPOTLIGHT` | (sezione) |  |
| `modes.SPOTLIGHT.sensor` | SAR | Tipo di sensore (EO o SAR). |
| `modes.SPOTLIGHT.gsd_m` | 0.4 | Risoluzione a terra in metri. |
| `modes.SPOTLIGHT.swath_km` | 10 | Larghezza di swath in km. |
| `modes.SPOTLIGHT.scene_km2` | 100 | Area nominale di una scena in km2. |
| `modes.SPOTLIGHT.scenes_per_revisit_target` | 1 | Scene per revisit quando il modo e' usato su un Target (framework: EO 1, Spotlight 1, Stripmap 2). |
| `modes.STRIPMAP` | (sezione) |  |
| `modes.STRIPMAP.sensor` | SAR | Tipo di sensore (EO o SAR). |
| `modes.STRIPMAP.gsd_m` | 3 | Risoluzione a terra in metri. |
| `modes.STRIPMAP.swath_km` | 30 | Larghezza di swath in km. |
| `modes.STRIPMAP.scene_km2` | 900 | Area nominale di una scena in km2. |
| `modes.STRIPMAP.scenes_per_revisit_target` | 2 | Scene per revisit quando il modo e' usato su un Target (framework: EO 1, Spotlight 1, Stripmap 2). |
| `modes.SCANSAR` | (sezione) |  |
| `modes.SCANSAR.sensor` | SAR | Tipo di sensore (EO o SAR). |
| `modes.SCANSAR.gsd_m` | 15 | Risoluzione a terra in metri. |
| `modes.SCANSAR.swath_km` | 100 | Larghezza di swath in km. |
| `modes.SCANSAR.scene_km2` | 10000 | Area nominale di una scena in km2. |
| `modes.SCANSAR.scenes_per_revisit_target` | None | ScanSAR non e' usato su Target: le scene per Coverage si calcolano dall'area (vedi coverage.yaml). |
| `target_allowed_modes` | ['EO_VHR', 'SPOTLIGHT', 'STRIPMAP'] | Modi ammessi per le richieste su Target (regola 6 del framework). |
| `coverage_allowed_modes` | ['STRIPMAP', 'SCANSAR'] | Modi ammessi per le richieste su Coverage (regole 1 e 5 del framework: mai Spotlight). |
| `max_cloud_cover_pct_by_priority` | (sezione) | Massima copertura nuvolosa richiesta (%) per le richieste EO, in base alla priorita'. |
| `max_cloud_cover_pct_by_priority.P1` | 10 |  |
| `max_cloud_cover_pct_by_priority.P2` | 20 |  |
| `max_cloud_cover_pct_by_priority.P3` | 30 |  |
| `max_cloud_cover_pct_by_priority.P4` | 30 |  |
| `success_probability` | (sezione) | Probabilita' che una scena pianificata venga acquisita (modello semplice, climatologia generica, senza stagionalita'). |
| `success_probability.SAR` | 0.97 | Probabilita' per le scene SAR (indipendenti dalle nuvole). |
| `success_probability.EO_by_cloud_cap_pct` | (sezione) | Probabilita' per le scene EO, in funzione del limite di nuvolosita' richiesto (%): limite piu' largo, piu' successo. |
| `success_probability.EO_by_cloud_cap_pct.10` | None |  |
| `success_probability.EO_by_cloud_cap_pct.20` | None |  |
| `success_probability.EO_by_cloud_cap_pct.30` | None |  |

## `orbit.yaml`

ORBITE E ORA DEL GIORNO DELLE ACQUISIZIONI  
Serve solo a dare orari REALISTICI alle scene: la domanda (richieste, finestre, quantita') non cambia. Ogni piano orbitale e' eliosincrono e  
quasi polare: passa sempre alla stessa ora solare locale (LTAN/LTDN), che varia leggermente con la latitudine. L'orario UTC di una scena e' quello  
del passaggio sul punto, cioe' ora solare locale meno longitudine/15, scelto tra i passaggi che cadono nella finestra di acquisizione.  
Con enabled: false l'orario di ogni scena e' uniforme nella finestra (comportamento precedente). Non e' una propagazione orbitale: nessun calcolo  
delle tracce a terra, della visibilita' o dei conflitti.

| Parametro | Valore | Descrizione |
|---|---|---|
| `enabled` | True | false = orari uniformi nella finestra. |
| `altitude_km` | 550 | Altitudine media (km): da qui si calcola l'inclinazione dell'orbita eliosincrona (circa 97,6 gradi a 550 km). |
| `access_jitter_h` | 0.3 | Tolleranza sull'orario di passaggio (ore, +/-): una scena puo' essere acquisita da un'orbita vicina inclinando il sensore, e il passaggio sul punto slitta di qualche decina di minuti. |
| `eo_planes` | 2 elementi (tabella sotto) | Piani orbitali per le richieste EO (EO_VHR). node: nodo di riferimento (ascending = ascendente, descending = discendente), local_time_h: ora solare locale di quel nodo all'equatore (ore decimali, 10.5 = 10:30), passes: passaggi usati (ascending, descending o both), weight: quota relativa di acquisizioni su quel piano. L'ottico acquisisce di giorno: di norma passaggio discendente alle 10:30 o simili. |
| `sar_planes` | 1 elementi (tabella sotto) | Piani orbitali per le richieste SAR (Spotlight, Stripmap, ScanSAR). Il SAR acquisisce anche di notte: configurazione dawn-dusk (nodo ascendente alle 18:00, quindi discendente alle 06:00) con entrambi i passaggi. |

### `eo_planes`

Piani orbitali per le richieste EO (EO_VHR). node: nodo di riferimento (ascending = ascendente, descending = discendente), local_time_h: ora solare locale di quel nodo all'equatore (ore decimali, 10.5 = 10:30), passes: passaggi usati (ascending, descending o both), weight: quota relativa di acquisizioni su quel piano. L'ottico acquisisce di giorno: di norma passaggio discendente alle 10:30 o simili.

| # | name | node | local_time_h | passes | weight |
|---|---|---|---|---|---|
| 1 | EO_1030_desc | descending | 10.5 | descending | 0.6 |
| 2 | EO_1330_desc | descending | 13.5 | descending | 0.4 |

### `sar_planes`

Piani orbitali per le richieste SAR (Spotlight, Stripmap, ScanSAR). Il SAR acquisisce anche di notte: configurazione dawn-dusk (nodo ascendente alle 18:00, quindi discendente alle 06:00) con entrambi i passaggi.

| # | name | node | local_time_h | passes | weight |
|---|---|---|---|---|---|
| 1 | SAR_dawn_dusk | ascending | 18.0 | both | 1.0 |

## `season.yaml`



| Parametro | Valore | Descrizione |
|---|---|---|
| `enabled` | False | STAGIONALITA' E CLIMA (opzionale, spento di default) Con enabled: false il simulatore rappresenta un mese generico, come prima: nessun effetto stagionale. Con enabled: true si sceglie un mese di riferimento (es. aprile) e si accendono, separatamente, tre effetti: - events: quanti eventi naturali accadono e dove (alluvioni, incendi, cicloni dipendono dal mese e dall'emisfero); - cloud: la nuvolosita' tipica del posto e del mese cambia la probabilita' di successo delle scene ottiche; - solar: le scene ottiche con il Sole troppo basso (alte latitudini d'inverno) non sono utilizzabili. Sono modelli semplici e indicativi, da tarare sui dati reali. Servono per rendere realistiche le richieste e gli esiti, non per prevedere il meteo. |
| `month` | 4 | Mese di riferimento (1-12) per eventi, nuvole e posizione del Sole. null = il mese della data iniziale in calendar.yaml. |
| `events` | (sezione) | EFFETTO 1 - eventi naturali |
| `events.enabled` | True |  |
| `events.tropic_deg` | 23.5 | Confini delle fasce di latitudine (gradi): nord = lat >= tropic_deg, sud = lat <= -tropic_deg, altrimenti tropici. |
| `events.monthly_shape` | (sezione) | Fattore mensile (gen..dic) del numero di eventi per tipo e fascia. Ogni riga e' normalizzata a media 1 sull'anno: conta solo la forma (il mese medio resta quello di events.yaml). I trigger non elencati non hanno stagionalita'. |
| `events.monthly_shape.Flood` | (sezione) |  |
| `events.monthly_shape.Flood.north` | [0.6, 0.6, 0.8, 1.0, 1.2, 1.4, 1.5, 1.4, 1.1, 0.9, 0.7, 0.6] |  |
| `events.monthly_shape.Flood.tropics` | [0.7, 0.7, 0.8, 1.0, 1.2, 1.3, 1.4, 1.4, 1.3, 1.1, 0.9, 0.7] |  |
| `events.monthly_shape.Flood.south` | [1.5, 1.4, 1.2, 1.0, 0.8, 0.7, 0.6, 0.6, 0.7, 0.9, 1.1, 1.4] |  |
| `events.monthly_shape.Wildfire` | (sezione) |  |
| `events.monthly_shape.Wildfire.north` | [0.3, 0.3, 0.5, 0.7, 0.9, 1.3, 1.8, 1.9, 1.5, 0.9, 0.5, 0.3] |  |
| `events.monthly_shape.Wildfire.tropics` | [1.3, 1.3, 1.2, 0.9, 0.7, 0.6, 0.7, 1.0, 1.4, 1.3, 1.0, 1.1] |  |
| `events.monthly_shape.Wildfire.south` | [1.6, 1.5, 1.2, 0.8, 0.5, 0.3, 0.3, 0.4, 0.7, 1.1, 1.4, 1.7] |  |
| `events.monthly_shape.Cyclone` | (sezione) |  |
| `events.monthly_shape.Cyclone.north` | [0.1, 0.1, 0.1, 0.2, 0.4, 0.7, 1.2, 2.2, 3.0, 2.2, 0.9, 0.3] |  |
| `events.monthly_shape.Cyclone.tropics` | [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0] |  |
| `events.monthly_shape.Cyclone.south` | [2.8, 3.0, 2.5, 1.3, 0.4, 0.1, 0.05, 0.05, 0.1, 0.3, 0.8,... |  |
| `cloud` | (sezione) | EFFETTO 2 - nuvolosita' (scene ottiche) |
| `cloud.enabled` | True |  |
| `cloud.reference_cloud_pct` | 55 | Nuvolosita' media globale (%) a cui valgono le probabilita' di sensors.yaml (success_probability.EO_by_cloud_cap_pct). Un posto piu' nuvoloso di questo riduce il successo, uno piu' sereno lo aumenta: la media globale resta quella calibrata. |
| `cloud.concentration` | 2.0 | Quanto e' "a U" la distribuzione della nuvolosita' di una singola scena (Beta con questa concentrazione): basso = scene o sereni o coperte. |
| `cloud.sensitivity` | 0.35 | Sensibilita' (esponente, 0 = nessun effetto, 1 = rapporto pieno tra le probabilita' di scena serena). Il valore pieno e' troppo severo perche' le probabilita' di sensors.yaml includono gia' i tentativi ripetuti dentro la finestra: 0.35 e' un compromesso da tarare. |
| `cloud.factor_range` | [0.5, 1.25] | Limiti del fattore moltiplicativo applicato alla probabilita' di successo [min, max]. |
| `cloud.bands` | 5 elementi (tabella sotto) | Nuvolosita' media (%) per fascia di latitudine assoluta: media annua, ampiezza della variazione stagionale e mese del massimo nell'emisfero nord (nel sud il massimo e' sei mesi dopo). Valori indicativi da climatologie satellitari. |
| `cloud.aoi_override` | (sezione) | Sostituzione per singola AOI: nuvolosita' media (%) nel mese di riferimento, ad esempio {AOI_ID: 25} per un deserto. |
| `solar` | (sezione) | EFFETTO 3 - illuminazione solare (scene ottiche) |
| `solar.enabled` | True |  |
| `solar.min_sun_elevation_deg` | 15 | Elevazione minima del Sole (gradi) per una scena ottica utilizzabile. Vale per le scene allineate a un passaggio (orbit.yaml abilitato). |

### `cloud.bands`

Nuvolosita' media (%) per fascia di latitudine assoluta: media annua, ampiezza della variazione stagionale e mese del massimo nell'emisfero nord (nel sud il massimo e' sei mesi dopo). Valori indicativi da climatologie satellitari.

| # | lat_min | lat_max | mean_pct | amplitude_pct | peak_month_north |
|---|---|---|---|---|---|
| 1 | 0 | 10 | 62 | 6 | 8 |
| 2 | 10 | 25 | 45 | 12 | 8 |
| 3 | 25 | 40 | 50 | 10 | 1 |
| 4 | 40 | 60 | 72 | 6 | 1 |
| 5 | 60 | 90 | 70 | 8 | 9 |

## `coverage.yaml`

COVERAGE: COPERTURA A BASSA RISOLUZIONE DELLE AOI ESTESE, RIPETUTA PIU' VOLTE NEL MESE  
Ogni passaggio di copertura di un CA e' una richiesta (AR) planned di tipo Coverage con una scena per ogni cella  
della griglia che copre il CA. Le scene acquisite sono i "tip" da cui nascono i tip&cue (vedi tipcue.yaml).

| Parametro | Valore | Descrizione |
|---|---|---|
| `overlap_fraction` | 0.1 | Sovrapposizione tra scene adiacenti (frazione): scene necessarie = area / (area scena x (1 - sovrapposizione)). |
| `stripmap_max_scenes` | 40 | Un CA che si copre con al massimo questo numero di scene Stripmap usa Stripmap (aree marine piccole); altrimenti usa ScanSAR (aree grandi: Mediterraneo, rotta artica, Mar Cinese, ...). |
| `scenes_per_day` | 2.5 | Velocita' di acquisizione assunta per dimensionare la finestra di una copertura: scene al giorno. Esempio: 10 scene ScanSAR / 2.5 = 4 giorni di finestra. |
| `min_window_h` | 48 | Finestra minima di acquisizione di un passaggio di copertura, in ore. |
| `max_window_h` | 192 | Finestra massima di acquisizione di un passaggio di copertura, in ore. |
| `passes_per_ca_per_month` | (sezione) | Passaggi di copertura al mese per CA, in base alla priorita' tier dell'AOI ("UNSET" = tier assente). I valori sono medie: il numero effettivo e' arrotondato in modo casuale e i passaggi sono distribuiti nel tempo. |
| `passes_per_ca_per_month.Tier 1` | 2.0 |  |
| `passes_per_ca_per_month.Tier 2` | 1.6 |  |
| `passes_per_ca_per_month.Tier 3` | 1.0 |  |
| `passes_per_ca_per_month.UNSET` | 1.0 |  |
| `lead_time_h` | (sezione) | Ore tra l'invio della richiesta e l'inizio della finestra, per priorita': intervallo [min, max]. |
| `lead_time_h.P1` | [2, 12] |  |
| `lead_time_h.P2` | [6, 36] |  |
| `lead_time_h.P3` | [12, 72] |  |
| `lead_time_h.P4` | [24, 120] |  |
| `priority_mix` | (sezione) | Quota di richieste di coverage per priorita' (somma = 1), assegnata in base al tier dell'AOI. |
| `priority_mix.P1` | 0.25 |  |
| `priority_mix.P2` | 0.45 |  |
| `priority_mix.P3` | 0.2 |  |
| `priority_mix.P4` | 0.1 |  |
| `recovery` | (sezione) | RECUPERO DELLE SCENE DI COPERTURA NON ACQUISITE Ogni CA deve avere almeno una copertura completa (tutte le celle acquisite) entro la fine del periodo simulato; puo' cadere anche nei giorni prima o dopo il mese. Se nessun passaggio e' completo, il passaggio con meno celle mancanti riceve richieste di recupero (AR planned di coverage, piano COVERAGE_RECOVERY) solo per le celle mancanti. Le scene di recupero possono fallire a loro volta. |
| `recovery.enabled` | True | Attiva il recupero (false = nessuna garanzia di copertura completa). |
| `recovery.max_retries` | 3 | Numero massimo di richieste di recupero consecutive per un passaggio. |
| `recovery.resubmit_delay_h` | [1, 12] | Ore tra la chiusura della finestra della richiesta precedente e l'invio del recupero: [min, max]. |
| `recovery.min_window_h` | 24 | Finestra minima di una richiesta di recupero, in ore (un recupero e' piu' breve di un passaggio completo). |
| `recovery.grace_h` | 96 | Margine oltre la fine del periodo simulato, in ore, entro cui un recupero puo' ancora chiudersi: serve ai passaggi che finiscono a ridosso della fine. Una copertura completa e' considerata ottenuta se tutte le celle sono acquisite entro la fine del periodo + questo margine. |
| `recovery.tight_min_window_h` | 6 | Se non c'e' tempo per un recupero normale prima dell'orizzonte (passaggio che chiude a ridosso della fine), si prova un recupero "stretto": ritardo e anticipo minimi e finestra fino all'orizzonte, purche' duri almeno questo numero di ore (altrimenti nessun recupero). |
| `recovery.lead_time_fraction` | 0.25 | I recuperi sono urgenti: il tempo tra invio e inizio finestra e' preso dal tratto basso dell'intervallo lead_time_h della priorita' (frazione dell'ampiezza dell'intervallo: 0.25 = il primo quarto). |

## `tipcue.yaml`

TIP & CUE: ACQUISIZIONI AD ALTA RISOLUZIONE ATTIVATE DALLE SCENE DI COVERAGE  
Una scena di coverage acquisita (tip) puo' generare una richiesta triggered ad alta risoluzione, ottica o SAR (cue).  
Il cue cade dentro la scena che lo ha generato, parte dopo il tempo di rilevamento e non genera altri cue.

| Parametro | Valore | Descrizione |
|---|---|---|
| `trigger_name` | Tip&Cue | Valore di Trigger_Type scritto nelle richieste cue. |
| `source_modes` | ['STRIPMAP', 'SCANSAR'] | Solo le scene acquisite con questi modi (bassa risoluzione) possono generare cue. |
| `only_acquired_scenes` | True | Se true, solo le scene con esito "Acquired" generano cue. |
| `cue_probability` | (sezione) | Probabilita' che una scena di bassa risoluzione generi un cue. |
| `cue_probability.default` | 0.5 | Valore usato per le categorie non elencate sotto (circa il 50% delle scene). |
| `cue_probability.by_category` | (sezione) | Valori per categoria di AOI (corridoi cavi: meno anomalie da verificare). |
| `cue_probability.by_category.Telecom` | 0.35 |  |
| `detection_latency_min` | [10, 90] | Tempo tra l'acquisizione della scena e l'invio della richiesta cue (rilevamento + analisi), in minuti: [min, max]. |
| `window_h` | [12, 24] | Durata della finestra di acquisizione del cue, in ore: [min, max]. La finestra inizia all'invio della richiesta. |
| `short_window` | (sezione) | Parte dei cue ha una finestra molto breve. |
| `short_window.probability` | 0.15 | Probabilita' di finestra breve. |
| `short_window.window_h` | [6, 8] | Durata della finestra breve, in ore: [min, max]. |
| `target_area_km2` | 9 | Area (km2) del Target creato per il cue. |
| `modes` | (sezione) | Modo di acquisizione del cue: pesi relativi (EO_VHR ottico, SPOTLIGHT e STRIPMAP SAR). |
| `modes.default` | (sezione) | Pesi usati per le categorie non elencate. |
| `modes.default.EO_VHR` | 0.4 |  |
| `modes.default.SPOTLIGHT` | 0.4 |  |
| `modes.default.STRIPMAP` | 0.2 |  |
| `modes.by_category` | (sezione) | Pesi per categoria di AOI. |
| `modes.by_category.Maritime` | (sezione) |  |
| `modes.by_category.Maritime.EO_VHR` | 0.35 |  |
| `modes.by_category.Maritime.SPOTLIGHT` | 0.45 |  |
| `modes.by_category.Maritime.STRIPMAP` | 0.2 |  |

## `events.yaml`

TRIGGER DI EVENTO (naturali, di sicurezza, infrastrutturali) E REGOLE DI COERENZA CON IL TIPO DI AOI  
Ogni evento genera una SERIE POST-EVENTO: una catena di richieste (AR) collegate, ciascuna con finestra di acquisizione  
che inizia all'invio della richiesta e dura al massimo 24 h. Il tip&cue e' configurato in tipcue.yaml.

| Parametro | Valore | Descrizione |
|---|---|---|
| `priority_mix` | (sezione) | Quota di eventi per priorita' (somma = 1) usata se un trigger non ha un proprio priority_mix; tutte le richieste di una serie hanno la stessa priorita'. |
| `priority_mix.P1` | 0.85 |  |
| `priority_mix.P2` | 0.15 |  |
| `large_aoi_event_mode` | STRIPMAP | Modo usato per i trigger su AOI estese (il TA evento e' grande: Spotlight e VHR avrebbero una copertura minima). |
| `clustering` | (sezione) | DOMANDA CORRELATA: eventi che si innescano a catena Una parte degli eventi di certi trigger sono "eventi successivi" di un altro evento dello stesso tipo (repliche sismiche, nuove ondate di piena, propagazione di incendi): stessa AOI, istante successivo con decadimento esponenziale (media decay_h ore), posizione entro radius_km dal primo. Il numero di eventi per trigger NON cambia: cambia solo la distribuzione nel tempo e nello spazio (eventi a grappoli invece che uniformi). |
| `clustering.enabled` | True |  |
| `clustering.triggers` | (sezione) |  |
| `clustering.triggers.Earthquake` | (sezione) |  |
| `clustering.triggers.Volcano` | (sezione) |  |
| `clustering.triggers.Flood` | (sezione) |  |
| `clustering.triggers.Wildfire` | (sezione) |  |
| `triggers` | (sezione) | Parametri per tipo di trigger. Il numero totale di richieste di una serie e' ceil(revisits_total / revisits_per_ar). |
| `triggers.Earthquake` | (sezione) |  |
| `triggers.Earthquake.monthly_count` | 45 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Earthquake.latency_min` | [15, 60] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Earthquake.revisits_total` | 6 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Earthquake.scenes_per_revisit` | 2 | Scene per revisit (template del framework). |
| `triggers.Earthquake.nominal_interval_h` | 12 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Earthquake.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Earthquake.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Earthquake.short_window_probability` | 0.3 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Earthquake.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Earthquake.modes` | (sezione) |  |
| `triggers.Earthquake.modes.STRIPMAP` | 1 |  |
| `triggers.Volcano` | (sezione) |  |
| `triggers.Volcano.monthly_count` | 25 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Volcano.latency_min` | [15, 120] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Volcano.revisits_total` | 6 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Volcano.scenes_per_revisit` | 2 | Scene per revisit (template del framework). |
| `triggers.Volcano.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Volcano.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Volcano.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Volcano.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Volcano.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Volcano.modes` | (sezione) |  |
| `triggers.Volcano.modes.STRIPMAP` | 1 |  |
| `triggers.Tsunami` | (sezione) |  |
| `triggers.Tsunami.monthly_count` | 10 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Tsunami.latency_min` | [10, 60] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). ASSUNTO: il framework non definisce latenza e template dello Tsunami. |
| `triggers.Tsunami.revisits_total` | 6 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Tsunami.scenes_per_revisit` | 2 | Scene per revisit (template del framework). |
| `triggers.Tsunami.nominal_interval_h` | 12 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Tsunami.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Tsunami.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Tsunami.short_window_probability` | 0.3 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Tsunami.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Tsunami.modes` | (sezione) |  |
| `triggers.Tsunami.modes.STRIPMAP` | 1 |  |
| `triggers.Flood` | (sezione) |  |
| `triggers.Flood.monthly_count` | 18 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Flood.latency_min` | [60, 360] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Flood.revisits_total` | 4 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Flood.scenes_per_revisit` | 12 | Scene per revisit (template del framework). |
| `triggers.Flood.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Flood.revisits_per_ar` | 1 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Flood.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Flood.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Flood.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Flood.modes` | (sezione) |  |
| `triggers.Flood.modes.STRIPMAP` | 1 |  |
| `triggers.Wildfire` | (sezione) |  |
| `triggers.Wildfire.monthly_count` | 18 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Wildfire.latency_min` | [10, 120] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Wildfire.revisits_total` | 8 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Wildfire.scenes_per_revisit` | 6 | Scene per revisit (template del framework). |
| `triggers.Wildfire.nominal_interval_h` | 12 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Wildfire.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Wildfire.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Wildfire.short_window_probability` | 0.3 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Wildfire.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Wildfire.modes` | (sezione) |  |
| `triggers.Wildfire.modes.STRIPMAP` | 1 |  |
| `triggers.Cyclone` | (sezione) |  |
| `triggers.Cyclone.monthly_count` | 14 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Cyclone.latency_min` | [360, 1440] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Cyclone.revisits_total` | 4 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Cyclone.scenes_per_revisit` | 12 | Scene per revisit (template del framework). |
| `triggers.Cyclone.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Cyclone.revisits_per_ar` | 1 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Cyclone.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Cyclone.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Cyclone.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Cyclone.modes` | (sezione) |  |
| `triggers.Cyclone.modes.STRIPMAP` | 1 |  |
| `triggers.Military Escalation` | (sezione) |  |
| `triggers.Military Escalation.monthly_count` | 70 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Military Escalation.latency_min` | [30, 720] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). ASSUNTO: il framework non definisce la latenza. |
| `triggers.Military Escalation.revisits_total` | 12 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Military Escalation.scenes_per_revisit` | 1 | Scene per revisit (template del framework). |
| `triggers.Military Escalation.nominal_interval_h` | 12 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Military Escalation.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Military Escalation.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Military Escalation.short_window_probability` | 0.15 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Military Escalation.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Military Escalation.modes` | (sezione) |  |
| `triggers.Military Escalation.modes.EO_VHR` | 1 |  |
| `triggers.Military Escalation.modes.SPOTLIGHT` | 1 |  |
| `triggers.Naval Deployment` | (sezione) |  |
| `triggers.Naval Deployment.monthly_count` | 55 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Naval Deployment.latency_min` | [60, 720] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Naval Deployment.revisits_total` | 10 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Naval Deployment.scenes_per_revisit` | 2 | Scene per revisit (template del framework). |
| `triggers.Naval Deployment.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Naval Deployment.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Naval Deployment.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Naval Deployment.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Naval Deployment.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Naval Deployment.modes` | (sezione) |  |
| `triggers.Naval Deployment.modes.STRIPMAP` | 1 |  |
| `triggers.Missile Launch` | (sezione) |  |
| `triggers.Missile Launch.monthly_count` | 60 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Missile Launch.latency_min` | [5, 30] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Missile Launch.revisits_total` | 8 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Missile Launch.scenes_per_revisit` | 1 | Scene per revisit (template del framework). |
| `triggers.Missile Launch.nominal_interval_h` | 12 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Missile Launch.revisits_per_ar` | 1 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Missile Launch.window_h` | [12, 12] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Missile Launch.short_window_probability` | 0.7 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Missile Launch.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Missile Launch.modes` | (sezione) |  |
| `triggers.Missile Launch.modes.SPOTLIGHT` | 1 |  |
| `triggers.Missile Launch.modes.EO_VHR` | 1 |  |
| `triggers.Cable Cut` | (sezione) |  |
| `triggers.Cable Cut.monthly_count` | 40 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Cable Cut.latency_min` | [30, 1440] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Cable Cut.revisits_total` | 4 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Cable Cut.scenes_per_revisit` | 4 | Scene per revisit (template del framework). |
| `triggers.Cable Cut.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Cable Cut.revisits_per_ar` | 1 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Cable Cut.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Cable Cut.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Cable Cut.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Cable Cut.modes` | (sezione) |  |
| `triggers.Cable Cut.modes.STRIPMAP` | 1 |  |
| `triggers.Oil Spill` | (sezione) |  |
| `triggers.Oil Spill.monthly_count` | 15 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Oil Spill.latency_min` | [30, 360] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). |
| `triggers.Oil Spill.revisits_total` | 5 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Oil Spill.scenes_per_revisit` | 8 | Scene per revisit (template del framework). |
| `triggers.Oil Spill.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Oil Spill.revisits_per_ar` | 1 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Oil Spill.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Oil Spill.short_window_probability` | 0.15 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Oil Spill.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Oil Spill.modes` | (sezione) |  |
| `triggers.Oil Spill.modes.STRIPMAP` | 1 |  |
| `triggers.Port Disruption` | (sezione) |  |
| `triggers.Port Disruption.monthly_count` | 30 | Numero di eventi al mese (prima della calibrazione globale, vedi budget.yaml). |
| `triggers.Port Disruption.latency_min` | [60, 720] | Latenza evento -> invio della prima richiesta, in minuti: [min, max] (framework). ASSUNTO: il framework non definisce latenza e template del Port Disruption. |
| `triggers.Port Disruption.revisits_total` | 6 | Revisit totali della serie post-evento (template del framework). |
| `triggers.Port Disruption.scenes_per_revisit` | 1 | Scene per revisit (template del framework). |
| `triggers.Port Disruption.nominal_interval_h` | 24 | Cadenza nominale dei revisit in ore: distanza tra l'inizio di una richiesta della serie e la successiva = revisits_per_ar x cadenza. |
| `triggers.Port Disruption.revisits_per_ar` | 2 | Revisit contenuti in una singola richiesta della catena. |
| `triggers.Port Disruption.window_h` | [12, 24] | Durata della finestra di acquisizione di ogni richiesta, in ore: [min, max] (mai oltre 24). |
| `triggers.Port Disruption.short_window_probability` | 0.1 | Probabilita' che la finestra sia breve (6-8 h) invece di [window_h]. |
| `triggers.Port Disruption.priority_mix` | (sezione) | Modi di acquisizione possibili: pesi relativi. Quota di serie per priorita' (somma = 1) per questo tipo di evento. |
| `triggers.Port Disruption.modes` | (sezione) |  |
| `triggers.Port Disruption.modes.SPOTLIGHT` | 1 |  |
| `triggers.Port Disruption.modes.EO_VHR` | 1 |  |
| `aoi_rules` | 28 elementi (tabella sotto) | REGOLE AOI -> TRIGGER. Lista ordinata: per ogni AOI vince la PRIMA regola che corrisponde. Campi di una regola: category (nome esatto della categoria), subcategory_regex e hazard_regex (espressioni regolari, maiuscole/minuscole ininfluenti, applicate a Subcategory e Hazard_Context dell'AOI; se mancano valgono per tutte), triggers (peso relativo di ogni trigger possibile per quell'AOI). Ogni AOI deve corrispondere ad almeno una regola. |

### `aoi_rules`

REGOLE AOI -> TRIGGER. Lista ordinata: per ogni AOI vince la PRIMA regola che corrisponde. Campi di una regola: category (nome esatto della categoria), subcategory_regex e hazard_regex (espressioni regolari, maiuscole/minuscole ininfluenti, applicate a Subcategory e Hazard_Context dell'AOI; se mancano valgono per tutte), triggers (peso relativo di ogni trigger possibile per quell'AOI). Ogni AOI deve corrispondere ad almeno una regola.

| # | Condizione | Trigger (peso) |
|---|---|---|
| 1 | category=`Disaster Monitoring`, hazard_regex=`tsunami` | Tsunami 0.6, Earthquake 0.4 |
| 2 | category=`Disaster Monitoring`, subcategory_regex=`tsunami` | Tsunami 0.6, Earthquake 0.4 |
| 3 | category=`Disaster Monitoring`, subcategory_regex=`seismic` | Earthquake 1 |
| 4 | category=`Disaster Monitoring`, subcategory_regex=`flood` | Flood 1 |
| 5 | category=`Disaster Monitoring`, subcategory_regex=`wildfire` | Wildfire 1 |
| 6 | category=`Disaster Monitoring`, subcategory_regex=`cyclone\|hurricane` | Cyclone 1 |
| 7 | category=`Disaster Monitoring`, subcategory_regex=`volcanic` | Volcano 1 |
| 8 | category=`Military`, subcategory_regex=`submarine` | Naval Deployment 0.5, Missile Launch 0.3, Military Escalation 0.2 |
| 9 | category=`Military`, subcategory_regex=`naval aviation` | Naval Deployment 0.3, Military Escalation 0.5, Missile Launch 0.2 |
| 10 | category=`Military`, subcategory_regex=`naval base\|navy` | Naval Deployment 0.7, Military Escalation 0.3 |
| 11 | category=`Military`, subcategory_regex=`spaceport\|ballistic\|early warning` | Missile Launch 1 |
| 12 | category=`Military`, subcategory_regex=`\bair\b\|aviation\|bomber\|aerospace` | Military Escalation 0.6, Missile Launch 0.4 |
| 13 | category=`Military` | Military Escalation 1 |
| 14 | category=`Intelligence`, subcategory_regex=`naval` | Naval Deployment 0.6, Military Escalation 0.4 |
| 15 | category=`Intelligence`, subcategory_regex=`island\|reef` | Naval Deployment 0.5, Military Escalation 0.5 |
| 16 | category=`Intelligence` | Military Escalation 0.6, Missile Launch 0.2, Naval Deployment 0.2 |
| 17 | category=`Maritime`, subcategory_regex=`cable corridor` | Cable Cut 1 |
| 18 | category=`Maritime` | Naval Deployment 0.6, Oil Spill 0.4 |
| 19 | category=`Telecom` | Cable Cut 1 |
| 20 | category=`Energy`, subcategory_regex=`lng\|fsru` | Port Disruption 0.5 |
| 21 | category=`Energy` | Oil Spill 0.8, Port Disruption 0.2 |
| 22 | category=`Ports & Logistics`, subcategory_regex=`energy port` | Oil Spill 0.6, Port Disruption 0.4 |
| 23 | category=`Ports & Logistics` | Port Disruption 0.8, Oil Spill 0.2 |
| 24 | category=`Arctic & High North`, subcategory_regex=`air base` | Military Escalation 0.6, Missile Launch 0.4 |
| 25 | category=`Arctic & High North`, subcategory_regex=`lng` | Port Disruption 0.5 |
| 26 | category=`Arctic & High North`, subcategory_regex=`logistics` | Port Disruption 0.8, Oil Spill 0.2 |
| 27 | category=`Arctic & High North`, subcategory_regex=`oil` | Oil Spill 0.8, Port Disruption 0.2 |
| 28 | category=`Arctic & High North` | Naval Deployment 0.7, Oil Spill 0.3 |

## `planning.yaml`

RICHIESTE PLANNED SUI TARGET (SITI): PIANI DI MONITORAGGIO, FINESTRE, PRIORITA'  
Una "serie" e' una domanda di monitoraggio di un sito. Viene trasformata in richieste (AR) secondo la  
materializzazione del piano: "single" = una AR con tutti i revisit; "split" = una AR per ogni revisit.

| Parametro | Valore | Descrizione |
|---|---|---|
| `planned_target_series_per_month` | 1800 | Numero di serie planned su Target al mese (prima della calibrazione globale, vedi budget.yaml). Il numero di AR e' un risultato: dipende dalla materializzazione dei piani. |
| `materialization_override` | None | Forza una materializzazione per tutti i piani: null = usa quella di ogni piano; "single" o "split" = confronto A/B. |
| `tier_weights` | (sezione) | Peso di ogni tier nell'assegnare le serie ai siti ("UNSET" = tier assente, ad es. siti non verificati). |
| `tier_weights.Tier 1` | 3 |  |
| `tier_weights.Tier 2` | 2 |  |
| `tier_weights.Tier 3` | 1 |  |
| `tier_weights.UNSET` | 1 |  |
| `priority_mix` | (sezione) | Quota di serie per priorita' (somma = 1), assegnata in base al tier del sito. |
| `priority_mix.P1` | 0.12 |  |
| `priority_mix.P2` | 0.43 |  |
| `priority_mix.P3` | 0.28 |  |
| `priority_mix.P4` | 0.17 |  |
| `monitoring_plan_weights` | (sezione) | Piano di monitoraggio scelto per le serie, in base alla priorita' (pesi relativi). |
| `monitoring_plan_weights.P1` | (sezione) |  |
| `monitoring_plan_weights.P1.DAILY` | 12 |  |
| `monitoring_plan_weights.P1.EVERY_48H` | 22 |  |
| `monitoring_plan_weights.P1.TWICE_WEEKLY` | 22 |  |
| `monitoring_plan_weights.P1.WEEKLY` | 22 |  |
| `monitoring_plan_weights.P1.SINGLE_SHOT` | 22 |  |
| `monitoring_plan_weights.P2` | (sezione) |  |
| `monitoring_plan_weights.P2.EVERY_48H` | 8 |  |
| `monitoring_plan_weights.P2.TWICE_WEEKLY` | 14 |  |
| `monitoring_plan_weights.P2.WEEKLY` | 28 |  |
| `monitoring_plan_weights.P2.SINGLE_SHOT` | 50 |  |
| `monitoring_plan_weights.P3` | (sezione) |  |
| `monitoring_plan_weights.P3.WEEKLY` | 25 |  |
| `monitoring_plan_weights.P3.SINGLE_SHOT` | 75 |  |
| `monitoring_plan_weights.P4` | (sezione) |  |
| `monitoring_plan_weights.P4.WEEKLY` | 10 |  |
| `monitoring_plan_weights.P4.SINGLE_SHOT` | 90 |  |
| `monitoring_plans` | (sezione) | Definizione dei piani di monitoraggio. |
| `monitoring_plans.SINGLE_SHOT` | (sezione) |  |
| `monitoring_plans.SINGLE_SHOT.interval_h` | None | Distanza nominale tra i revisit, in ore (null per un solo revisit). |
| `monitoring_plans.SINGLE_SHOT.revisits` | [1, 1] | Numero di revisit: [min, max]. |
| `monitoring_plans.SINGLE_SHOT.materialization` | single | "single" = una AR con N revisit e finestra = N x cadenza; "split" = N AR da 1 revisit con finestra = cadenza. |
| `monitoring_plans.DAILY` | (sezione) |  |
| `monitoring_plans.DAILY.interval_h` | 24 | Distanza nominale tra i revisit, in ore (null per un solo revisit). |
| `monitoring_plans.DAILY.revisits` | [3, 10] | Numero di revisit: [min, max]. |
| `monitoring_plans.DAILY.materialization` | split | Una richiesta per giorno, ciascuna con finestra di 24 h (processo di arrivo piu' realistico). |
| `monitoring_plans.EVERY_48H` | (sezione) |  |
| `monitoring_plans.EVERY_48H.interval_h` | 48 | Distanza nominale tra i revisit, in ore (null per un solo revisit). |
| `monitoring_plans.EVERY_48H.revisits` | [3, 8] | Numero di revisit: [min, max]. |
| `monitoring_plans.EVERY_48H.materialization` | split | "single" = una AR con N revisit e finestra = N x cadenza; "split" = N AR da 1 revisit con finestra = cadenza. |
| `monitoring_plans.TWICE_WEEKLY` | (sezione) |  |
| `monitoring_plans.TWICE_WEEKLY.interval_h` | 84 | Distanza nominale tra i revisit, in ore (null per un solo revisit). |
| `monitoring_plans.TWICE_WEEKLY.revisits` | [3, 6] | Numero di revisit: [min, max]. |
| `monitoring_plans.TWICE_WEEKLY.materialization` | single | "single" = una AR con N revisit e finestra = N x cadenza; "split" = N AR da 1 revisit con finestra = cadenza. |
| `monitoring_plans.WEEKLY` | (sezione) |  |
| `monitoring_plans.WEEKLY.interval_h` | 168 | Distanza nominale tra i revisit, in ore (null per un solo revisit). |
| `monitoring_plans.WEEKLY.revisits` | [2, 4] | Numero di revisit: [min, max]. |
| `monitoring_plans.WEEKLY.materialization` | single | "single" = una AR con N revisit e finestra = N x cadenza; "split" = N AR da 1 revisit con finestra = cadenza. |
| `submission_rhythm` | (sezione) | RITMO DI INVIO DELLE RICHIESTE PLANNED Gli operatori inviano le richieste pianificate soprattutto in orario lavorativo e nei giorni feriali: l'istante di invio della prima richiesta di ogni serie e' estratto con questi pesi relativi (ore 0-23 UTC, lunedi-domenica). Con enabled: false l'invio e' uniforme nel tempo. |
| `submission_rhythm.enabled` | True |  |
| `submission_rhythm.hourly_weights` | [0.3, 0.3, 0.3, 0.3, 0.4, 0.6, 1.0, 1.6, 2.2, 2.6, 2.8, 2... |  |
| `submission_rhythm.weekday_weights` | [1.0, 1.1, 1.1, 1.0, 0.9, 0.25, 0.2] |  |
| `window_profiles` | (sezione) | FINESTRE DI ACQUISIZIONE DAI PROFILI La durata della finestra di una richiesta planned su Target dipende dal tipo di AOI: il file di profili da' per ogni categoria e sottocategoria una durata minima, nominale e massima (ore) e la durata di ogni richiesta e' estratta con distribuzione triangolare. Richiesta singola: durata del profilo. Serie con piano "split" (una richiesta per revisit): durata del profilo, al massimo la cadenza. Piano ricorrente in una sola richiesta: durata del profilo + (revisit - 1) x cadenza, con ogni revisit entro la propria sotto-finestra. |
| `window_profiles.enabled` | True | false = usa solo la tabella single_shot_window_h qui sotto e la regola precedente (finestra = revisit x cadenza). |
| `window_profiles.file` | ../input/Acquisition_Window_Profiles.csv | File dei profili (percorso relativo alla cartella eo_sar_sim). |
| `window_profiles.fallback` | category_median | Se manca il profilo di una sottocategoria: "category_median" usa la mediana dei profili della categoria; "table" usa single_shot_window_h. |
| `single_shot_window_h` | (sezione) | Finestra di acquisizione (ore) di una richiesta singola SENZA ripetizioni, per tipo di sensore e priorita' (usata se i profili sono disattivati o come ripiego). Per l'ottico e' piu' lunga (margine per le nuvole). |
| `single_shot_window_h.SAR` | (sezione) |  |
| `single_shot_window_h.SAR.P1` | 24 |  |
| `single_shot_window_h.SAR.P2` | 48 |  |
| `single_shot_window_h.SAR.P3` | 72 |  |
| `single_shot_window_h.SAR.P4` | 120 |  |
| `single_shot_window_h.EO` | (sezione) |  |
| `single_shot_window_h.EO.P1` | 72 |  |
| `single_shot_window_h.EO.P2` | 120 |  |
| `single_shot_window_h.EO.P3` | 168 |  |
| `single_shot_window_h.EO.P4` | 240 |  |
| `lead_time_h` | (sezione) | Ore tra l'invio della richiesta planned e l'inizio della finestra, per priorita': intervallo [min, max]. Per le serie "split" le richieste successive alla prima vengono inviate tra il 20% e l'80% di una cadenza prima della finestra. |
| `lead_time_h.P1` | [2, 12] |  |
| `lead_time_h.P2` | [6, 36] |  |
| `lead_time_h.P3` | [12, 72] |  |
| `lead_time_h.P4` | [24, 120] |  |
| `target_mode_mix` | (sezione) | Modo di acquisizione delle richieste su Target: pesi relativi (EO_VHR ottico, SPOTLIGHT e STRIPMAP SAR). |
| `target_mode_mix.EO_VHR` | 0.62 |  |
| `target_mode_mix.SPOTLIGHT` | 0.26 |  |
| `target_mode_mix.STRIPMAP` | 0.12 |  |

## `budget.yaml`

BUDGET DI SCENE E CALIBRAZIONE  
Il budget e' sulle SCENE acquisite nel mese (scene con orario previsto dentro il mese di riferimento).  
Il numero di AR e' un risultato della simulazione, non un vincolo.

| Parametro | Valore | Descrizione |
|---|---|---|
| `scene_target` | 18000 | Scene mensili obiettivo. |
| `tolerance` | 0.15 | Tolleranza accettata sul totale mensile (frazione): 0.15 = da 15.300 a 20.700 scene. |
| `calibration` | (sezione) | Calibrazione: un fattore globale di intensita' moltiplica il numero di serie planned, i passaggi di coverage e gli eventi finche' le scene del mese sono vicine all'obiettivo (il cue deriva dalla coverage e segue). |
| `calibration.enabled` | True | Se false, usa il fattore 1. |
| `calibration.max_iterations` | 8 | Iterazioni massime. |
| `calibration.stop_tolerance` | 0.03 | La calibrazione si ferma quando lo scarto dall'obiettivo e' sotto questa frazione. |
| `mode_mix` | (sezione) | MIX DEI MODI DI ACQUISIZIONE: quota % delle scene del mese per ogni modo definito in sensors.yaml (somma = 100). Un modo aggiunto in sensors.yaml compare qui con 0. Le scene obiettivo per modo = scene_target x quota; per i modi ottici l'interfaccia mostra anche i km2 equivalenti (scene x area della scena). A fine run Run_Summary.json e l'Explorer (vista Budget) riportano la distribuzione effettiva e lo scostamento. |
| `mode_mix.pct` | (sezione) | Quota % per modo. |
| `mode_mix.pct.EO_VHR` | 19 |  |
| `mode_mix.pct.SPOTLIGHT` | 14 |  |
| `mode_mix.pct.STRIPMAP` | 41 |  |
| `mode_mix.pct.SCANSAR` | 26 |  |
| `mode_mix.calibrate` | True | Se true, la calibrazione corregge anche i pesi dei modi: moltiplica i pesi di ogni modo in tutte le scelte (target, eventi, tip&cue) e, per i modi che nascono solo dalla coverage (ScanSAR), l'intensita' dei passaggi di coverage. Se false, il mix resta quello che risulta dai pesi configurati e viene solo confrontato con l'obiettivo. |
| `mode_mix.tolerance_pp` | 2 | Scostamento accettato per ogni modo, in punti percentuali. |
| `mode_mix.max_iterations` | 14 | Iterazioni massime della calibrazione congiunta (totale + mix). |

## `output.yaml`

DOVE E COME VENGONO SCRITTI GLI OUTPUT  
Ogni esecuzione di run_all.sh crea una sottocartella nuova (non sovrascrive i risultati precedenti) e la registra in output/runs_index.csv.

| Parametro | Valore | Descrizione |
|---|---|---|
| `output_root` | output | Cartella radice degli output, relativa a eo_sar_sim. |
| `run_dir_pattern` | run{n}_{date}_{time} | Nome della sottocartella di una esecuzione. Segnaposto: {n} numero progressivo (max esistente + 1), {date} AAAAMMGG, {time} HHMMSS. |
| `timezone` | Europe/Rome | Fuso orario usato per data e ora nel nome della cartella (i timestamp dentro ai file restano sempre in UTC). |
| `kml` | (sezione) |  |
| `kml.max_kml_mb` | 5 | File KML sopra questa dimensione (in MB) vengono scritti come KMZ (KML compresso, si apre direttamente in Google Earth); sotto la soglia resta il KML, piu' semplice da ispezionare e da confrontare nel repository. |

