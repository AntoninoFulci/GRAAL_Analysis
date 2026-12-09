# Recupero dei flussi mancanti — piano di validazione ed esecuzione

> **Per gli agenti esecutori:** leggere questo piano e il design collegato. Usare `superpowers:subagent-driven-development` per l'esecuzione delegata, oppure `superpowers:executing-plans` per quella diretta. Le attività sono tracciate con checkbox. Le istruzioni del repository prevalgono sui default delle skill, inclusi percorsi, autorizzazioni e integrazione Git.

**Obiettivo:** stabilire quali esposizioni polarizzate mancanti siano recuperabili senza introdurre distorsioni o incertezze non controllate su Σ, quindi produrre un'applicazione sperimentale separata nei soli domini qualificati.

**Architettura:** riutilizzare la catena esistente: stage 06 possiede calibrazione e assi indipendenti; stage 07 inventario, Extra Trees ibrido, protocollo e confronti; stage 08 esposizioni e stimatori. Prima si misura il recupero con soli POL1/POL2 validi; poi si valida il recupero ML su flussi noti mascherati. Nessuna riscrittura generale, nessuna adozione automatica.

**Stack esistente:** Python ≥3.10 compatibile con PyROOT, ROOT/uproot, NumPy/SciPy, scikit-learn Extra Trees, pytest. Riutilizzare l'ambiente verificato; nessun aggiornamento di dipendenze previsto.

**Specifica:** [design del 10 novembre](2026-11-10-flux-recovery-design.md), [contratti e stato implementativo](../../wiki/flux-energy-recovery.md), [stage 07](../../wiki/07-flux-studies.md), [istruzioni del repository](../../AGENTS.md). Il design descrive anche lacune software successivamente risolte: non reimplementarle.

**Stato del piano, 1 dicembre 2026:** esecuzione autorizzata dall'utente («Perfetto, vai procedi») e avviata con sub-agenti nella [campagna locale](../../results_test/flux-recovery-20261201/report.md). T0–T2 completati; T3–T5 hanno prodotto diagnostiche e individuato prerequisiti scientifici ancora mancanti. Nessuna qualificazione o adozione ML, nessun final consumato. I risultati storici restano distinti dai nuovi dati. Questo piano resta attivo per il lavoro scientifico aperto, mappato anche nella [wiki](../../wiki/flux-energy-recovery.md).

| Task | Stato della campagna locale |
| --- | --- |
| T0 | Runtime e 227 identità acquisiti; nominali Stage 1 / χ² dichiarati |
| T1 | Inventario completo, due h80/cache autenticati, nessuna riserva finale attestata |
| T2 | Baseline 11.775→12.041 (+266), recount e parità diretta verificati |
| T3 | 854 assi autenticati, quattro griglie confrontate; nessuna griglia qualificata |
| T4 | Pilot 20 repliche completato; normalizzazione non qualificata e maschere realistiche parziali |
| T5 | Coverage descrittiva; 0/53 coppie POL con supporto completo; closure ML non ammissibile, sola rappresentazione completata con 20 repliche |
| T6 | Non congelabile: [prerequisiti concreti](../../results_test/flux-recovery-20261201/protocol/readiness.md) |
| T7 | Non eseguito: nessuna policy qualificata |
| T8 | Consegna diagnostica completata; revisione indipendente 36/36, nessun rilievo bloccante; temporanei rimossi |

**Estensione del 2 dicembre 2026 completata, autorizzata con «Ok procedi»:** verificata la calibrazione dei raw già misurati delle run 1442/1505 nel dominio UV. Il [contratto diagnostico](../../results_test/flux-domain-calibration-20261202/control/contract.md) assegna C1 (fit propri e controlli mascherati), C2 (esposizioni e Σ) e C3 (revisione); il [ledger](../../results_test/flux-domain-calibration-20261202/control/progress.md) registra l'esecuzione. C1 ha prodotto 26 fit riusciti e 16 confronti su otto controlli scelti prima dei fit. C2 aggiunge 27 eventi UV, portando il totale UV/VIS a 12.068, con 20 repliche appaiate e spostamento massimo centrale di Σ pari a 0,171 errori statistici. Precisione quasi invariata. Passati 25 test mantenuti e 509 verifiche indipendenti; [rapporto e limiti](../../results_test/flux-domain-calibration-20261202/report.md), [consegna e prossimi passi](../../results_test/flux-domain-calibration-20261202/handoff.md). Questo lavoro riutilizza misure raw, senza promuovere T6/T7 o qualificare un recupero ML. Restano aperti incertezza fisica di calibrazione/polarizzazione, compatibilità col nominale Stage 2 e policy per l'eventuale adozione.

**Seguito del 2 dicembre completato, autorizzato con «procedi con i prossimi passi»:** [campagna C4–C6](../../results_test/flux-domain-followup-20261202/report.md). C4 recupera i due fattori condizionali nuovi e propaga 40 variazioni sul nominale Stage 1 senza migrazioni; 27 likelihood di 1442 restano prive di validazione numerica della derivata. C5 produce replay Stage 2 completi dei soli input locali 1998 UV/1999 VIS: recupero UV confermato +27 (10.160→10.187), VIS 1.863 invariato, totale recuperato locale 12.050. Due slot UV diventano non stimabili col pairing; nessun fallback cambia. C6 consegna [proposta Stage 06/08](../../results_test/flux-domain-followup-20261202/policy/domain-calibration-proposal.md) e inventario 2001: h80 accessibile, assi propri POL1/POL2 e supporto GeV ancora da determinare. [Handoff per sub-agenti](../../results_test/flux-domain-followup-20261202/handoff.md). Nessuna somma dei blocchi ignoti, incertezza fisica totale, adozione o final; T6/T7 restano aperti.

**Continuazione C7 del 2 dicembre completata, autorizzata con «ok procedi»:** [nuova campagna diagnostica](../../results_test/flux-likelihood-resolution-20261202/report.md). Risolti tutti i 27 fallimenti numerici likelihood 1442, con 1.701 radici dello stesso score, controlli del minimo e nove verifiche Decimal predeterminate; soglie C4 invariate. Ora validati 81 likelihood + 81 ratio conservati del solo target; 240 slot e 78 non stimabili rimangono espliciti. Review indipendente: 64.102 controlli numerici, di metodo e preparazione pilot. Nuovo massimo SD condizionale 4,30249e-7 sul sottospazio esteso, senza somma dei blocchi ignoti o incertezza fisica totale. Il [contratto pilot 2001](../../results_test/flux-likelihood-resolution-20261202/period2001/pilot-contract.md) congela quattro run e budget; nessuno scanner o scan remoto eseguito. [Consegna aggiornata](../../results_test/flux-likelihood-resolution-20261202/handoff.md): driver/preflight legacy 2001, eventuale implementazione opzionale Stage 06/08 e operatori sul nominale Stage 2 restano lavori distinti; nessuna adozione o final, T6/T7 aperti.

