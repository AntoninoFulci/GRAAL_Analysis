# Geant4: piano per efficienze e sezioni d'urto

> **Per l'esecuzione:** usare `superpowers:executing-plans`, con verifiche a ogni confine. Questo documento prepara il lavoro richiesto; non avvia una campagna estesa né promuove risultati diagnostici a misure fisiche.

**Obiettivo:** ottenere efficienze, migrazioni e normalizzazione verificabili per misurare γp → pηπ⁰, mantenendo distinti UV, VIS e periodi di acquisizione.

**Architettura:** riusare generatore, ledger completo, trasporto Geant4, risposta, preanalisi e ricostruzione esistenti. Separare risposta del rivelatore, selezione, luminosità ed estrazione del segnale; collegarli tramite origini e manifest immutabili.

**Tecnologie:** Geant4 11.4.3/ROOT, C++ e Python già installati su trima; nessuna nuova dipendenza prevista prima di identificarne una necessità concreta.

**Specifica e stato iniziale:** richiesta del responsabile del 1 dicembre 2026; [audit operativo](../../results_test/efficiency_xsec_readiness_20261201/rapporto.md), [requisiti scientifici](../../wiki/geant4-validation.md), [stato corrente](../../wiki/status.md).

## Perimetro e stato al 2 dicembre

Su delega del responsabile, la priorità è **σ(Eγ) del canale pηπ⁰ su idrogeno**, inizialmente 1998 UV e 1999 VIS separati, seguita dalle distribuzioni differenziali. Il deuterio richiede un generatore nucleare dichiarato e non rientra in questa prima fase. Si procede con pilot di efficienza, qualificazione della normalizzazione, σ totale e poi differenziali.

La fase software è chiusa: [snapshot corrente e rapporto](../../results_test/geant4-current-chain-20261202/report.md), contorni PID JSON, replay fino al default Stage2 e confronto con χ² a gate identici. Il riferimento V14 unit resta quello motivato dai [controlli del 23 novembre](../../results_test/orsay-asimmetrie-20261123/calibrazione/rapporto.md). Il runtime dedicato preserva checkout e campagne preesistenti.

L'[inventario anticipato della luminosità](../../results_test/geant4-current-chain-20261202/luminosity-readiness.md) identifica prove disponibili e fattori ancora non qualificati. Prima del lancio esteso servono domini qualificabili, precisione/statistica dimensionate sul contributo all'osservabile e condizioni di arresto. Per il solo dimensionamento preliminare adottare 2% relativo di errore MC sull'efficienza nei bin energetici nominali popolati; aggiornare le quote dopo le mappe cinematiche. Non è un budget sistematico né una precisione fisica già dimostrata.

Se esistono regioni senza accettanza, definire il dominio fiduciale misurabile e dichiarare separatamente ogni estrapolazione alla sezione totale. Nessuna divisione per efficienza recupera supporto nullo.

## Vincoli globali

- Preservare input, trasporti, snapshot, manifest, bundle e risultati storici. Ogni replay usa una nuova radice e registra hash, configurazione, seed e identità del binario.
- Non interrompere training PID attivo e non modificare campagne congelate. Rilevare risorse e processi nuovamente prima di un futuro lancio; allocare processi/thread/memoria in modo efficiente, dopo un pilot rappresentativo.
- Conservare tagli per periodo, ordine delle 26 feature, convenzioni di flusso/esposizione, binning e divisori dei bin finiti. Nuova ricostruzione: schema 2 / `pairing_missing_mass`. Stage 09 resta inattivo.
- Campioni usati per sviluppo, selezione di modelli o tuning non diventano test indipendenti cambiando seed elettronico, nome o directory.
- Gli output diagnostici vanno in `results_test/<campagna>/`; produzione qualificata in `results/`, prodotti riusabili in `results/_cache/`. Bytecode disabilitato; TMPDIR, MPLCONFIGDIR e cache test confinati. Rimuovere derivati riproducibili dopo conservazione delle prove necessarie.

