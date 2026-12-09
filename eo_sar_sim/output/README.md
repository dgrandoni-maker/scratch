# Output delle esecuzioni

Ogni esecuzione di `sh run_all.sh` crea `runN_AAAAMMGG_HHMMSS` (data e ora nel fuso di `config/output.yaml`; i timestamp nei file sono UTC). L'elenco con i risultati principali e' in `runs_index.csv`.

| Cartella | Contenuto |
|---|---|
| `run1_20261205_174712` | v1 archiviata: framework a 196 AOI |
| `run2_20261205_175912` | v1 archiviata: 384 AOI UDM |
| `run3_20261207_094159` | v2: configurabile, tip&cue, serie di AR collegate, mappa HTML, KML con time bar (senza recupero delle coperture) |
| `run4_20261209_151050` | v2 con recupero delle scene di copertura non acquisite: ogni CA ha almeno una copertura completa entro il periodo simulato |

Ogni cartella della v2 contiene: `AR_Catalog.csv`, `Scene_Production.csv`, `Target_Areas.csv`, `Coverage_Areas.csv`, `Run_Summary.json`, `EO_SAR_Simulation.xlsx`, `EO_SAR_Simulation.kml`/`.kmz`, `EO_SAR_AR_TimeBar.kml`/`.kmz`, `EO_SAR_Scenes_TimeBar.kml`/`.kmz`, `EO_SAR_Explorer.html`, `explorer/` e `config_used/` (copia della configurazione).