**Chiusura tecnica C8/C9/C10 del 2 dicembre, richiesta «fai tutto … usa sempre sub agents»:** [rapporto finale](../../results_test/flux-completion-20261202/report.md). C8 completa un solo passaggio h80 2001 sulle quattro run fissate, otto fit propri e ledger di 512 coppie: 220 ammesse diagnosticamente, 292 rifiutate; nessun nominale/Stage 2 2001 o guadagno eventi implicito. C9 implementa produttore e loader opzionali mantenuti con 108 chiavi, +27 UV Stage 2 e VIS invariato; baseline e rollback esatti. Il rilievo di provenienza della review è corretto con validazione condivisa, 171 test finali passati e [riesame](../../results_test/flux-completion-20261202/review/code/rereview-round1.md). C10 ricostruisce operatori sul nominale Stage 2: 40 variazioni stabili, 160/240 punti qualificati per target, 3.360 controlli del minimo e 18 Decimal passati; nessuna matrice Stage 1 trasferita. [Review scientifica](../../results_test/flux-completion-20261202/review/science/report.md): C8/C10 specifica e qualità PASS, verifier read-only e massimo RSS corretti. T6/T7 restano aperti per scala fisica/correlazioni/qualificazione, non per questi controlli tecnici; nessuna adozione automatica o final. I controlli fisici aggiuntivi sono già dichiarati indisponibili dal proprietario.

Le checkbox indicano attività eseguite, non qualificazione positiva del dominio. Un controllo può concludersi con evidenza insufficiente o esclusione. Output aggiuntivi di A sono in `inventory-audit/` e `baseline-audit/` per preservare le pubblicazioni native esclusive. La diagnosi del supporto distingue l'intero asse dal dominio di analisi; il gate corrente non è stato modificato.

## 1. Punto di partenza e scelte operative

- L'11 novembre è stata adottata per le asimmetrie la policy `paired_pol_independent_brem`: POL1/POL2 misurati validi bastano; BREM resta un controllo separato. Il pilot locale documenta +268 eventi UV e +21 VIS, totale +289 (+2,21%) su sette run. Non trasferire quei numeri alla ricostruzione attuale. [Evidenza riassunta](../../wiki/status.md).
- La CLI comune-energia implementa già `inventory`, `baseline`, `develop`, `freeze`, `verify`, `apply`, con autenticazione degli input e pubblicazione esclusiva. La qualificazione ML resta aperta; lo storico `selected_policy=null` non viene superato dai test software.
- I report storici sotto `results_test/flux-baseline-20261111/` e `results_test/flux-recovery-20261110/`, citati dalla wiki, non erano presenti nel checkout durante questa pianificazione. Cercarli negli archivi autorizzati; assenza locale non significa inesistenza. Non fabbricare sostituti con gli stessi nomi.
- Il caso `2001_uv` riguarda 137 run con dati ma QA del flusso polarizzato insufficiente per copertura delle strip. Va diagnosticato come problema di calibrazione/supporto; non riclassificato automaticamente come istogramma mancante.
- Il default del 1 dicembre comprende Stage 2 per UV e VIS. I nominali del 25 novembre recuperati dal lavoro post-BDT non diventano retroattivamente Stage 2. Ogni confronto deve congelare pairing, bundle, soglie e provenienza. [Stage 2](../../wiki/stage2-pairing.md), [inventario post-BDT](../../results_test/post-bdt-physics-20261201/inventory/report.md).
- L'adattatore attuale [energy_closure.py](../../07_flux_studies/energy_closure.py) usa `phi_edges_rad(12)`, `best_binning=False` e il default `pair_sum` di [extract_sample](../../08_observable_extraction/extraction.py). Non applica una selezione candle. Questa configurazione è un riferimento diagnostico preciso, non prova di equivalenza a qualsiasi estrazione di produzione.
- Il modello corrente usa 64 alberi e `n_jobs=1`; il tuning comune-energia chiama solo Extra Trees. Il modulo storico contiene anche Kernel Ridge: non includerlo nel nuovo studio. La policy di calcolo del 25 novembre richiede un benchmark e utilizzo efficace delle risorse allocate, anche parallelizzando lavori indipendenti.

**Scelta operativa del piano:** partire da un pilot diagnostico con la convenzione già implementata, su input autenticati. Usare Stage 2 corrente se i prodotti compatibili esistono; altrimenti dichiarare un pilot su pairing χ² congelato, senza presentarlo come validazione del default corrente. La qualificazione finale vale soltanto per ricostruzione e convenzioni dichiarate; un trasferimento al default deve essere verificato esplicitamente.

**Alternative già risolte:** la sola baseline misurata resta il riferimento e può essere l'esito finale se il ML non passa; Extra Trees ibrido su energia è il metodo concordato; training nativo per strip, altri modelli e pooling fra periodi non qualificati non sono alternative da riaprire durante questa esecuzione.

## 2. Invarianti globali