## Fase 0 — Chiudere audit e congelare una catena eseguibile

**Responsabilità:** [launcher forward](../../03_mc_simulation/geant4/forward.py), [digitalizzazione](../../03_mc_simulation/geant4/src/ForwardDigitization.hh), [eseguibile forward](../../03_mc_simulation/geant4/src/forward.cc), [controller risposta](../../03_mc_simulation/geant4/response_controller.py).

- [x] Distribuzione H13/H14 su trima registrata: tre sorgenti, binario verificato, hash prima/dopo, modalità storica e limiti del replay breve. [Ricevuta](../../results_test/efficiency_xsec_readiness_20261201/runtime-receipt.json); 239 test passati e uno saltato nell'ambiente diagnostico. Il blocco da archivio assente è stato successivamente eliminato con il [bundle JSON](../../wiki/geant4-response-data.md).
- [x] Definire un unico snapshot candidato: 312 file autenticati, riferimenti moderni e bundle Geant4 Stage1/Stage2 approvati. Installato su trima in `/data/graal/runtime/geant4-current-chain-20261202`; candidato e installazione coincidono per ogni foglia ROOT h80/h85/Stage2. Checkout remoto, snapshot di produzione e working tree locale non sono intercambiabili.
- [x] Eliminare dipendenza runtime dall’archivio per risposta Geant4 e bridge h70: [bundle JSON versionato](../../wiki/geant4-response-data.md), identità documentarie, writer ROOT invariati e migrazione esplicita delle configurazioni centrali. Bundle e binari compatibili sono inclusi o fissati nel nuovo runtime; la preanalisi PID è chiusa sotto. [Verifica della migrazione](../../results_test/geant4-modern-response-20261201/report.md).
- [x] Riallineare i limiti NEW_PLAN/cilindri e il consumo centrale collegato. Il 2 dicembre sono installati cinque sorgenti e tre adattatori compatibili, con backup e hash. Verifiche: 257 test nativi, 15 test kernel/oracolo; replay appaiato UV5k con digit e draw identici, 947 righe h70 precedenti identiche e 203 origini recuperate. [Prove e limiti](../../results_test/geant4-tracking-alignment-20261202/report.md). Usare insieme NEW_PLAN/cilindri/centrale del nuovo runtime; il vecchio centrale non accetta i nuovi esiti cilindrici 100/200.
- [x] Integrare compatibilità acquisizione VIS/risposta di riferimento, provenienza e V14 unit MC1321. Sette sorgenti e nuovo adattatore forward installati con backup/hash, guardia dell'identità nativa e revisione indipendente. Acquisizione VIS1964 e risposta1321 restano distinte. [Port e verifiche](../../results_test/geant4-forward-alignment-20261202/report.md).
- [x] Verificare e trasferire allineamento nominale MC e inizializzazioni RUSSWALL/WALL. Replay UV5k: forward non disponibile 3.848→0; VIS1k: 750→0. Nessun fallback shower indefinito utilizzato in questi due campioni; guardie del fallback coperte dai test. Sono chiuse le cause tecniche osservate nel [precedente replay](../../results_test/geant4-tracking-alignment-20261202/forward-limit-reasons.json), non qualificata tutta la risposta fisica.
- [x] Ripetere campioni piccoli fino a trigger, h70, h80, h85 e ricostruzione finale del benchmark congelato. UV5k: h70 1.150→4.995, h85 217→1.133, finale BDT 171→740; VIS1k: h70 250→994, h85 110→271, finale BDT 94→220. Identificativi, 26 feature, score e selezioni appaiate verificati. [Prove complete](../../results_test/geant4-forward-alignment-20261202/comparison.json). Conte finali nelle finestre nominali; test VIS eseguito nel dominio dichiarato dal modello 0,93–1,10 GeV e ristretto in audit a 0,9313–1,10 GeV.
- [x] Convertire i quattro contorni PID MC e le identità documentarie nel [bundle JSON](../../data/mc_pid/etadeu_v1/); aggiornati [lettore PID](../../01_pre_analysis/LegacyForwardPid.h), [default ROOT](../../01_pre_analysis/PreAnalysis.C) e [launcher](../../scripts/run_preanalysis.py). Lookup300/binary32, precedenze e tagli invariati, oracoli Fortran e test senza archivio superati; nessun fallback PAW. Originali solo per conversione/test.
- [x] Congelare e rieseguire la selezione corrente: Stage1 UV/VIS dichiarati e default Stage2. UV5k/VIS1k: finale 739/220, stesse origini del controllo χ² con gate identici, sei/zero assegnazioni di fotoni finali cambiate. Fotoni persistiti, masse, χ², score e 26 feature verificati. Tracing completo: zero accessi Fortran. Questa prova software non qualifica fisicamente nuovi PID ML o risposta per periodo. [Audit](../../results_test/geant4-current-chain-20261202/audit.json).

