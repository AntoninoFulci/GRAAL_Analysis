# Dati della risposta Geant4

Dal 1 dicembre 2026 la risposta usa il [bundle JSON versionato](../data/geant4_response/selected26_legacy09_v1/manifest.json), circa 168 KiB. Comprende BGO/barrel per i run di riferimento 1321 e 1324, NEW_PLAN, cilindri, forward e ricostruzione, inizializzazione centrale, trigger 09/26 e tagger. La geometria e i kernel numerici non cambiano.

I launcher della risposta Geant4 non leggono più database a colonne fisse, sorgenti Fortran, tabelle di calibrazione archiviate o HBOOK originale. Il tagger continua a consumare l'estrazione ROOT verificata degli istogrammi. La conversione non modifica originali, trasporti, campagne o prodotti scientifici storici. Dal 2 dicembre anche la preanalisi PID MC usa esclusivamente i contorni JSON descritti sotto: il replay completo arriva al default Stage2 senza aprire l'archivio.

## Formato e provenienza

Ogni profilo contiene `schema`, `profile`, `data` e `reference_sources`. Il manifest identifica il bundle, gli SHA256 dei profili e le origini/converter. JSON conserva esattamente i valori binary32 e binary64 già interpretati, senza una nuova normalizzazione numerica. Le tabelle ROOT tipizzate restano l'interfaccia dei kernel C++.

Il [lettore comune](../03_mc_simulation/geant4/response_data.py) rifiuta JSON ambiguo, numeri non finiti, profili assenti, hash diversi e link che escono dal bundle. Restituisce copie indipendenti. Nei nuovi metadati:

- `sources`: file JSON realmente consumati, con percorsi assoluti e SHA256; ricontrollati prima della pubblicazione;
- `reference_sources`: identità documentarie degli originali; nessun file originale viene aperto;
- `configuration_bundle`: identità del bundle, profilo e hash del manifest.

Il trigger confronta `reference_database_sha256` con il database applicato alla risposta: profili JSON distinti non eliminano il controllo di coerenza. Il tagger conserva sia l'identità dell'HBOOK originario sia il controllo esatto del payload degli istogrammi ROOT. NEW_PLAN e cilindri richiedono gli adattatori nativi aggiornati al nuovo campo documentario; i nuovi binari continuano a leggere anche configurazioni storiche senza aprire l'archivio.

## Uso

Il default dei launcher è il bundle incluso nel checkout. `--response-data /percorso/bundle` seleziona un bundle esplicito; `--legacy-data` è solo un alias di compatibilità e accetta anch'esso JSON, mai l'archivio. Nelle API Python il parametro dei launcher è `response_data`; il tagger usa `data_directory`.

La configurazione centrale resta esplicita. [write_bgo_config](../03_mc_simulation/geant4/bgo_config.py) richiede soglie, RCNT/TDE, XBA1 e dichiarazione d'inizializzazione. `write_modern_prean_profile` carica invece il profilo nominato già convertito, compresa l'evidenza d'ambiente fornita il 10 novembre: non rilegge shell text e non accetta più `environment_evidence`. Soglie diverse richiedono l'API esplicita.

Un vecchio ROOT centrale viene rifiutato dal launcher con istruzione di rigenerazione. Per conservarne l'inizializzazione dichiarata:

```sh
python -B -m mc_simulation.geant4.bgo_config \
  --from-config /percorso/config-originale.root \
  --output /percorso/nuova-config.root
```

La migrazione controlla tipi e ogni valore delle tabelle native prima di pubblicare un file nuovo; non sovrascrive l'originale e non apre le sue fonti archiviate. Per nuovi piani di replay, fissare il nuovo ROOT e i suoi hash, includere manifest/profili JSON nello snapshot e fissare i binari compatibili. I pin dei piani storici non vanno riscritti.

## Conversione e test

I [parser preservati](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/geant4/tests/reference_import) appartengono solo alla conversione offline e ai test. Una riconversione richiede gli originali completi e una destinazione nuova:

```sh
python -B -m mc_simulation.geant4.tests.reference_import.convert \
  results_test/nuova-verifica/bundle
```

Il converter registra hash degli originali e del proprio codice, ricontrolla le fonti e produce JSON byte-per-byte riproducibile. Nessun fallback al vecchio archivio è presente nei lettori di produzione. I [test del confine](../tests/test_geant4_response_data.py) confrontano ogni tabella ROOT, bloccano accessi all'archivio, controllano corruzione del bundle, modifiche concorrenti e migrazione BGO.