1. Preservare input raw, coorte immutabile UV+VIS, manifest, esclusioni, tagli per periodo, 26 feature Stage 1, bundle/provenienza, Fortran, GEANT4 e risultati scientifici storici. Non cambiare i BDT per migliorare il recupero dei flussi.
2. Preservare schema 2 / `pairing_missing_mass`, domini UV/VIS, convenzioni di esposizione/polarizzazione, ratio/likelihood, bin scientifici e divisori dei bin finiti. La griglia ML può cambiare sullo sviluppo; non modifica i bin della misura.
3. POL1 è verticale, POL2 orizzontale. BREM assente è diverso da zero misurato e da BREM difettoso. Recuperare solo BREM non aggiunge eventi a Σ.
4. Distinguere input assente localmente, flusso raw assente, istogramma calibrato assente, misura difettosa, calibrazione insufficiente e run esclusa. Le esclusioni condivise valgono anche per donatori e training.
5. Usare conteggi h80 inclusivi, mai conteggi selezionati ηπ⁰ come normalizzazione del flusso. h85, ricostruiti e h80 non sono intercambiabili.
6. Flussi sulla griglia comune = integrali nei bin energetici. Trasferire per sovrapposizione conservativa; contabilizzare code, underflow/overflow e supporto. Nessuna extrapolazione implicita.
7. Mapping all'estrazione con veri ID strip 1–128 e asse indipendente autenticato da h80/QA. Non copiare asse del donatore, dell'altro stato o del flusso nascosto. Un candidato energetico senza asse valido non entra in Σ.
8. Donatori nello stesso periodo/stato, uno per lato, partizioni consentite. Distanze dall'ordine completo del manifest. I 15 minuti per posizione sono un'assunzione storica, non tempi misurati.
9. Tutti gli stati di una run e l'intero blocco di acquisizione restano nello stesso ruolo statistico. Nessuna verità mascherata, Σ osservata o performance finale entra in feature, scelta dei donatori o tuning.
10. Gli stati misurati validi restano misurati; quelli difettosi non vengono sostituiti silenziosamente. La sostituzione di verità nota è consentita soltanto nella closure mascherata esplicita.
11. Fallimenti, punti non stimabili e repliche mancanti restano nei denominatori. Covarianze ignote non diventano zero. Nessuna somma incompleta è chiamata errore totale.
12. Output diagnostici in una nuova radice `results_test/<campagna>/`; input acquisiti in `data/` o `data_test/`. Il default proposto è `results_test/flux-recovery-20261201/`, da verificare libero prima dell'uso. Se occupato, scegliere e registrare un suffisso nuovo; non sovrascrivere.
13. Nessun job lungo/remoto, nuova ricostruzione massiva, training BDT o modifica di campagne attive segue dalla sola consegna di questo piano. Quando verrà richiesta l'esecuzione, completare preparazione e benchmark necessari prima dell'eventuale decisione su una campagna lunga.
14. Stage 09 resta inattivo. Nessuna qualificazione di sezioni d'urto deriva dalla policy POL-only o da questo studio di Σ.
15. Ogni worker deve sapere: **non sei solo nel repository; non annullare modifiche altrui; rispetta ownership e adatta il lavoro alle modifiche concorrenti**. L'integratore possiede Git, documentazione comune e decisioni di lancio.

## 3. Punti critici della revisione

| Caso | Comportamento richiesto | Prova e task proprietario |
|---|---|---|
| BREM solo assente/zero/difettoso | Denominatori distinti, nessun falso guadagno ML di Σ | T1/T2; test inventario, baseline e BREM-only |
| Flusso presente ma QA insufficiente, incluso `2001_uv` | Causa esplicita; niente sostituzione o rilassamento automatico della QA | T1/T3; audit per stato/strip e test assi non coperti |
| Cambio pairing, binning, input o sorgenti durante il lavoro | Rifiutare riuso incompatibile e congelare nuova identità | T0/T2/T6; provenance, parità col motore corrente e test input-drift |
| Truth mascherata o run già usata che entra nel final | Predizioni invarianti alla truth; final non riutilizzato per tuning | T4/T6; test leakage, ruoli e ricevuta monouso |
| Donatori condivisi, POL congiunti, fit/repliche falliti | Repliche allineate, supporto congiunto e fallimenti conservati | T5/T6; test cross-state, coverage e paired closure |

Riutilizzare i test esistenti elencati in §7. Aggiungere regressioni soltanto per difetti riprodotti o comportamento necessario non coperto, nella suite del proprietario. Non scrivere test che duplicano i dati o forzano risultati storici a soddisfare un nuovo contratto.

## 4. Proprietà, interfacce e delega

Per il primo ciclo bastano un coordinatore e al massimo tre worker simultanei. Con più incarichi, procedere per ondate; non confondere parallelismo degli agenti con budget CPU dei processi scientifici.

| Ruolo | Compiti | File di codice posseduti, solo se una correzione è necessaria | Prodotti di campagna posseduti |
|---|---|---|---|
| Coordinatore/integratore | T0, T6, T8, merge dei contratti, avvii | [energy_campaign.py](../../07_flux_studies/energy_campaign.py), [energy_protocol.py](../../07_flux_studies/energy_protocol.py) e relativi test | `inputs/`, `config/`, `protocol/`, `report.md`, `handoff.md`, `logs/` comuni |
| A — inventario/esposizioni | T1, T2 | [calibrated_data.py](../../07_flux_studies/calibrated_data.py), [recovery_budget.py](../../07_flux_studies/recovery_budget.py), [flux_v2.py](../../08_observable_extraction/calibration/flux_v2.py) e relativi test | `inventory/`, `baseline/` |
| B — assi/rappresentazione | T3 | [energy_recovery.py](../../07_flux_studies/energy_recovery.py), [energy_exposures.py](../../08_observable_extraction/calibration/energy_exposures.py), stage 06 pertinente e relativi test | `axes/`, `representation/` |
| C — modello/incertezze | T4, parte modello di T5 | [energy_validation.py](../../07_flux_studies/energy_validation.py), [neighbor_models.py](../../07_flux_studies/neighbor_models.py) e relativi test | `resources/`, `development/`, `uncertainty/` |
| D — osservabili | parte closure di T5, T7 | [energy_closure.py](../../07_flux_studies/energy_closure.py), [flux_observable_closure.py](../../07_flux_studies/flux_observable_closure.py) e relativi test | `closure/`, `application/` |
| Revisore indipendente | T6 preflight, T8 conclusivo | Sola lettura di codice e output; nessuna correzione concorrente | `review/` |

`stage 06 pertinente` significa [strip_energy_flux.py](../../06_calibration/strip_energy_flux.py), [flux_build.py](../../06_calibration/flux_build.py), [calibrated_flux_root.py](../../06_calibration/calibrated_flux_root.py) e [build_strip_energy_flux.py](../../06_calibration/build_strip_energy_flux.py), previa assegnazione esplicita del file interessato. I test misti di integrazione sono del coordinatore. Il worker segnala correzioni fuori ownership; il coordinatore trasferisce il file prima della modifica. Nessuna riscrittura degli stimatori è pianificata.

**Interfacce da riusare:**

- `load_campaign(config)`, `run_inventory(config, output)`, `run_baseline(config, output)`, `run_study(config, output, *, phase='development', protocol_sha256=None)` e `run_application(protocol_path, verification_path, output)` nel proprietario della campagna.
- `conservative_transfer(values, source_edges, destination_edges, *, underflow=0., overflow=0.)`, `IndependentStripAxis`, `load_independent_axes(product_path, provenance_path, *, manifest, h80_paths)` e `map_energy_to_strips(values, energy_edges, axis)` nel proprietario energetico.
- `evaluate_energy`, `predict_energy`, `calibrate_energy_uncertainty`, `energy_replicas`, `grouped_energy_coverage` nel proprietario del modello; conservare contratti e firme esistenti.
- `compare_energy_scenarios` e `compare_recovered_sample` nel proprietario della closure, che delega a `extract_sample` dello stage 08.
- `freeze_protocol`, `claim_final`, `complete_verification`, `load_verified_result`, `decide_energy_runs`, `qualify_energy` nel proprietario del protocollo. Nessun secondo sistema di ricevute o qualificazione.

