# Prove manuali FLUKA: eta pi0

Il comando [run_replay.py](../03_mc_simulation/fluka/run_replay.py) ripete la catena del primo test (local evidence: `results_test/fluka_eta_pi0_20261123/report.md`): primarie correlate **gamma p → eta pi0 p → 4 gamma p**, trasporto FLUKA, conversione ROOT, audit energetico e grafici. **Non esegue digitalizzazione, clustering, ricostruzione delle masse o selezione h85.**

## Prima prova

Dal repository, in un terminale con ambiente FLUKA e ROOT caricato:

```bash
python3 -B 03_mc_simulation/fluka/run_replay.py \
  03_mc_simulation/fluka/inputs/graal.inp \
  --output results_test/mia_prova_eta_pi0
```

Il default è **UV, 128 eventi esistenti, Eγ 1,10–1,50 GeV, seed di trasporto 26112331**. Serve una cartella di output nuova a ogni prova; una cartella esistente viene rifiutata. Il comando funziona anche con percorsi assoluti e da un'altra directory, purché l'output risolto sia sotto `results_test/` del repository.

Il runner cerca `fluka-config`, `root-config` e compilatore nell'ambiente del terminale. Python deve poter importare Uproot, NumPy, Matplotlib e PyROOT compatibile con ROOT. Per compilare il ponte serve il writer FlukaToolkit già usato nel progetto. Per default viene cercato in `$HOME/Work/FlukaToolkit/src/fluka/root_output`, oppure nella variabile `FLUKA_ROOT_OUTPUT`. Si può indicare esplicitamente:

```bash
python3 -B 03_mc_simulation/fluka/run_replay.py \
  03_mc_simulation/fluka/inputs/graal.inp \
  --output results_test/mia_prova_eta_pi0_toolkit \
  --toolkit-root "$HOME/Work/FlukaToolkit/src/fluka/root_output"
```

La directory indicata deve contenere `src/FluLib.cpp`. Il [build](../03_mc_simulation/fluka/bridge/build.sh) controlla l'hash del writer richiesto. Se esiste già un eseguibile con le stesse routine SOURCE, MGDRAW e ponte ROOT, `--executable /percorso/graal_fluka` evita la compilazione. L'eseguibile FLUKA standard non basta.

Su macOS il runner imposta SDKROOT tramite Xcode e, se non già definito, `MACOSX_DEPLOYMENT_TARGET=15.0`, come nel bootstrap verificato su questo host. Valori espliciti dell'ambiente vengono rispettati e registrati nel manifest. I warning sulle versioni delle librerie restano nel log di compilazione.

## Cambiare input, eventi, periodo e seed

Copiare e modificare l'input per confrontare geometria o fisica, poi passare il percorso della copia. Il runner non modifica l'originale:

```bash
mkdir -p results_test/input_manuali
cp 03_mc_simulation/fluka/inputs/graal.inp results_test/input_manuali/mia_geometria.inp

# Dopo le modifiche in Flair:
python3 -B 03_mc_simulation/fluka/run_replay.py \
  results_test/input_manuali/mia_geometria.inp \
  --output results_test/eta_pi0_geometria_b \
  --period uv --events 32 --seed 12345
```

Per VIS:

```bash
python3 -B 03_mc_simulation/fluka/run_replay.py \
  03_mc_simulation/fluka/inputs/graal.inp \
  --output results_test/eta_pi0_vis \
  --period vis --events 128 --seed 26112341
```

**`--period` governa il selettore VIS nella copia di esecuzione**, i dati primari predefiniti e la mappa regionale. Non basta modificare a mano `#define VIS` se si lascia il default `--period uv`. Per un input già specifico di periodo senza selettore, dichiarare il periodo corretto: il runner non può dedurlo dalle coordinate della geometria.

Sono supportati input completi, autosufficienti, in formato `FREE`, compreso il selettore UV/VIS del file mantenuto. Include esterni, altri preprocessori, controlli di run condizionali e strutture ambigue vengono rifiutati. Restano intatti materiali, geometria e schede fisiche. Nella copia vengono sostituiti BEAM/SOURCE, RANDOMIZ, START e callback USRICALL/USERDUMP/USROCALL necessari al ponte. Eventuali BEAMPOS restano nel file, ma i vertici effettivi provengono dalla sorgente di replay.