**Uscita:** entrambe le catene terminano con identità complete; nessun mismatch di input, evento o provenienza; modalità storica riproducibile; politica della risposta dichiarata. Test software riusciti non equivalgono a calibrazione fisica.

## Fase 1 — Qualificare risposta e denominatore

**Responsabilità:** [ledger generato](../../03_mc_simulation/geant4/beam_ledger.py), [trigger](../../03_mc_simulation/geant4/trigger.py), [ponte h70](../../03_mc_simulation/geant4/h70.py), [condizioni target](../../wiki/target-vertex.md).

- [ ] Qualificare fisicamente risposta per periodo. La separazione software fra acquisizione, periodo del trasporto e risposta è verificata dal 2 dicembre; VIS usa ancora riferimento UV/1321: qualificarne trasferibilità oppure fornire risposta VIS pertinente.
- [ ] Verificare su controlli indipendenti risposta centrale/forward, soglie, trigger, tracking, maschere/canali inefficienti e dipendenze da energia, angolo e periodo. Dove mancano misure, riportare limite e sensibilità, non assegnare efficienza unitaria come fatto fisico.
- [x] Per il pilot UV5k/VIS1k, elenco completo delle origini e join fascio→ledger→h70→selezione, con hash del produttore e dei suoi output controllati prima del join. Tutte le 6.000 origini conservate nel denominatore: 5/6 perdite di trigger, zero indisponibilità e aborti in questi campioni. Estendere lo stesso contratto ai futuri campioni; conservare distinti eventi senza hit, rigettati, abortiti e indisponibili.
- [x] Per il pilot, definizione evento/candidato, inversa h70_entry e matching della selezione autenticati; scelta Stage2/χ² riprodotta con i proprietari mantenuti. La genealogia fisica e il matching di nuovi campioni restano da qualificare. Zero, assenza di risposta e fuori supporto non sono sinonimi.
- [ ] Verificare target per periodo: lunghezza attiva, posizione, materiale/densità, profilo del vertice e loro incertezze. La distribuzione osservata dei vertici non è automaticamente il fascio incidente deconvoluto.

**Uscita:** risposta compatibile nei domini necessari oppure restrizione esplicita a un dominio fiduciale; nessun evento perso dal denominatore; ogni indisponibilità quantificata separatamente.

## Fase 2 — Pilot delle efficienze e delle migrazioni

**Riuso:** [audit diagnostico esistente](../../03_mc_simulation/fluka/efficiency.py) contiene già join per origine, cutflow, somme dei pesi, intervalli e limiti per risposta mancante. Valutare il suo riuso per dati Geant4 prima di scrivere un secondo calcolatore. Le sue attuali ipotesi sono pesi unitari e bin energetici diagnostici; non estenderle silenziosamente.

