# Simulazione EO/SAR su AOI_Master_UDM_384 – mese generico (v1)

Rieseguire (da `eo_sar_sim/`, servono pandas, numpy, xlsxwriter):

```
python3 -I generate_udm384.py ../input/AOI_Master_UDM_384.csv ../input/AOI_Master_UDM_384.kml output/run2_20261205_175912
python3 -I validate_udm384.py ../input/AOI_Master_UDM_384.csv output/run2_20261205_175912
python3 -I export_udm384.py   ../input/AOI_Master_UDM_384.csv output/run2_20261205_175912
```

`--eligible-only` (opzione di `generate_udm384.py`) usa solo le 252 AOI con `UDM_Eligible=True`. Di default usa tutte e 384.

## Output (`output/run2_20261205_175912/`)
- `AR_Catalog_UDM384_202701.csv` – 3000 AR (schema del framework + `AOI_Category`, `AOI_Subcategory`, `Effective_Revisit_Interval_h`)
- `Scene_Production_UDM384_202701.csv` – 18.000 scene
- `Target_Areas_UDM384.csv`, `Coverage_Areas_UDM384.csv` – TA e CA derivati dalle AOI
- `EO_SAR_Simulation_UDM384_202701.xlsx` – 12 fogli (riepiloghi per AOI, categoria, trigger × categoria, modo, priorità, giorno)
- `EO_SAR_Simulation_UDM384_202701.kml` – poligoni di TA e CA colorati per scene totali

## Come sono derivati TA e CA
| Tipo di AOI | Collezione |
|---|---|
| Sito (≤ 1000 km², non disaster): 245 | 1 TA = poligono dell'AOI (planned e triggered) |
| Disaster, figli `AOIxxx-Dnn` (≈ 1.600–8.500 km²): 80 | 1 TA = poligono dell'AOI (solo triggered) |
| Estesa (> 1000 km², non disaster): 59 | griglia di CA (1 CA ogni ~100.000 km², max 10 per AOI → 238 CA); i trigger su queste AOI usano un TA evento (57) posto a caso dentro l'AOI |

Il framework prevedeva 2 TA per le AOI critiche, ma con AOI da 25 km² i due TA coinciderebbero: ne ho usato uno solo.

## Trigger coerenti con il tipo di AOI
| AOI | Trigger possibili |
|---|---|
| Disaster – sismico | Earthquake (Tsunami se `Hazard_Context` cita lo tsunami) |
| Disaster – flood / wildfire / ciclone-uragano / vulcano | Flood / Wildfire / Cyclone / Volcano |
| Militare – basi aeree, aviazione | Military Escalation, Missile Launch |
| Militare – basi navali, sommergibili | Naval Deployment, Military Escalation (Missile Launch per i sommergibili) |
| Militare – esercito, combined arms; poligoni e radar | Military Escalation; Missile Launch |
| Intelligence | Military Escalation, Naval Deployment (isole, scogliere), Missile Launch |
| Marittime | Naval Deployment, Oil Spill; Cable Cut sui corridoi cavi |
| Telecom | Cable Cut |
| Energia | Oil Spill (petrolio, raffinerie); Port Disruption (LNG) |
| Porti | Port Disruption, Oil Spill |
| Artico | secondo il sottotipo (basi aeree, LNG, porti, petrolio, aree marittime) |

`validate_udm384.py` ricontrolla la coerenza con una tabella scritta a parte, indipendente da quella del generatore.

## Distribuzione temporale
Nessuna rampa iniziale: il 15% dei Planned AR viene caricato nelle prime 6 ore del mese (piano mensile), il resto è uniforme. Scene al giorno: min 407, media 581, max 783 (giorno 1: 740).
Ogni serie di revisit si chiude entro il 31 gennaio. Se non ci sta, l'intervallo si accorcia (minimo 6 h): vale per ~320 AR e il valore usato è in `Effective_Revisit_Interval_h`.

## Ipotesi e limiti
- Come in `README.md`: template di Tsunami e Port Disruption, latenza di Military Escalation, mix dei trigger, esito simulato.
- Le 132 AOI non eleggibili (118 basi militari `SOURCE_UNVERIFIED`, 14 `HOLD_MARITIME_LIMIT`) sono incluse; le non verificate hanno peso come Tier 2.
- Le scene per revisit dei template evento sono fisse: per una AOI disaster da 6.000 km² un terremoto (2 scene Stripmap = 1.800 km²) non la copre tutta.
- Dimensione dei TA evento (100–2.000 km²) e posizione casuale dentro il rettangolo dell'AOI: scelte mie.
- Nessuna stagionalità degli eventi (cicloni, inondazioni e incendi sono distribuiti a prescindere dal mese).
- Con 2200 planned target su 245 siti, ogni sito riceve in media 9 AR al mese.