`--events N` prende il prefisso di N origini disponibili. **Non genera nuovi eventi**: con i dati pilota N non può superare 128. Cambiare `--seed` cambia il trasporto delle stesse origini, non aumenta il numero di origini cinematiche indipendenti. Per una produzione nuova o una diversa finestra energetica occorre prima generare e validare un'altra coppia truth/vertici.

La coppia alternativa si passa insieme:

```bash
python3 -B 03_mc_simulation/fluka/run_replay.py \
  03_mc_simulation/fluka/inputs/graal.inp \
  --output results_test/eta_pi0_altro_campione \
  --period uv \
  --truth /percorso/truth.root \
  --vertex-reference /percorso/transport_geant4.root
```

La truth deve rispettare il contratto schema 2 del canale eta_pi0; il riferimento dei vertici deve essere un replay Geant4 della stessa truth e dello stesso periodo. L'[esportatore](../03_mc_simulation/fluka/source/export_primaries.py) verifica hash, ordinamento, molteplicità, specie, quadrivettori e pesi. Il riferimento deve conservare il percorso assoluto della truth registrato nei metadati.

Se si cambiano nomi, ordine o identità delle regioni della geometria, fornire la mappa corrispondente con `--region-map /percorso/region_map.csv`. L'adattatore confronta inventario nativo e mappa prima di pubblicare il ROOT. Una modifica delle dimensioni fisiche del bersaglio richiede anche vertici compatibili: il solo periodo non prova questa compatibilità.

## Risultati e log

Nella cartella scelta:

| File | Contenuto |
|---|---|
| `transport.inp` | Copia effettivamente eseguita, con controlli di replay |
| `graal_primaries.dat` | Tutte le primarie esportate; START limita il prefisso trasportato |
| `transport.root` | Depositi e contesti dei rivelatori nel formato ROOT compatto |
| `summary.json` | Eventi, aborti, deposito BGO e diagnostica energetica |
| `diagnostics.png` | Energia incidente, deposito BGO e molteplicità dei cristalli |
| `audit.json` | Confronto energia callback/scoring regionale nativo, conteggi e seed |
| `manifest.json` | Input e hash, comandi, tempi, stato finale e pulizia |
| `build.log`, `source-export.log`, `runner.log`, `translate.log` | Log separati delle fasi |
| `transport001.out`, `transport001.err` | Diagnostica nativa FLUKA |

Il deposito in molti cristalli non equivale a molti fotoni: soglie, clustering e ricostruzione non sono applicati. I grafici non sono picchi di massa ricostruita. Nessuna normalizzazione di flusso/sezione d'urto o polarizzazione viene aggiunta. La voce nativa `GeV missing` resta visibile nel sommario e in console, anche quando audit di geometria e scoring passa.

## Interruzione, limiti e pulizia

- Timeout predefinito: **180 secondi per sottoprocesso**. Aumentare, se necessario, con `--timeout 600`.
- Ctrl-C e timeout fermano l'intero gruppo di processi della fase. Codice di uscita non zero significa prova fallita; controllare il log indicato e lo stato nel manifest.
- Build e cache locali vengono rimosse alla fine. Il dump callback grezzo viene eliminato solo dopo audit e riepilogo riusciti; hash restano nel manifest.
- Usare `--keep-raw` se il dump serve a un'indagine. Su errore il dump e i log restano per diagnosi. Eliminare questi artefatti quando l'indagine termina; il dump di 128 eventi può occupare circa 200 MB.
- L'output compatto e l'evidenza nativa restano disponibili per confronto o futura digitalizzazione. Nessun output di produzione viene modificato.

Per proseguire fino alla ricostruzione con associazione dell'energia incidente, eseguire il runner con **`--keep-raw`**. Il beam ledger rilegge e verifica gli hash del dump callback, della mappa regionale, della truth e del replay Geant4 dei vertici, oltre alla sorgente del generatore registrata nella truth. Conservare questi input ai percorsi dichiarati anche dopo la ricostruzione: servono alle successive verifiche della provenienza. Il dump di 1.000 eventi può occupare circa 1,6 GB; in questo caso la sua conservazione è una dipendenza della ricostruzione.

Aiuto completo:

```bash
python3 -B 03_mc_simulation/fluka/run_replay.py --help
```

## Verifica del runner