La migrazione riguarda i riferimenti della risposta Geant4 e del bridge FLUKA condiviso, più i quattro contorni PID MC. Il generatore storico richiamato da altri workflow resta fuori da questo cambiamento. Qualificazione fisica per periodo, trasferimento UV→VIS, MC indipendente e luminosità assoluta restano nel [piano efficienze/sezioni d'urto](../docs/plans/2026-12-01-geant4-efficienze-sezioni-urto.md).

## Contorni PID MC

Il [bundle PID](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/data/mc_pid/etadeu_v1) contiene quattro contorni proton/pion, centrale/forward: `format=graal-pid-contour`, `schema=1`, profilo, assi e unità, punti e `reference_sources`. I punti conservano esattamente i valori binary32 interpretati dal riferimento; le etichette degli assi descrivono le coordinate effettive, correggendo soltanto le etichette documentarie PAW invertite. Il [lettore C++](../01_pre_analysis/LegacyForwardPid.h) lascia invariati lookup300, operazioni binary32, precedenze e gate fisici. Rifiuta contorni non validi, chiavi duplicate, contenuto finale extra, valori non finiti e archivio PAW; nessun fallback.

Il [launcher](../scripts/run_preanalysis.py) e il [default ROOT](../01_pre_analysis/PreAnalysis.C) usano questo bundle. La provenienza autentica i JSON realmente consumati; percorsi/hash originali restano identità documentarie, senza accessi ai file storici. La policy PID dei dati misurati e i percorsi ML mantengono il proprio contratto.

Per riconvertire offline in una **destinazione nuova**:

```sh
python -B scripts/convert_mc_pid_reference.py \
  --archive docs/reference/fortran \
  --output results_test/nuova-verifica/mc_pid
```

[Test del formato](../tests/test_mc_pid_data.py), [oracolo forward](../tests/test_legacy_forward_pid.py), [oracolo centrale](../tests/test_legacy_central_pid.py) e [integrazione senza archivio](../tests/test_parallel_preanalysis.py) verificano riproducibilità, punti binary32, bordi/nextafter e launcher/ROOT. Gli originali Fortran restano preservati per conversione e test.

Evidenze d'installazione e verifica: rapporto della migrazione (local evidence: `results_test/geant4-modern-response-20261201/report.md`).

## Installazione trima verificata

Per nuovi replay fino alla selezione corrente usare `/data/graal/runtime/geant4-current-chain-20261202/env.sh`. Il wrapper fissa uno snapshot di 312 file con riferimenti JSON e bundle Stage1/Stage2 approvati, anteponendolo ai pacchetti della virtualenv. Riusa i binari compatibili del precedente `/data/graal/runtime/geant4-forward-aligned-20261202/env.sh`, compresi H13/H14+V14/RUSSWALL. Espone `GRAAL_NEWPLAN_EXE`, `GRAAL_CYLINDERS_EXE`, `GRAAL_CENTRAL_EXE` e `GRAAL_FORWARD_EXE`; passarli ai launcher tramite `--executable`. Impostare TMPDIR/MPLCONFIGDIR nella nuova campagna diagnostica. Checkout principale, virtualenv e campagne congelate restano preservati. Runtime, replay e verifiche (local evidence: `results_test/geant4-current-chain-20261202/report.md`).

Replay UV5k/VIS1k con selezione corrente: h70/h80 4.995/994, h85 1.133/271, finale Stage2 739/220. Controllo χ² con gli stessi gate: stesse origini finali, sei/zero assegnazioni di fotoni diverse. Tutti i valori ROOT h80/h85/Stage2 coincidono fra candidato e installazione; file-open tracing completo rileva zero accessi Fortran. I ledger h70 sono autenticati rispetto al produttore e al fascio prima del join. Sono frazioni diagnostiche su origini già usate, con risposta1321 per entrambi i profili.

Replay della migrazione JSON UV10k: 57 tabelle della risposta e 1.785 righe h70 identiche al riferimento, senza accessi all'archivio; dettagli e prove (local evidence: `results_test/geant4-modern-response-20261201/report.md`). Le differenze pregresse nei limiti del tracking sono riallineate dal 2 dicembre: verifica separata UV5k (local evidence: `results_test/geant4-tracking-alignment-20261202/report.md`). Il recupero di eventi è effetto delle correzioni di ricostruzione, non della conversione JSON.
