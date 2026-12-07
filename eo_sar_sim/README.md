# Simulazione acquisizioni EO/SAR – gennaio 2027

## File
- `output/run1_20261205_174712/AR_Catalog_202701.csv` – 3000 AR (separatore virgola, schema del data dictionary)
- `output/run1_20261205_174712/Scene_Production_202701.csv` – 18.000 scene (una riga per scena, con esito simulato)
- `output/run1_20261205_174712/EO_SAR_Simulation_202701.xlsx` – fogli: Summary, AR_Catalog, Scene_Production, By_AOI, By_Mode, By_Trigger, By_Priority, By_Day (con grafico)
- `output/run1_20261205_174712/EO_SAR_Simulation_202701.kml` – 402 TA + 94 CA come poligoni, colorati per scene totali, con AR/scene/modi nel popup
- `generate.py`, `validate.py`, `export_results.py` – generatore deterministico (seed 20270101), controlli, export

Rieseguire (dalla cartella `eo_sar_sim`, serve pandas + xlsxwriter):

```
python3 -I generate.py input output
python3 -I validate.py output input
python3 -I export_results.py input output
```

## Risultato
| Segmento | AR | Scene |
|---|---|---|
| Planned Target | 2200 | 4.956 |
| Planned Coverage | 400 | 5.844 |
| Triggered (Target) | 400 | 7.200 |
| **Totale** | **3000** | **18.000** |

Priorità 750/1350/600/300 (25/45/20/10 %). Tutti i 94 CA e tutti i 402 TA sono usati.
Le 8 regole di coerenza del framework e il mix 2200/400/400 sono verificati da `validate.py` (0 fallimenti).

## Perché non ho riusato `5.csv`
- `Expected_Total_Scenes` ≠ revisit × scene/revisit in tutte le 3000 righe (somma reale 20.732, non 18.105)
- 225 Coverage in Spotlight (regola 1 e 5) e 182 Target in ScanSAR (regola 6)
- 487 AR Planned con Trigger_Type valorizzato (regola 3)
- Mix 2243 Target / 757 Coverage invece di 2200 / 400 / 400
- File separato da `;`, quindi letto come una sola colonna
- Aree Coverage fisse a 50.000 km²

## Ipotesi mie (il framework non le specifica)
1. **Tsunami** e **Port Disruption** non hanno template: Tsunami = 6 revisit × 2 scene, Port Disruption = 6 × 1. Latenze: Tsunami 10–60 min, Port Disruption 1–12 h. Military Escalation 30 min–12 h.
2. I template eventi sovrascrivono la tabella scene/revisit per modo (es. Flood = 12 scene Stripmap/revisit).
3. Mix trigger scelto da me (Military 70, Missile 60, Naval 55, Earthquake 45, Cable Cut 40, Port 30, Volcano 25, Flood/Wildfire 18, Cyclone 14, Oil Spill 15, Tsunami 10) per tenere il totale a 18.000 – i template di Flood/Wildfire/Cyclone/Oil Spill pesano molto.
4. Trigger assegnati ad AOI coerenti (sismico/vulcanico/flood/ecc. → AOI177–186; cable cut → landing station; missile → basi aeree; ecc.).
5. AOI a latitudine > 66° in gennaio: Target solo SAR (notte polare).
6. Piani di monitoraggio e numero revisit dei Planned Target: scelti per priorità e poi aggiustati (±1 revisit) fino a 18.000 esatte.
7. Esito simulato: EO 70/80/88 % (cloud max 10/20/30), SAR 97 %. Risultato: EO 77 %, SAR 97 %, totale 93,6 %. È solo un modello semplice, non una previsione meteo.
8. Gli AR restano in stato di piano (Planned: Scheduled/Planned; Triggered: Open/Pending).

## Anomalie nei dati di input (non modificate)
- Il framework indica AOI145, 146, 195, 196 tra quelli con Coverage Area, ma `Coverage_Areas_94_Subdivided.csv` copre solo AOI021–036 (94 CA già raggiunti). Quei 4 AOI sono serviti da un TA ciascuno.
- Diversi CA superano i range del framework (da 21.000 a 1,49 milioni di km²; es. AOI036, 15°×15°), e i corridoi cavi non sono strisce allungate.
- Target Area = 9 km² anche per siti più piccoli (landing station 0,25 km², Ras Laffan 4 km²).
- AOI158 (Yanbu Commercial Port) ha le stesse coordinate di AOI044 (Yanbu Refinery); AOI046 e AOI138 hanno le stesse coordinate.

## Limite del modello
Ogni serie di revisit è forzata a chiudersi entro gennaio, quindi le richieste calano verso fine mese (da ~100 a ~5 al giorno negli ultimi giorni) e partono più piano il giorno 1. Non c'è carry-over da/verso altri mesi.