Il 23 novembre 2026 il comando completo ha eseguito **128 eventi UV e un prefisso di 8 eventi VIS**, ricompilando il ponte in ciascuna cartella, traducendo ROOT e verificando energia e origini. Entrambe le prove terminano con zero aborti e zero errori/recuperi geometrici. Passano **132 test del modulo e 4 test del ponte ROOT**. Verificati anche hash immutati, rifiuto di sovrascrittura e rimozione dei temporanei. Registro di verifica (local evidence: `results_test/fluka_runner_20261123/verification.json`) · Test modulo (local evidence: `results_test/fluka_runner_20261123/tests-final.log`) · Test ponte (local evidence: `results_test/fluka_runner_20261123/bridge-tests.log`) · Esempio UV (local evidence: `results_test/fluka_runner_20261123/uv128_verified/summary.json`) · Esempio VIS (local evidence: `results_test/fluka_runner_20261123/vis8_verified/summary.json`).

## Ponte nativo, disponibilità e pesi

Il replay usa il ponte FLUKA `graal_fluka_scoring_v2` e richiede `USERDUMP,100,49,0,1`. Il dump nativo v2 conserva separatamente i tree `GraalTracks` (identità e parentela diretta) e `GraalCallbacks` (callback, regioni, età, deposito e `WTRACK`); la traduzione aggiunge al ROOT compatto le tabelle `fluka_native_tracks` e `fluka_native_callbacks`, mantenendo lo schema comune. I prodotti storici v1 restano leggibili con le sole informazioni che contenevano: il lettore non ricostruisce genealogia o stati assenti.

Il tempo di nascita FLUKA è dichiarato solo quando disponibile. Lo stato temporale distingue valore nativo puntuale, intervallo inferito da endpoint precedente o nascita nativa e informazione sconosciuta; un tempo sostitutivo nel formato comune non rende noto ciò che il dump marca sconosciuto. I record nativi di bordo e lifecycle conservano `ICODE` e regioni vecchia/nuova. Le proiezioni di compatibilità non rappresentano tutti gli stati terminali Geant4: gli enum non supportati restano placeholder, non equivalenze fisiche.

L'implementazione corrente accetta solo peso unitario per i callback di risposta. Biasing arbitrario non è attualmente supportato. Le verifiche e i limiti tecnici sono nel rapporto task 1 (local evidence: `results_test/fluka_adapter_upgrade_20261125/task1-report.md`) e nella revisione indipendente (local evidence: `results_test/fluka_adapter_upgrade_20261125/task1-review.md`).

## Baseline analogica del 25 novembre 2026

Il nuovo replay v2 ha trasportato **1.000 origini UV e 8 VIS**, con zero aborti, errori o recuperi geometrici. L'audit UV verifica 2.302.451 tracce, 5.000 radici primarie e 34.841.821 callback nativi; 115.657 inizi continui restano esplicitamente sconosciuti (0,3967%). I bilanci regionali nativi passano alle tolleranze registrate; `GeV missing` rimane una diagnostica non spiegata, 1,0% UV e 1,3% VIS. Il rapporto d'integrazione (local evidence: `results_test/fluka_adapter_upgrade_20261125/task2-report.md`) conserva conti, limiti e provenienza.

La catena condivisa UV fino alla ricostruzione schema 2 / `pairing_missing_mass` produce **125/1.000 FLUKA** e **135/1.000 Geant4**. Le frazioni diagnostiche sono 12,5% (Wilson 95%: 10,59–14,69%) e 13,5% (11,52–15,76%). La differenza FLUKA−Geant4 è −1,0 punti percentuali, con intervallo bootstrap appaiato 95% [−3,2; +1,2] punti. Nessuna risposta è classificata indisponibile in questo campione; i denominatori includono tutte le origini generate. Gli 8 eventi VIS verificano il trasporto nativo e non costituiscono una misura di efficienza VIS.

Le efficienze, migrazioni e cutflow (local evidence: `results_test/fluka_adapter_upgrade_20261125/task3/efficiency/index.html`) usano quattro intervalli di energia vera: [1,10;1,20), [1,20;1,30), [1,30;1,40), [1,40;1,50] GeV, con ultimo bordo incluso e fuori-intervallo espliciti. Il confronto trasporto/ricostruzione (local evidence: `results_test/fluka_adapter_upgrade_20261125/comparison/index.html`) usa invece la finestra misurata 1,10≤E<1,50 GeV per le forme run1324, con fondo non sottratto. Questi prodotti descrivono la risposta run1321 e il trigger diagnostico `either`; non qualificano efficienze strumentali di produzione, equivalenza fisica dei trasporti o sezioni d'urto. Seed uguali non rendono appaiato il rumore dei rivelatori.