**Sequenza:** T0 → T1, inclusa riserva finale → T2; dopo T1, T3 e preparazione T4 possono procedere in parallelo. Il benchmark T4 usa solo train/calibration ammessi. T5 richiede baseline, assi/rappresentazione e modello disponibili. T6 congela e verifica una sola volta. T7 dipende da qualificazione positiva; T8 si esegue anche in caso di esito negativo o insufficiente.

**Prompt da consegnare a ogni worker:**

> Esegui soltanto T[n] del piano, dopo averne letto specifica, invarianti e dipendenze. Non sei solo nel repository: non annullare modifiche altrui. Ownership: [file esatti e sottocartella output assegnati]. Consuma [prodotti e hash ricevuti]; produci [deliverable del task]. Riusa il comportamento esistente; correggi codice solo dopo aver dimostrato il difetto. Non scrivere in output di altri worker, non alterare esclusioni o prodotti scientifici storici, non consumare la verifica finale. Riporta comandi, ambiente, hash, risultati, denominatori, limiti e file cambiati. Se manca un prerequisito, documenta l'evidenza e prosegui soltanto le parti indipendenti. Nessun commit/push o lancio fuori dal budget assegnato.

## 5. Task operativi

### T0 — Congelare contesto e confini di esecuzione

**Owner:** coordinatore. **Dipendenze:** nessuna.

- [x] Leggere i riferimenti del §1 e rileggere sorgenti correnti prima di eseguire. Il grafo locale del 19 novembre è un indice storico, non certificazione del runtime corrente.
- [x] Registrare branch/HEAD, modifiche locali pertinenti, sessioni o processi concorrenti e hash dei sorgenti consumati. Non usare solo HEAD come identità in un checkout modificato.
- [x] Scegliere radice nuova e runtime già disponibile. Verificare che gli import `flux_studies`, `calibration`, `observable_extraction` risolvano al checkout dichiarato e che Python/PyROOT siano compatibili. Non riparare ambienti di campagne attive.
- [x] Dichiarare obiettivo del primo ciclo: pilot diagnostico o qualificazione del default corrente. Registrare pairing, bundle Stage 1/2, soglie, campione, energia, φ, masse, azimut, candle, estimatori e policy di esposizione in `inputs/extraction-contract.json`.
- [x] Stabilire storia d'uso e regole di accesso del final prima di osservare diagnostiche utili al tuning. Metadati/identità necessari all'inventario sono distinti da metriche e residui del final, riservati a T6.
- [x] Assegnare ownership e sottodirectory; annotare limiti del lavoro autorizzato. Ogni modifica concorrente degli input o del codice congelato richiede nuovo snapshot prima di proseguire.

**Output:** `inputs/extraction-contract.json`, `inputs/runtime.json`, `inputs/source-sha256.json`, `handoff.md` iniziale. **Chiusura:** identità e ambito espliciti, nessuna dipendenza da default mobili. I contratti saranno inclusi nell'indice dei prodotti autenticato in T6; non aggiungerli silenziosamente a campi JSON che la CLI non consuma.

### T1 — Inventario per run/stato e cause delle assenze

**Owner:** A. **Dipendenza:** T0.

- [x] Inventariare run protoniche del [manifest](../../config/support/run_manifest.csv) e [policy qualità](../../config/support/run_quality_exclusions.json). Separare popolazione nominale da sottoinsieme con input realmente disponibili.
- [x] Localizzare flusso calibrato, raw quando necessario alla diagnosi, h80 inclusivi, relativi conteggi e QA, ricostruiti compatibili. Verificare percorso, SHA256, UUID ROOT, oggetti/alberi, identità run/stato, provenienza e compatibilità di selezione. Consultare inventari già disponibili prima di nuove scansioni.
- [x] Riutilizzare una cache dei conteggi solo se autenticata esattamente agli h80 dichiarati. Un campione parziale non autorizza il riuso della contabilità completa; un h85 non soddisfa il requisito h80.
- [x] Produrre tabella per run/stato con almeno: periodo, profilo, esclusione, disponibilità raw/calibrato/h80/reco, stato della misura, conteggio inclusivo, asse indipendente, supporto, donatori possibili, motivo di non utilizzabilità.
- [x] Separare BREM-only da POL1/POL2 mancanti; distinguere stime energetiche possibili da vere esposizioni ammissibili. Contare eventi una volta sola; conteggi non disponibili restano mancanti, non zero.
- [x] Tracciare le 137 run `2001_uv` fino alla causa QA. Se flusso raw esiste e manca calibrazione valida, assegnare diagnosi a T3. Non abilitarle cambiando soglie QA o etichettandole come assenze ML.
- [x] Preparare `config/inventory.json` e lanciare il comando `inventory` di §8, quando i suoi input obbligatori esistono. Senza h80 o flusso accessibile, consegnare comunque inventario di disponibilità e lista puntuale degli input da acquisire; non fabbricare una configurazione eseguibile.
- [x] Con C e coordinatore, fissare partizioni per run/blocchi e riserva finale sulla sola disponibilità, storia d'uso e metadati, prima delle diagnostiche T2/T3. Scrivere `config/assignments.json` e `config/baseline-development.json`, quest'ultimo con `cohort_runs` limitato ai ruoli non-final. L'inventario completo può riportare conteggi amministrativi; non pubblicare Σ o residui del final prima di T6.

**Output:** output nativi `inventory/inventory.json`, `inventory/baseline.json`, `inventory/campaign.json`; audit aggiuntivo `inventory/availability.csv` e `inventory/report.md`. **Chiusura:** ogni run/stato in scope ha classificazione e causa verificabile; conteggi riconciliati. L'assenza di supporto è un risultato dell'inventario, non errore da nascondere.

### T2 — Baseline misurata e parità dell'estrazione

**Owner:** A, con D per il controllo numerico. **Dipendenza:** T1.