- [x] Primo replay UV5k/VIS1k degli input disponibili come sviluppo tecnico, con H13/H14 corrette e nuova radice. Nessun nuovo trasporto. Il replay dell'intera raccolta da 1,5 milioni resta un lancio esteso da dimensionare separatamente.
- [x] Produrre frazioni cumulative e condizionate a ogni stadio: generato → trigger → h70 → h80 → h85 → dominio nominale → Stage1 → selezione finale. Pesi unitari, somme dei pesi e Wilson95% disponibili; 14,78% UV e 22% VIS sono frazioni diagnostiche, non efficienze fisiche qualificate.
- [ ] Costruire mappe in energia vera e variabili che influenzano l'accettanza: angoli, masse di sottosistemi/Dalitz, cinematica del protone e fotoni. Non assumere sufficiente una sola media per energia.
- [x] Conservare matrice energetica fra bin veri e ricostruiti, con perdite, underflow/overflow e indisponibilità espliciti. Somme per colonna e cutflow chiusi; colonne senza origini non hanno stime normalizzate. Le mappe multidimensionali restano aperte al punto precedente.
- [ ] Misurare dipendenza da modello di generazione e selezione BDT mediante variazioni predefinite, mantenendo campione di qualificazione indipendente da training/tuning.

Per un bin vero `b`, con pesi di generazione/proposta dichiarati:

`ε_b = Σ_i∈b w_i I_pass,i / Σ_i∈b w_i`

`R_rb = Σ_i∈b w_i I_pass,i I(reco_i∈r) / Σ_i∈b w_i`

Riportare `Σw`, `Σw²`, conteggi e correlazioni. I pesi di classe del training non sono pesi fisici; i prodotti attuali dichiarano pesi unitari senza normalizzazione a flusso, branching ratio o sezione d'urto. Gli eventi con risposta ignota richiedono limiti separati, non una classificazione arbitraria come inefficienza.

**Uscita:** cutflow e matrice verificabili, regioni non misurabili evidenti, prima stima del fabbisogno MC. Nessuna sezione d'urto estratta in questa fase.

## Fase 3 — Fissare statistica e produrre origini indipendenti

- [x] **Inventario prima di produrre:** esaminati catalogo run, target pubblicato, policy di flusso e recuperi correnti; [fonti e limiti](../../results_test/geant4-current-chain-20261202/luminosity-readiness.md). Nessuna luminosità assoluta ancora qualificata da queste fonti.
- [ ] Risolvere i fattori di normalizzazione identificati nell'inventario prima della campagna estesa. Non investire in periodi privi del necessario denominatore sperimentale.
- [ ] Congelare finestre energetiche UV/VIS e binning iniziale già approvato; motivare un eventuale cambiamento con risoluzione e migrazione, prima di osservare risultato finale.
- [ ] Tradurre precisione richiesta in numerosità per bin e per componente di fondo. Come stima iniziale non pesata, `δε/ε ≈ sqrt((1−ε)/(N_gen ε))`: con ε=5%, circa 47.500 origini per bin danno 2%, 190.000 danno 1%. Sono esempi di dimensionamento, non quote approvate né incertezze sistematiche.
- [ ] Eseguire pilot di throughput con CPU/GPU/RAM/carico correnti; scegliere parallelismo e limiti aggregati, registrare costo/evento e spazio. Non usare il tempo del solo trasporto per stimare l'intera catena.
- [ ] Generare coorti distinte per sviluppo, validazione di risposta e controllo finale; controllare sovrapposizioni di origini e utilizzi pregressi. Congelare semi, manifest e criteri di arresto.
- [ ] Verificare completezza e qualità prima di congelare ogni campione. Conservare solo input scientifici e prodotti indispensabili alla riproducibilità.

**Uscita:** statistica adeguata nei bin pubblicabili e coorte finale realmente indipendente. Le vecchie quote per training BDT non fissano automaticamente precisione dell'efficienza.

## Fase 4 — Qualificare luminosità e resa di segnale

**Responsabilità:** [calibrazione](../../wiki/06-calibration.md), [flussi](../../wiki/07-flux-studies.md), [caricatore esposizioni](../../08_observable_extraction/calibration/flux_v2.py), [estrazione osservabili](../../wiki/08-observable-extraction.md).