Il manifest della baseline (local evidence: `results_test/fluka_adapter_upgrade_20261125/analog-baseline-manifest.json`) lega sorgenti congelate, input, schema, seed, risultati e verifiche; l'handoff (local evidence: `results_test/fluka_adapter_upgrade_20261125/handoff.md`) specifica dipendenze e regressione futura. I dump, gli input e gli intermedi di risposta restano ai percorsi registrati. Anche i cinque eseguibili condivisi sotto `integration-build/` sono input verificati per hash dal lettore delle efficienze e devono restare disponibili. Lo stato della revisione finale è riportato nell'handoff e nel [piano](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78/docs/plans/2026-11-25-fluka-adapter-efficiencies.md).

Per la futura prova dopo biasing, conservare questa baseline senza riscriverla e registrare il nuovo input e i suoi hash. Prima di interpretare efficienze ponderate occorre verificare raccolta nativa, parentela e continuità, tempi/stati disponibili, invarianza dichiarata di geometria/materiali, identità e pesi di splitting/roulette e bilanci energetici ponderati. Servono inoltre una risposta/ricostruzione che supporti quei pesi e un confronto con la baseline con incertezze e chiusura delle migrazioni. Oggi i callback non unitari vengono rifiutati: il nuovo input dell'utente e un contratto ponderato verificato sono prerequisiti della fase successiva.

## Scansione EMFCUT del 25 novembre 2026

La scelta operativa richiesta dall'utente è l'ibrido `hybrid-e1-gamma01`: **elettroni 1 MeV cinetici e fotoni 0,1 MeV, per produzione e trasporto, FUDGEM=1**, mantenendo gli scope originali per materiali/regioni e le altre schede corrette. Il confronto misurato a quattro bracci raccomandava invece `low01` come riferimento testato conservativo; quella raccomandazione resta nell'evidenza storica. L'utente accetta il compromesso misurato dell'ibrido. La scelta è applicata all'input mantenuto (SHA-256 `58a69bc5fe7ead10e2485409a9ffb07392211ad75e71f929d44c0574f86d3dac`) e a Flair (`6fea64f86fd5aa58e75f27e9e80d3fb3d3d5fe04b403ef5f46b46c36cac13273`). Round-trip nativo Flair e smokes UV8/VIS8 passano; le tabelle confermano Ecut elettronico totale 1,511 MeV e Pcut fotonico 0,1 MeV. I test input passano 51/51. Verifica selezione e hash (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid/verification.json`) · Pubblicazione/round-trip (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid/publication.json`) · Smoke UV/VIS (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid/standalone-smokes.json`) · Test log (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid/tests-green.log`). L'originale deck dell'utente resta una prova d'inizializzazione fallita, non una baseline prestazionale. Le correzioni diagnostiche hanno aggiunto link RQMD/DPMJET con `COALESCE` conservato, FUDGEM esplicito e `LOW-PWXS` WHAT(2) realmente vuoto in FIXED.

Quattro bracci UV da 1.000 origini hanno completato risposta e ricostruzione. Gli eventi ricostruiti sono 120/1000 per `low01`, 133/1000 per `corrected1`, 153/1000 per elettroni 2 MeV e 129/1000 per l'ibrido scelto. Rispetto a `low01`, il braccio 1 MeV riduce i digit BGO del 6,4% e i digit barrel del 35,4%; il braccio a elettroni 2 MeV mostra differenza di selezione ricostruita +3,3 punti percentuali [95%: +1,0, +5,6]. L'ibrido recupera i digit BGO ma mantiene un deficit barrel del 10,3%, −0,108 digit/origine [95%: −0,203, −0,014]. L'utente ha scelto l'ibrido accettando esplicitamente questo cambiamento di risposta; la scelta non implica equivalenza.