- [x] Selezionare un campione UV/VIS coerente con T0, limitato ai ruoli non-final fissati in T1. Usare `config/baseline-development.json`, non l'inventario completo che include la riserva. Documentare chiavi evento disponibili e universo inclusivo delle run, compresi strati esposti con zero eventi. Non concatenare ricostruiti sovrapposti.
- [x] Eseguire `baseline` e ricontare indipendentemente eventi con triplette misurate complete e con sola coppia POL valida. Separare BREM mancante da difettoso. I vecchi +289 sono contesto storico, non valore atteso del nuovo cohort.
- [x] Sulle run già complete verificare identità degli eventi, delle esposizioni e dei risultati fra le due policy, entro tolleranza numerica dichiarata prima del confronto.
- [x] Riprodurre almeno un controllo UV e uno VIS direttamente con `extract_sample`, con gli stessi input del wrapper: 12 bin φ, `best_binning=False`, `pair_sum`, entrambi gli estimatori, nessuna ulteriore selezione candle. Confrontare punti, errori, fallback e convenzioni finite-bin.
- [x] Confrontare quel contratto con il target di T0. Se differisce, mantenere il pilot esplicitamente diagnostico. Per qualificare il target effettivo, assegnare al proprietario D un'estensione minima del wrapper che riusi le opzioni del motore e le congeli; non cambiare estimatori o default di produzione. Definire e testare il contratto concreto prima di tale estensione.
- [x] Pubblicare cutflow e ΔΣ prima/dopo per periodo e proiezione; mantenere punti non stimabili. Uno spostamento tra campioni differenti non è bias ML né significatività indipendente.

**Output:** prodotti nativi in `baseline/`, `baseline/recount.json`, `baseline/extraction-parity.json`, `baseline/report.md`. **Chiusura:** recupero senza ML misurato sul cohort dichiarato e riferimento di estrazione riproducibile.

### T3 — Assi indipendenti e sola rappresentazione energetica

**Owner:** B. **Dipendenza:** T1; per ΔΣ usa T2.

- [x] Riutilizzare prodotti stage 06 con fit `calibration/runN_STATE_fit` e QA legata agli stessi h80/manifest. Il loader richiede copertura indipendente completa e fit pol4 monotono; nessuna assegnazione sintetica di strip.
- [x] Quando mancano, stabilire se gli h80 inclusivi permettono la calibrazione con il produttore mantenuto. Dichiarare raw flux, risorse e output diagnostico nuovi: la CLI stage 06 richiede anche il flusso raw. Il fit dell'asse deve restare indipendente dai contenuti dello spettro nascosto.
- [x] Se la QA continua a fallire, documentare causa, strip e dominio interessati. Conservare run non ammissibile; un diverso contratto per copertura parziale richiederebbe una decisione scientifica distinta, fuori da questo piano.
- [x] Sul solo sviluppo confrontare una famiglia piccola e dichiarata di griglie energetiche. Partire dalla storica 128-bin 0,5–2,0 GeV soltanto se compatibile con supporto effettivo; valutare risoluzione e frontiere dei bin scientifici senza imporre quella griglia come definitiva.
- [x] Verificare conservazione dell'integrale, contabilizzazione delle code/flow, positività, intersezione del supporto dei donatori e identità delle strip. Usare gli stessi eventi/strati per ogni confronto appaiato.
- [x] Separare tre passaggi: esposizione originale; roundtrip energetico con asse originale, solo come controllo valutativo; roundtrip con asse indipendente. Misurare separatamente rebinning e cambio dell'asse per ratio/likelihood.
- [ ] Registrare errore di rappresentazione e sua incertezza. Se supera il budget proposto sullo sviluppo, affinare griglia entro la ricerca dichiarata o sospendere il dominio; non attribuirlo a Extra Trees.

**Output:** `axes/report.md`, identità del prodotto ROOT+QA riusato o appena generato, `representation/grid-candidates.json`, `representation/transfer-audit.json`, `representation/report.md`. **Chiusura:** ogni dominio dispone di asse valido e prova della rappresentazione, oppure motivo esplicito di esclusione. Non avviare verifica finale con dominio non coperto.

### T4 — Partizioni, normalizzazione, benchmark e Extra Trees ibrido

**Owner:** C. **Dipendenza:** T1; griglia definitiva da T3.

- [x] Validare le assegnazioni `train`, `calibration`, `development`, `final` già fissate in T1 e completare storia d'uso degli studi precedenti. Non spostare la riserva in base a risultati T2/T3. Run già esaminate per sviluppo del recupero non possono essere rinominate final; in assenza di riserva idonea dichiarare limite e proseguire solo sviluppo.
- [ ] Definire maschere realistiche per POL1, POL2, entrambi e BREM separato: singole lacune, sequenze, bordi e distanze presenti nell'inventario. Donatori del solo training; nascondere tutti gli stati della run al training quando si maschera un suo stato.
- [x] Verificare per periodo/stato la stabilità del rapporto flusso/conteggio h80 e i cambi di trigger, prescale, tempo morto o acquisizione. Se evidenza manca, `normalization_domains` rimane non qualificato. Non inventare periodi aggregati per aumentare supporto.
- [x] Misurare CPU allocate e libere, GPU effettivamente utilizzabili, RAM, spazio e carichi concorrenti. Eseguire un benchmark breve su train/calibration autorizzati, con costo del tuning, repliche ed estrazione, RSS e throughput.
- [x] Preferire parallelismo fra configurazioni indipendenti con output distinti e fit seriali esistenti, mantenendo condivisi split e semi. Se serve parallelismo interno, estendere soltanto il proprietario esistente dopo prova numerica; consultare Context7 per API specifiche di libreria. La disponibilità di una GPU non implica supporto GPU di Extra Trees.
- [x] Congelare numero di processi/thread, memoria e durata previste. Imporre `processi × thread_per_processo` entro CPU allocate e budget aggregato di RAM; evitare parallelismo annidato. Non ereditare limiti storici di farm o modificare campagne attive.
- [x] Eseguire tuning interno al training sulla griglia Extra Trees già mantenuta, senza introdurre nuovi modelli. Verificare `F_ibrido = I_lineare × forma_non_negativa_normalizzata`: integrale dalla interpolazione normalizzata agli h80; forma da Extra Trees. Predizione non finita o nulla è fallimento.
- [x] Controllare feature `3K+3`, donatori, gap, supporto e riproducibilità seriale/parallela. Mutare la truth nascosta in una prova di regressione: predizioni e donatori devono rimanere invariati.

**Output:** partizioni/maschere e registro storia d'uso; `resources/benchmark.json`, `resources/execution.json`, `development/training-pilot.json` con fit e audit prodotti dalle funzioni esistenti. La configurazione completa `config/development-01.json` e gli output nativi della CLI saranno completati in T5, quando regole e limiti di sviluppo sono espliciti. **Chiusura:** configurazione riproducibile, normalizzazione motivata per ogni dominio e nessuna contaminazione fra ruoli. Benchmark non equivale ad autorizzazione di job lunghi.