- [ ] Audit run/strip del flusso incidente, tagging efficiency, live time/dead time e prescale, indicando quali correzioni sono già applicate per evitare doppi fattori. Verificare unità, conversione strip→energia, covarianza e copertura.
- [ ] Stabilire eleggibilità run specifica per σ. La policy POL1/POL2 appaiata e BREM indipendente è dichiaratamente propria delle asimmetrie; non certifica la luminosità assoluta. Riesaminare il periodo `2001_uv` con flusso non qualificato, senza recuperi impliciti.
- [ ] Calcolare densità areale dei protoni e incertezza: per idrogeno `n_t = ρ L N_A / M_H`, con convenzioni atomiche/molecolari coerenti. Includere composizione, finestre/materiali passivi e contributi non bersaglio dove rilevanti.
- [ ] Definire `L_pb = Nγ,pb × n_t,p` per periodo `p` e bin energetico `b`, con unità inverse di area. Dichiarare esattamente quali correzioni di tagging/live time/prescale sono già incluse in `Nγ,pb`.
- [ ] Dichiarare branching ratio del canale osservato: η→γγ e π⁰→γγ, distinguendo generazione a decadimento forzato e BR già incluse nei pesi o nelle sezioni tabulate.
- [ ] Estrarre resa di segnale con fit o sottrazione verificata, componenti di fondo, leakage/misidentificazione e covarianze. Congelare range e modello; verificare distorsione di massa da PID/BDT.
- [ ] Per sommare stati polarizzati, verificare esposizioni, accettanza azimutale e polarizzazione: pesi V/H diversi non garantiscono cancellazione automatica della modulazione.

**Uscita:** luminosità assoluta e resa del segnale disponibili per ogni bin e periodo, con correlazioni e criteri di esclusione espliciti.

## Fase 5 — Closure, estrazione e validazione fisica

- [ ] Prima determinare quando correzione bin-per-bin è adeguata; se migrazioni e dipendenza interna al bin sono rilevanti, usare modello forward-folding con matrice di risposta.
- [ ] Modello di conteggio indicativo: `μ_pr = Σ_b L_pb BR R_prb σ_b + B_pr`. Definire precisamente media su energia, integrazione nei bin e pesi di risposta: la discretizzazione non deve nascondere variazioni intra-bin. Per sezioni differenziali applicare larghezze/Jacobiani una sola volta.
- [ ] Non utilizzare la normalizzazione esterna del generatore per vincolare circolarmente σ del segnale. Modelli esterni possono fornire proposta o variazioni di forma dichiarate.
- [ ] Closure con σ nota iniettata e forme alternative, fondi, esposizioni sbilanciate e migrazioni; campioni indipendenti per costruzione e verifica della risposta. Includere MC finito e controllo di bias/copertura, non solo valore centrale.
- [ ] Congelare criteri quantitativi di accettazione prima della prova finale: budget bias, precisione, copertura e soglia di supporto. Valori da concordare in base alla misura richiesta.
- [ ] Validare separatamente periodi, UV/VIS e regioni di sovrapposizione; confrontare controlli fisici e misure esterne con stesse convenzioni, senza calibrare il risultato per farlo coincidere.
- [ ] Produrre tabella σ con covarianza statistica e sistematica, response matrix, luminosità, rese, hash e configurazioni. Pubblicare solo bin qualificati; annotare eventuale estrapolazione fuori accettanza.

**Uscita:** misura riproducibile con budget d'incertezza e limiti dichiarati, distinta dai precedenti studi di asimmetria e dai benchmark di training.

## Criteri di revisione

1. Denominatore completo e identità univoche, senza riciclare coorti già ottimizzate come test indipendenti.
2. Risposta per periodo e trasferimento UV→VIS espliciti; correzione H13/H14 non spacciata per calibrazione globale.
3. Flusso, live time, target e BR inclusi una sola volta; policy asimmetrie non riutilizzata come certificato di σ.
4. Supporto nullo, risposta mancante, regioni fiduciali e migrazioni trattati senza inventare informazione.
5. MC finito, fondo, modello di generazione e selezione contribuiscono alle incertezze; closure verificata su origini indipendenti.