CPU nativa: 161,90 / 66,72 / 55,35 / 99,34 s; tempo completo trasporto+risposta: 469,70 / 153,79 / 128,74 / 212,12 s nello stesso ordine. Rispetto a `low01`, l'ibrido riduce CPU nativa del 38,6% e wall completa del 54,8%. `low01` era la raccomandazione indipendente conservativa, **non una prova di convergenza**. Gli intervalli sono esplorativi per questo campione; seed/origini condivisi non producono gli stessi shower o rumore di risposta. La catena usa la risposta diagnostica run1321 e trigger `either`, senza normalizzazione di flusso; Geant4 storico è solo contesto datato. Biasing non è attivo: i pesi non unitari vengono rifiutati dal bridge corrente. Raccomandazione analitica storica (local evidence: `results_test/fluka_emf_optimization_20261125/analysis/recommendation.md`) · Galleria e confronto a quattro bracci (local evidence: `results_test/fluka_emf_optimization_20261125/analysis/comparison-hybrid/index.html`) · Scelta e patch (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid`).

## Biasing EMF del 25 novembre 2026

Dopo la scelta delegata, `EMF-BIAS,255,0.001,0.0001,R0003,@LASTREG,,LPBEMF` è stato rimosso da input, Flair e generazione canonica. Resta il riferimento ibrido analogico: nessun biasing attivo è qualificato per risposta/efficienza evento. La carta esatta resta nello snapshot dello studio. Verifica finale, diff e test (local evidence: `results_test/fluka_biasing_20261125/analog-handoff/verification.json`). Nello studio gli scope risolvono agli indici nativi 1–859, quindi coprono ogni regione, comprese BGO e regioni adiacenti. Il riferimento è l'ibrido operativo 1 MeV cinetici per elettroni e 0,1 MeV per fotoni, con gli stessi tagli di produzione/trasporto. In 8 origini matched la carta esatta e l'analog hanno le stesse colonne native fisiche, 74.238 callback, tutti peso 1; questo campione non dimostra inattività universale. Le prove intenzionalmente attive 2/0,2 e 5/0,5 MeV generano pesi nonunitari e chiudono su score materiali additivi con la convenzione LPB specifica osservata: `Kind 1 DTRACK × WTRACK` più `Kind 2 RULL` già pesato. Non è un contratto generale.

Il confronto UV64 usa varianze per origine e CPU native misurate una volta per braccio. Tutti gli intervalli appaiati al 95% delle differenze di media includono zero; ciò non dimostra equivalenza. Per e5/γ0,5 MeV il rapporto FOM score-specifico rispetto all'analog è 1,118 (materiale, IC 0,706–1,788), 1,115 (BGO, 1,059–1,183), 1,549 (barrel, 1,050–2,724) e 2,597 (gas, 0,249–24,024). Per e2/γ0,2 i rapporti puntuali sono rispettivamente 0,860, 0,979, 1,356 e 6,256; tutti gli intervalli FOM includono 1. Gli intervalli tengono fissa la CPU della singola coorte da 64 origini e non includono incertezza temporale: non sono una prova di guadagno robusto, efficienza di ricostruzione o validità per altri osservabili. Metriche e galleria (local evidence: `results_test/fluka_biasing_20261125/analysis/comparison/index.html`) · Metriche JSON (local evidence: `results_test/fluka_biasing_20261125/analysis/comparison/metrics.json`).

Il bridge di risposta continua a rifiutare pesi nonunitari; le correlazioni evento necessarie per digitizzazione/trigger/ricostruzione non si recuperano moltiplicando depositi per peso. Nessun LPB, soglia attiva o altro biasing è promosso. Handoff e limiti (local evidence: `results_test/fluka_biasing_20261125/handoff.md`) · Report, metriche e verifica analitica (local evidence: `results_test/fluka_biasing_20261125/analysis/comparison/report.md`) · Galleria FOM (local evidence: `results_test/fluka_biasing_20261125/analysis/comparison/index.html`) · Contratto LPB (local evidence: `results_test/fluka_biasing_20261125/weight-contract.md`) · Riferimento ufficiale e alternative ordinate (local evidence: `results_test/fluka_biasing_20261125/bias-reference.md`) · Ricevute native (local evidence: `results_test/fluka_biasing_20261125/runtime-summary.json`) · Verifica sincronizzazione canonica (local evidence: `results_test/fluka_biasing_20261125/canonical-sync/verification.json`).

## Ottimizzazione misurata della pipeline (27 novembre 2026)

Il build aggiornato del ponte nativo usa `-O2 -fno-fast-math` e ZSTD livello 1 senza perdita. Il vantaggio nativo osservato riguarda soprattutto CPU e spazio: nelle prove seriali da 300 origini, la CPU utente è scesa del 4,2–5,9% rispetto ai due baseline e il ROOT grezzo del 4,97%; la riduzione media del wall osservato è 3%, ma le due coppie su desktop condiviso sono rumorose e non garantiscono la velocità di produzione. Un eseguibile passato con `--executable` resta quello fornito: per usare il build aggiornato, ricompilare il ponte o indicare esplicitamente il nuovo binario.