### T5 — Incertezze e confronto A/B/C/D sullo sviluppo

**Owner:** C per modello/repliche; D per osservabili. **Dipendenze:** T2–T4. Coordinatore solo esecutore della CLI che scrive i prodotti condivisi del tentativo.

| Scenario | Campione ed esposizioni | Interpretazione |
|---|---|---|
| A | Coppie POL misurate; run con POL mascherati escluse | Baseline senza recupero ML |
| B | A più sole run accettate; stati mascherati stimati | Recupero candidato |
| C | Esattamente campione B, flussi noti misurati | Riferimento appaiato |
| D | Esattamente campione B, flussi noti trasferiti/raccordati senza ML | Sola rappresentazione |

- [x] Calibrare residui di log-integrale e forma normalizzata usando solo ruolo `calibration`. Conservare separatamente bootstrap modello/donatori e residui totali calibrati; non sommarli due volte.
- [ ] Ricampionare run/blocchi preservando dipendenze fra stati, bin, target e donatori condivisi. Recupero congiunto POL1/POL2 richiede supporto congiunto degli errori; non moltiplicare due qualificazioni marginali indipendenti.
- [ ] Misurare copertura marginale 68%/95% dei bin, integrale e diagnostiche di forma con intervalli a gruppi. Distinguere tutti i target mascherati da cohort effettivamente accettato. Numero di bin non è numero di run indipendenti; banda marginale non è simultanea.
- [x] Congelare universo dei punti per periodo/estimatore/coppia/bin energia/bin massa prima della selezione delle regole. Conservare punti persi, fallback ratio e repliche fallite, con motivazione.
- [ ] Prima del primo `develop`, preparare configurazioni complete con lista limitata di regole, limiti provvisori di sviluppo, obiettivo e arresto motivati dal budget scientifico e dai controlli train/calibration. La CLI richiede già `rule` e `limits`; non ometterli né usare numeri permissivi per ottenere un PASS. Le evidenze sistematiche ancora mancanti devono restare dichiarate.
- [ ] Eseguire `develop` per una lista delimitata di configurazioni, ciascuna in output nuovo. Sincronizzare repliche Poisson degli eventi e repliche del flusso fra scenari. BREM-only deve lasciare campione POL di A invariato; run rifiutate non entrano negli oracle C/D.
- [ ] Riportare B−C (effetto totale), D−C (rappresentazione), B−D (modello) con incertezze appaiate. Confrontare B/A per beneficio e precisione congiunta, mantenendo correlazione degli eventi condivisi.
- [x] Registrare flusso misurato, sua calibrazione, polarizzazione e altre sistematiche pertinenti, incluse correlazioni e overlap. Riutilizzare come inventario il [contratto diagnostico post-BDT](../../results_test/post-bdt-physics-20261201/inventory/input-readiness.csv), senza trasferirne automaticamente la qualificazione. Varianze marginali non certificano covarianze congiunte.
- [ ] Proporre soglie numeriche e regola scelta, motivandole con budget di errore di Σ, precisione dei controlli, statistica disponibile e costo. Valutare regole sullo sviluppo senza final; nessuna selezione basata sull'accordo con Ajaka o sul valore desiderato di Σ.

**Output:** prodotti nativi per tentativo `report.json`, `study.json`, `uncertainty.json`, `calibration.json`, `all_mask_coverage.json`, `development_config.json`; sintesi `closure/development-report.md` e `uncertainty/completeness.csv`. **Chiusura:** scelta motivata oppure nessuna regola ammissibile. Lacune di sistematiche producono `insufficient_evidence`, mai `qualified` assegnato manualmente.

### T6 — Protocollo concreto, revisione e singola verifica finale

**Owner:** coordinatore con revisore indipendente. **Dipendenza:** T5 e prerequisiti del dominio.

