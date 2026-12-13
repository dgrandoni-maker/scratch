# Versioni del simulatore EO/SAR

Ogni versione ha un pacchetto completo `EO_SAR_Simulator_v<versione>.zip`. Per aggiornare usa `AGGIORNA.bat`: salva la versione installata in `versioni\` prima di sostituirla, e `RIPRISTINA.bat` la rimette. I dati (run, scenari, set AOI, set di profili) stanno nella cartella `dati\` e non sono mai toccati da aggiornamenti e ripristini.

## 2.14 - 13 dicembre 2026
- Versioning: file `VERSION`, questo changelog, `MANIFEST.json` (impronta di ogni file del programma), versione mostrata nell'interfaccia, in `Run_Summary.json`, nell'XLSX e nell'Explorer.
- Dati separati dal programma in `dati\` (output, scenarios, aoi_sets, profile_sets); spostamento automatico dalla vecchia posizione al primo avvio.
- `AGGIORNA.bat` (backup e aggiornamento da pacchetto completo), `RIPRISTINA.bat` (ritorno a una versione salvata), `IMPORTA_DATI.bat` (copia run, scenari e set da un'altra installazione).
- Budget: mix % per modo di acquisizione con calibrazione congiunta; scene obiettivo e km2 ottici calcolati nel tab budget; modi dinamici in tutti i tab.
- Explorer: viste Budget (obiettivo contro effettivo per modo) e Help.

## Storia precedente (prima del versioning)
Le modifiche precedenti sono state consegnate come patch; nel repository ogni voce e' un commit.

- 13 dic 2026: Explorer, pannello Statistiche dinamico (intervallo, filtri, area visibile) con barre o torte.
- 10 dic 2026: Wizard di import KML: sovrapposizioni con regola 85% su entrambe le aree e controllo per categoria; correzione del disegno della mappa AOI.
- 9 dic 2026: Wizard di import KML con analisi delle sovrapposizioni.
- 9 dic 2026: Flusso piu' veloce (simulazione, validazione, XLSX, Explorer, KML/KMZ con barra del tempo circa 10 volte piu' veloce).
- 9 dic 2026: Correzione export XLSX con colonne vuote; stagionalita' senza scipy.
- 9 dic 2026: Tema Leonardo / e-GEOS con loghi in interfaccia ed Explorer.
- 9 dic 2026: Stagionalita' e clima opzionali (eventi, nuvolosita', elevazione solare).
- 9 dic 2026: Modello orbitale per orari di acquisizione realistici (opzionale).
- 9 dic 2026: Mappa AOI con sfondo Maptoolkit; output fuori dal repository, test automatici, sicurezza dell'interfaccia locale.
- 9 dic 2026: Tab Help (wiki); rimozione di UDM_Eligible; step espandibili e barra di avanzamento.
- 9 dic 2026: Editor delle AOI e dei profili, set di AOI salvati, filtri EO/SAR nell'Explorer.
- 9 dic 2026: Interfaccia web, scenari, profili delle finestre, domanda correlata, recupero delle coperture, pacchetto Windows.
- 7 dic 2026: KML/KMZ con barra del tempo; cartelle dei run numerate.
- 6 dic 2026: Simulatore v2 configurabile, tip&cue, serie di eventi, Explorer con mappa e time bar.
- 5 dic 2026: Prima versione del simulatore.