Per la traduzione, le sole tabelle numeriche native `fluka_native_tracks` e `fluka_native_callbacks` usano un writer numerico C++ compilato sincrono. Tutte le righe e i controlli sono mantenuti, inclusi i buffer completi delle tabelle e le stringhe ROOT gestite dal writer originale. Sul caso misurato da 300 origini, la conversione completa è passata da 18,80 s a 15,60 s in media (−17,06%), con circa 0,095 GB di RSS aggiuntiva media. Le misure integrate sono riportate qui sotto con il loro ambito: le prove bounded non garantiscono throughput di produzione o per campagne da un milione di eventi.

Le prove conservano l'ibrido esistente (elettroni 1 MeV cinetici, fotoni 0,1 MeV), geometria, schede fisiche, seed e biasing invariati. Non è stata ridotta alcuna informazione scientifica. Per la catena downstream continua a servire `--keep-raw`: il ledger verifica hash e provenienza del dump nativo e dei relativi input. Il pilot del runner usa 128 eventi come default; non è un limite del generatore. Per richiedere un `--events` maggiore occorrono truth e riferimento dei vertici validi per quello stesso campione.

### Run UV da 3.000 origini — ricevuta di esecuzione

La ricevuta locale completata riporta 3.000 origini UV, 15.000 primarie, zero aborti/errori/recuperi geometrici e tutti i pesi unitari. Il trasporto nativo ha impiegato **297,918 s**; la traduzione **135,179 s**; totale trasporto nativo + conversione **433,096 s**. RSS di picco: **1,306 GB** nel processo nativo e **2,651 GB** nel traduttore. Per questa esecuzione in un singolo lotto da 3.000, il semplice rapporto temporale corrisponde a circa **40,10 ore per milione di origini** per trasporto+conversione. È una proiezione lineare di questo caso locale, non include esportazione sorgente o fasi downstream e non è una promessa di throughput.

Le ricevute temporali fresche per i casi da 300 riportano VIS4pi0 da 54,071 a 48,216 s (−10,83%) e UV selezionato da 59,816 a 57,380 s (−4,08%). Questi confronti dipendono dal contesto e dalla dimensione del lotto; non attribuiscono da soli il delta alla modifica del codice. Task 4 è completato e la revisione finale è PASS. La coorte downstream UV da 300 passa su 28 coppie ROOT: chiavi/schemi e buffer fisici esattamente uguali, senza array fisici ignorati; entrambi i bracci conservano 300 origini, 60 selezioni h85 e 42 ricostruzioni. Anche i confronti appaiati VIS4pi0 nativo/compatto passano e i buffer fisici del prefisso UV3000 sono bitwise-identici nei dump nativo e ROOT compatto. Nel confronto cross-size, la sola eccezione è l'ordine/numero dei cicli delle chiavi ROOT dovuto ad AutoSave tra coorti di dimensione diversa; inventario oggetti/classi, schemi e dati del prefisso restano esatti, eccezione esplicita approvata dal revisore. Le prove same-cohort mantengono confronto rigoroso di chiavi/cicli. Il report integrato (local evidence: `results_test/fluka_pipeline_perf_20261127/integration/report.md`), le figure (local evidence: `results_test/fluka_pipeline_perf_20261127/integration/matched-pipelines.png`) e la revisione finale (local evidence: `results_test/fluka_pipeline_perf_20261127/final-review.md`) riportano prove e limiti. Il run UV3000 resta una prova diagnostica di trasporto/conversione, non una validazione di fisica o risposta completa.

Dettagli, limiti, confronti esatti e ricevute: misure native (local evidence: `results_test/fluka_pipeline_perf_20261127/native/report.md`), misure del ponte (local evidence: `results_test/fluka_pipeline_perf_20261127/bridge/report.md`), revisione indipendente del ponte (local evidence: `results_test/fluka_pipeline_perf_20261127/bridge/review.md`) e piano della campagna (local evidence: `results_test/fluka_pipeline_perf_20261127/plan.md`). Il risultato integrato e i limiti sono registrati nel report e nella revisione linkati sopra.