- [ ] Preparare configurazione completa con identità degli input e parametri effettivamente sviluppati. Usare `development_config.json` come provenienza; non rilegare parametri a input diversi.
- [ ] Completare tutti i campi del §6, inclusi soglie, numero di repliche, supporto minimo e universo dei punti. Stimare precisione della copertura e dello spostamento usando gruppi indipendenti; una semplice formula binomiale sui bin non basta.
- [ ] Congelare anche i domini da qualificare: non eliminarne uno dopo aver visto il final per trasformare un fallimento globale in un successo. Eventuali protocolli distinti per dominio devono essere dichiarati prima della verifica e rispettare storia d'uso e dipendenze.
- [ ] Far riesaminare inventario, normalizzazione, assi, storia del final, metriche, incertezze e limiti. Verificare anche la corrispondenza tra contratto di estrazione, hash del codice e report di sviluppo.
- [ ] Presentare protocollo concreto al responsabile scientifico prima del congelamento finale, come richiesto dal [design, sezione 12](2026-11-10-flux-recovery-design.md#12-limiti-e-decisioni-prima-della-campagna). L'approvazione richiesta riguarda soglie e dominio, non ripete autorizzazioni già ottenute per la stessa configurazione. Prima completare tutto il lavoro preparatorio indipendente.
- [ ] Eseguire `freeze` su percorso nuovo. Registrare SHA del protocollo, dei contratti aggiuntivi, sorgenti e ambiente in un indice immutabile della consegna. Prima di ogni comando finale verificarli; un mutamento invalida il riuso e richiede nuova decisione, non aggiornamento degli hash storici.
- [ ] Prima di `verify`, provare comandi/runtime su fixture o sviluppo, controllare input, spazio e output libero. Non utilizzare `verify` come smoke test: consuma `.final-attempt.json` prima del calcolo, anche in caso di errore.
- [ ] Eseguire una sola verifica del protocollo. Conservare ricevuta del tentativo, report e `.final-result.json`; controllare identità e SHA con le funzioni esistenti.
- [ ] Interpretare lo stato nativo: `qualified`, `failed`, `insufficient_evidence`, `no_recovery`. Un fallimento o esito insufficiente resta tale. Non cancellare ricevute per riprovare; modifiche dopo il final trasformano quel campione in sviluppo e richiedono un'altra riserva dichiarata.

**Output:** `config/approved-protocol.json`, `protocol/protocol.json`, ricevute native, `verification/report.json`, `review/protocol-review.md`. **Chiusura:** verdetto riproducibile sul dominio congelato. Se mancano riserva, evidenze o decisioni numeriche, consegnare protocollo proposto e prerequisiti mancanti senza consumare final.

### T7 — Applicazione sperimentale alle assenze reali

**Owner:** D con coordinatore. **Dipendenza:** T6 `qualified`; eventuali autorizzazioni di esecuzione già in vigore.

- [ ] Eseguire `apply` con protocollo e report verificato esatti. Limitare applicazione ai domini qualificati e alle vere assenze; proteggere misure valide e difettose già presenti.
- [ ] Controllare ogni decisione run/stato, donatori, supporto, asse, integrale, incertezza e coppia POL completa. Un istogramma stimato non equivale automaticamente a run ammessa.
- [ ] Ricontare eventi aggiuntivi unici dopo tagli e accettazione delle strip. Separare guadagno POL-only di T2, guadagno ML e controllo BREM.
- [ ] Confrontare A/B reali con incertezze correlate e stessi tagli/convenzioni. Non esiste oracle C per flussi davvero mancanti: confronto misura beneficio e stabilità, non bias noto.
- [ ] Conservare `production_adopted=false`; prodotti separati, baseline misurata sempre riproducibile. Nessuna copia sopra il flusso calibrato originale o attivazione del recupero nel workflow.

**Output:** prodotti nativi `application/energy_candidates.json`, `uncertainty.json`, `calibration.json`, `report.json`; sintesi leggibile e grafici mirati. **Chiusura:** guadagno e limiti dichiarati per dominio. Uso in produzione è decisione successiva esplicita, non parte automatica di questo task.

### T8 — Revisione indipendente, consegna e pulizia

**Owner:** revisore, poi coordinatore. **Dipendenza:** anche un arresto motivato prima di T7 è revisionabile.

- [x] Verificare indipendentemente identità, conteggi, donatori, partizioni, conservazione integrali, assi/strip, significato degli scenari, denominatori, covarianze e corrispondenza tra claim e dominio realmente testato.
- [x] Se codice è cambiato, rieseguire confini interessati e integrazione pertinente come in §7; conservare log e exit code. Non sommare conteggi di suite sovrapposte come verifiche indipendenti.
- [x] Scrivere `report.md`: cosa è misurato, cosa stimato, recupero senza ML/ML, dominio qualificato, esiti negativi/insufficienti, prerequisiti rimanenti e comandi di riproduzione.
- [x] Aggiornare solo tramite integratore [wiki/status.md](../../wiki/status.md) e [wiki/flux-energy-recovery.md](../../wiki/flux-energy-recovery.md), distinguendo risultato datato, policy attiva e limiti. Non riscrivere la storia del pilot.
- [x] Conservare evidenze necessarie: configurazioni, hash, ricevute, log, decisioni, repliche richieste per audit e grafici selezionati; motivare ritenzione in `handoff.md`. Non eliminare dati necessari all'audit finale o allo stato congelato.
- [x] Prima della pulizia verificare assenza di job utilizzatori e sorgenti non preservati. Rimuovere solo fixture, cache, build/runtime e worktree temporanei della campagna che non servono più; preservare fonti, cambi non integrati e prodotti scientifici. Prunare registrazioni obsolete solo dopo verifica.
- [x] Revisionare diff finale. Commit, integrazione o pubblicazione soltanto all'integratore designato. A completamento, consolidare lavoro aperto nella wiki e ritirare il piano operativo secondo policy repository.

**Chiusura complessiva:** rapporto riproducibile e ambito chiaro, anche se il risultato è «nessun recupero qualificato». Il successo non richiede ottenere per forza più eventi.

## 6. Contratto della configurazione e decisioni numeriche

I nomi sotto corrispondono alla configurazione esistente; non sono una nuova API. Nel piano non viene fornito un JSON fittizio con percorsi o soglie inventati.

| Campi | Contenuto e task che lo fissa |
|---|---|
| `inputs.manifest`, `run_quality`, `calibrated_flux`, `h80`, `reco` | Percorsi effettivi autenticati; T1. `reco` vuoto solo per inventario senza conteggi selezionati; h80 resta richiesto dalla CLI |
| `inputs.counts_cache` | Facoltativo, identità esatta degli h80; T1 |
| `inputs.axes_product`, `axes_provenance` | Coppia autenticata obbligatoria per esposizioni recuperate; T3 |
| `cohort_runs`, `energy_edges`, `input_sha256` | Coorte distinta di run P, griglia valida e snapshot assoluto; T1/T3 |
| `assignments`, `masks`, `history` | Ruoli e riserva fissati in T1, maschere realistiche e audit della storia in T4; mai riassegnare il final dopo risultati di sviluppo |
| `seed`, `replicas`, `coverage_resamples`, `min_groups` | Valori espliciti dimensionati su precisione/costo; T4–T6 |
| `parameters` | Lista di gruppi e parametri dai fit sviluppati; nessun retuning del final; T4/T5 |
| `normalization_domains` | Periodo/stato, qualificazione ed evidenza indipendente; T4 |
| `rule` | `max_gap`, `min_count`, `min_replicas`, `min_groups`, `max_relative_integral_std`, `min_valid_replica_fraction`; T5 |
| `selection` | `candidate_rules` delimitate, `objective`, `stopping_rule`, `development_reports` con path assoluto e SHA256; T5/T6 |
| `limits` | `max_abs_shift_stat`, `max_representation_shift_stat`, `max_model_shift_stat`, `max_shift_std_stat`, `max_combined_precision_ratio`, `max_missing_fraction`, `min_complete_replicas`, `min_coverage_groups`, `min_coverage68`, `min_coverage95`, `max_coverage_interval_width`; T5/T6 |
| `point_universe` | Chiavi uniche `[period, estimator, pair, energy_bin, mass_bin]`, compresi punti che possono fallire; T5 |
| `systematics` | `scope`, `status`, `evidence` con componenti/correlazioni e limiti effettivi; T5 |

Le vecchie soglie 0,05/0,10/0,30 σ_stat non sono automaticamente approvate. T5 deve produrre valori motivati, non lasciare placeholder da riempire dopo il final. La selezione delle regole sullo sviluppo non sostituisce la verifica separata. Il flag `systematics.status='qualified'` deve rimandare a evidenza compatibile: impostarlo per sbloccare `apply` invaliderebbe il risultato.

## 7. Verifiche software e integrazione

Il lavoro è principalmente scientifico, non una nuova implementazione. Se il comportamento esiste e passa, non modificarlo. Per un difetto: riprodurlo, aggiungere regressione minima nel proprietario, osservare FAIL, correggere, osservare PASS, poi verificare il confine interessato. Non servono nuovi test per la sola scrittura dei report.

| Confine | Test mantenuti da riusare |
|---|---|
| Inventario, supporto e trasferimento | [test_energy_inventory.py](../../07_flux_studies/tests/test_energy_inventory.py), [test_energy_campaign.py](../../07_flux_studies/tests/test_energy_campaign.py), [test_recovery_budget.py](../../07_flux_studies/tests/test_recovery_budget.py) |
| Indipendenza assi e overlay | [test_energy_exposures.py](../../08_observable_extraction/tests/test_energy_exposures.py), [test_strip_energy_flux.py](../../06_calibration/tests/test_strip_energy_flux.py), [test_build_strip_energy_flux.py](../../06_calibration/tests/test_build_strip_energy_flux.py) |
| Tuning, leakage, ruoli, incertezze | [test_energy_validation.py](../../07_flux_studies/tests/test_energy_validation.py), [test_neighbor_models.py](../../07_flux_studies/tests/test_neighbor_models.py) |
| Scenari e propagazione | [test_energy_closure.py](../../07_flux_studies/tests/test_energy_closure.py), [test_energy_campaign_integration.py](../../07_flux_studies/tests/test_energy_campaign_integration.py) |
| Qualificazione e ricevute | [test_energy_protocol.py](../../07_flux_studies/tests/test_energy_protocol.py) |
| Contratto di estrazione | [test_binning.py](../../08_observable_extraction/tests/test_binning.py), [test_energy_audit_policy.py](../../08_observable_extraction/tests/test_energy_audit_policy.py), replay diretto del motore in T2 |

La parità di scenari è esercitata da `test_synchronized_replicas_zero_paired_shift_and_retain_missing_points`; il final monouso da `test_protocol_is_immutable_authenticated_and_final_attempt_single_use`; il recupero POL congiunto da `test_joint_polarized_recovery_requires_supported_cross_state_errors`. Questi test non certificano copertura fisica sui dati.

Eseguire prima suite del task. In caso di modifiche all'adattatore o al protocollo, aggiungere integrazione stage 07→08 installata nell'ambiente dichiarato; fixture monkeypatched non bastano a dimostrare disponibilità reale di PyROOT, modelli o input. Se si toccano produttore di calibrazione o policy condivise, eseguire anche tutte le suite stage 06/07/08 interessate. Il workflow deve continuare a lasciare il recupero stimato disattivato.

Registrare comando, versione, sorgenti, exit code e log. Usare destinazioni distinte per worker e prova; esempio, dopo T0:

```sh
"$FLUX_PYTHON" -m pytest \
  07_flux_studies/tests/test_energy_inventory.py \
  07_flux_studies/tests/test_energy_campaign.py \
  --basetemp "$FLUX_CAMPAIGN/runtime/pytest-t1-01" \
  -o cache_dir="$FLUX_CAMPAIGN/runtime/pytest-cache-t1-01" \
  > "$FLUX_CAMPAIGN/logs/tests-t1-01.log" 2>&1
```

Controllare exit code prima di dichiarare PASS. Nuovo percorso per una ripetizione necessaria; non distruggere log precedenti. T8 elimina fixture e cache dopo aver conservato l'evidenza utile.

## 8. Comandi per il coordinatore

I comandi seguenti documentano la CLI del progetto, non un lancio da eseguire durante la pianificazione. `FLUX_PYTHON` deve essere il percorso assoluto dell'interprete verificato in T0; `FLUX_CAMPAIGN` la radice assoluta nuova scelta in T0. Partire dalla root del checkout. Ogni output nativo deve essere inesistente prima del comando.

```sh
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$FLUX_CAMPAIGN/runtime/tmp"
export MPLCONFIGDIR="$FLUX_CAMPAIGN/runtime/matplotlib"
mkdir -p "$TMPDIR" "$MPLCONFIGDIR" "$FLUX_CAMPAIGN/logs"

"$FLUX_PYTHON" -m flux_studies.energy_campaign inventory \
  --config "$FLUX_CAMPAIGN/config/inventory.json" \
  --output "$FLUX_CAMPAIGN/inventory"

"$FLUX_PYTHON" -m flux_studies.energy_campaign baseline \
  --config "$FLUX_CAMPAIGN/config/baseline-development.json" \
  --output "$FLUX_CAMPAIGN/baseline"

"$FLUX_PYTHON" -m flux_studies.energy_campaign develop \
  --config "$FLUX_CAMPAIGN/config/development-01.json" \
  --output "$FLUX_CAMPAIGN/development/attempt-01"
```

Eseguire i comandi uno alla volta dopo il task precedente, con log ed exit code distinti. Se un worker deve scrivere note prima della CLI, collocarle nella propria area preparatoria e non creare anticipatamente la directory di output esclusiva.

Solo dopo il completamento delle verifiche preliminari di T6:

```sh
"$FLUX_PYTHON" -m flux_studies.energy_campaign freeze \
  --config "$FLUX_CAMPAIGN/config/approved-protocol.json" \
  --output "$FLUX_CAMPAIGN/protocol/protocol.json"

"$FLUX_PYTHON" -m flux_studies.energy_campaign verify \
  --protocol "$FLUX_CAMPAIGN/protocol/protocol.json" \
  --output "$FLUX_CAMPAIGN/verification"
```

Non concatenare automaticamente `apply` a `verify`: il processo può terminare correttamente producendo una qualificazione negativa o insufficiente. Leggere report e ricevute. Solo dopo `qualified` e review del dominio:

```sh
"$FLUX_PYTHON" -m flux_studies.energy_campaign apply \
  --protocol "$FLUX_CAMPAIGN/protocol/protocol.json" \
  --verification "$FLUX_CAMPAIGN/verification/report.json" \
  --output "$FLUX_CAMPAIGN/application"
```

## 9. Consegna attesa al responsabile

Il rapporto finale deve permettere di rispondere senza leggere i log grezzi:

1. Quante run/eventi recuperiamo con soli flussi POL misurati?
2. Quante ulteriori run/eventi richiedono ML, quante sono ammesse e perché le altre no?
3. Quali assenze sono invece problemi di raw, calibrazione, QA o disponibilità degli input?
4. Quanto spostamento di Σ viene da griglia/asse e quanto dal modello, con quali incertezze?
5. Quali domini superano verifica separata e quali restano insufficienti o falliscono?
6. Quali ricostruzione, binning, selezione, sorgenti e risorse sostengono esattamente il risultato?
7. Quali prodotti permettono riproduzione e ritorno alla baseline misurata, senza adozione implicita?

La prima consegna utile è T0–T3: inventario corrente, recupero senza ML e fattibilità degli assi. Quella evidenza decide dove investire nel training; un periodo privo di calibrazione indipendente non si sblocca aumentando il numero di alberi.
