# Piano per le incertezze sistematiche delle asimmetrie GRAAL

> Per i controlli eseguiti dopo la stesura vedi gli [appunti del 14 dicembre](../reference/research/2026-12-14-sistematiche.md) e lo [stato scientifico](../../wiki/status.md). I percorsi locali sono relativi alla radice del progetto e richiedono gli archivi delle campagne.

**Data:** 10 dicembre 2026. **Stato:** proposta operativa; nessuna campagna scientifica avviata. Trima spento per indicazione del proprietario, senza interrogazione remota. **Ambito:** γp → pηπ⁰, η/π⁰ → γγ, tre proiezioni pπ⁰, pη, ηπ⁰, UV e VIS. Nessuna modifica di nominali, tagli, modelli o risultati storici.

**Obiettivo:** ottenere, nei domini qualificati, Σ fisica con intervalli al 95%, covarianze tra punti e sorgenti, controllo del bias e copertura verificata. Dove gli input non identificano la misura, consegnare risultati condizionati o insiemi di valori compatibili, dichiarando le ipotesi. Un piano difendibile davanti ai referee deve consentire anche questo esito; non può garantire in anticipo una piccola incertezza finale.

**Architettura proposta:** mantenere proprietari Stage 01–08; estendere il nucleo di inferenza solo dove manca il modello congiunto. Riutilizzare diagnostiche già verificate, riconoscendone campione e target. Prima censimento e statistica condivisa; poi vincoli su fondo/risposta; infine propagazione e qualificazione. Il piano sviluppa il capitolo sistematiche della [roadmap post-BDT](2026-12-01-post-bdt-physics-validation.md), senza sostituirne le evidenze.

**Per chi eseguirà:** avanzare per pacchetti della sezione 9, con checklist e verifiche al relativo confine. L'esecuzione richiede un successivo mandato; questa consegna riguarda soltanto il piano. I workflow `superpowers:executing-plans` o, se scelto, `superpowers:subagent-driven-development` potranno guidare l'implementazione. Integrazione Git riservata all'integratore.

## Material Passport

- Origin Skill: academic-research-suite / experiment-agent; brainstorming; writing-plans.
- Origin Mode: plan, con censimento locale e confronto metodologico di fonti primarie.
- Origin Date: 2026-12-10.
- Verification Status: fonti e sorgenti ispezionati; revisione indipendente di applicabilità conclusa con due rilievi risolti; piano non eseguito; qualificazione fisica non acquisita.
- Version Label: asymmetry_systematics_plan_v1.
- Baseline del censimento: commit `fd2c6fe5e546c72178a39ecb047e4b53139e3fbe`; rapporti locali fino al 10 dicembre. Nessuna rilettura integrale dei grandi dataset né verifica dello stato corrente della farm.

## 1. Raccomandazione e alternative

**Raccomando un programma progressivo di inferenza con risposta e nuisance congiunti**, preceduto da controlli identificabili sugli input già disponibili. Il primo traguardo concreto è un budget condizionale riproducibile sul nominale corrente UV1998/VIS1999; il traguardo fisico finale rimane quello già fissato nei bin veri, esteso ai periodi ammissibili solo dopo verifica del trasferimento.

| Approccio | Vantaggio | Limite | Decisione proposta |
|---|---|---|---|
| Variare tagli e sommare gli spostamenti | Rapido; riusa molti strumenti | Mescola rumore statistico, cambi di popolazione, correzioni e veri nuisance; non risolve fondo/VH/risposta | Usarlo per stabilità, non come budget completo |
| Vincoli fisici + risposta + inferenza congiunta, per fasi | Coerente con target e lavori precedenti; espone correlazioni e lacune | Richiede qualificazione dei vincoli; alcuni bin possono rimanere non identificati | **Percorso consigliato** |
| Nuova analisi completa di ampiezze/PWA | Potenzialmente descrive dinamica multidimensionale | Nuovo obiettivo, forti scelte teoriche e costo; non necessario per iniziare le sistematiche | Fuori ambito; Stage 09 resta inattivo |

La priorità non è ridurre le barre. È distinguere **incertezza su una correzione fisica**, **bias dell'estimatore**, **instabilità di selezione** e **mancanza di identificazione**. L'attenuazione non nulla già osservata, soprattutto pη VIS, impedisce di trattare tutta la catena come una misura nominale corretta alla quale aggiungere pochi punti percentuali.

### 1.1 Vincoli già scelti: non riaprirli implicitamente

Fonte decisionale: contratto prospettico del 2 dicembre (locale `results_test/post-bdt-target-transfer-20261202/target/contract.md`).

| Oggetto | Contratto da preservare |
|---|---|
| Target | Media di Σ sulla popolazione fisica non polarizzata nel bin **vero**, non media sui selezionati |
| Osservabili | pπ⁰, pη, ηπ⁰; azimut `pair_sum`; POL1 verticale, POL2 orizzontale |
| Energia | UV: bordi 1.10, 1.20, 1.30, 1.40, 1.50 GeV; VIS: 0.9313, 1.10 GeV |
| Masse | Dieci bin per coppia: pπ⁰ 1.0–1.4, pη 1.4–1.8, ηπ⁰ 0.6–1.0 GeV |
| Selezione corrente | PID storico per periodo; Stage1 SpazioFasi+Geant4 congelato; Stage2; χ² < 10; finestra missing mass ±0.06 GeV |
| Soglie Stage1 lette localmente | UV 0.54678391959799; VIS 0.35964824120603017. In esecuzione usare file/hash autenticati, non valori trascritti |
| Schema | Ricostruzione schema 2 / `pairing_missing_mass`; 26 feature nell'ordine stabilito |
| Estimatore | Likelihood primaria; ratio controllo correlato |
| Ratio | Scelta 8/12/16 bin azimutali centrati su zero; divisori letterali 0.9003 / 0.9549 / 0.9745, una sola volta |
| Likelihood | Unbinned; nessun divisore finito; intervalli attuali ΔNLL=0.5 ancora condizionali, non intervalli finali al 95% |
| Esposizione | POL1/POL2 validi e accoppiati; BREM controllo opzionale indipendente; conservare run eleggibili a resa zero |
| Precisione | Budget **complessivo di bias residuo** bⱼ = min(0.05, 0.25·s_event,j), con s_event congelato sul nominale dichiarato |
| Copertura | Intervalli finali al 95% puntuale; limite inferiore monolaterale MC al 95% della copertura ≥0.93 |
| Esclusioni | Nessuna sezione d'urto, nuova PWA, riattivazione Stage09, adozione automatica PID ML/recupero flusso/complementary |

Fonti operative correnti: [configurazione](../../config/pipeline.yaml), [profili](../../00_common/physics/beam_profiles.py), [binning](../../08_observable_extraction/core/binning.py), [Stage2](../../wiki/stage2-pairing.md), [estrazione](../../wiki/08-observable-extraction.md).

**Precisazione sul budget:** bⱼ non è una deviazione standard, non è il tetto della sistematica totale e non va aggiunto in quadratura agli errori. Limita il bias rimasto dopo il trattamento degli effetti. Una sorgente fisica può avere incertezza maggiore di bⱼ ed essere trattata correttamente con intervalli più larghi. I limiti di sensibilità che assegnano l'intero bⱼ a una singola sorgente non possono essere spesi contemporaneamente da più sorgenti.

## 2. Censimento: cosa esiste, cosa dimostra, cosa manca

### 2.1 Evidenze già acquisite

Le cifre seguenti appartengono a campagne differenti. Sono riportate per evitare di rifare lavori conclusi o trasferire conclusioni a campioni incompatibili.

| Elemento | Evidenza disponibile | Limite e azione ancora necessaria |
|---|---|---|
| Null test integrato | Σ=0 prima/dopo BDT accettato nel controllo bilanciato di segnale puro; [storia della qualificazione](../../wiki/asimmetrie-closure-e-qualificazione.md) | Non qualifica fondo, differenze V/H o risposta a Σ non nulla. Non ripeterlo come prova principale |
| Risposta angolare/migrazioni | Forward folding e diagnosi disponibili; test differenziale precedente con residuo massimo 10.88% VIS; rapporto (locale `results_test/asymmetry-forward-folding-20261127/rapporto.md`) | Percentuale specifica del test, non sistematica da assegnare ai dati |
| MC finito | 6.800 repliche/27.200 fit riesaminati; bias relativo medio 0.34–0.62% in test empirico; copertura 2 PASS / 2 INCONCLUSIVE; rapporto (locale `results_test/asymmetry-production-qualification-20261128/rapporto.md`) | Popolazione empirica e protocollo storici; non copertura fisica futura |
| Trasferimento Stage2 | 5.000 origini UV + 1.000 VIS, 739/220 selezionate in entrambi i pairing, 48 matrici; rapporto (locale `results_test/post-bdt-target-transfer-20261202/report.md`) | Coorti di sviluppo; VIS con risposta UV1321. Nuove origini e risposta fisica per periodo ancora necessarie |
| Attenuazione residua | pη VIS ≈0.3153 con iniezione 0.5 anche nel sottoinsieme con pairing corretto secondo proxy; 264 controlli indipendenti; diagnosi (locale `results_test/post-bdt-final-acceptance-20261202/response/report.md`) | Non errore di segno individuato; non autorizza fattore universale né taglio pT post hoc |
| Confini software post-BDT | 322 test passati nel controllo del 2 dicembre; accettazione (locale `results_test/post-bdt-final-acceptance-20261202/report.md`) | Evidenza datata, non suite rieseguita oggi né certificazione fisica |
| Fondo dati | Controlli ampi completi UV1998/VIS1999; 21.515/4.817 sopravvissuti ampi, 330/124 in sideband duro; rapporto (locale `results_test/post-bdt-physics-20261201/background/report.md`) | Selezione storica Stage1+χ²; trasferimento alla selezione corrente da verificare |
| Modello congiunto di fondo | Due famiglie del continuo respinte sul controllo held-out, anche includendo MC finito; rapporto C1 (locale `results_test/post-bdt-constraints-20261201/background/report.md`) | Frazioni fitted non adottabili. Il limite f≥0.1592 dipende dallo spettro MC integrato; liberando lo spettro per energia il limite conservativo diventa [0,1] |
| Statistica degli stessi eventi | 512 repliche UV + 512 VIS, Poisson appaiata fra tre proiezioni e due estimatori; supporto 197/206 UV e 33/34 VIS; protocollo (locale `results_test/post-bdt-constraints-20261201/statistics/protocol.md`), risultati (locale `results_test/post-bdt-constraints-20261201/statistics/report.md`) | Baseline del 25 novembre Stage1+χ²; identità tecnica intra-file, non genealogia fisica globale. Ricalcolare sul nuovo nominale |
| Contatori flusso | 75.593 strati: 67.242 UV + 8.351 VIS; fattori primitivi e varianze; rapporto (locale `results_test/post-bdt-constraints-20261201/response/report.md`) | Correlazioni fra primitivi distinti, con eventi, calibrazioni e condizioni strumentali non tutte note |
| Calibrazione energia | 4.651/4.651 quartiche riprodotte e covarianze condizionali recuperate; rapporto (locale `results_test/post-bdt-calibration-20261202/report.md`) | Residui di regressione ≠ scala fisica energia/P; cross-fit non identificato |
| Recupero flusso | Consumer opzionale Stage06/08 verificato; +108 esposizioni e +27 eventi UV locali anche Stage2; C10 ricalcolato sul nominale corrente; consegna finale (locale `results_test/flux-completion-20261202/report.md`) | Non confondere con vecchi operatori Stage1. Blocchi 1442/1505 separati; totale fisico e adozione aperti |
| 2001 UV | Pilot legacy h80: quattro run, otto fit propri, 220 coppie diagnostiche; consegna (locale `results_test/flux-completion-20261202/period2001/report.md`) | Nessun guadagno Stage2 misurato; altre 133 run non qualificate. Non includere il periodo sulla base del solo pilot |
| Geant4 corrente | H13/H14, V14, tracking, riferimenti JSON e catena fino a Stage2 verificati; rapporto (locale `results_test/geant4-current-chain-20261202/report.md`) | Risposta per periodo/stato non qualificata; metadati segnalano calibrazioni/maschere mancanti, quenching assente e componenti cilindri idealizzate |
| Campioni aggiuntivi MC | Inventario fino a un milione di origini η2π⁰ e controlli esterni; audit (locale `results_test/paper-bdt-highstat-20261209/background/report.md`) | Risposta obsoleta; `deexcitation_ignore_cut` diverso tra coorti. Non sommare. Replay esteso già declinato nel rapporto finale (locale `results_test/paper-bdt-highstat-20261209/report.md`) |
| PID ML | 33 fit, sei famiglie; full1998 e tutti i pilot completati nell'osservazione del 9 dicembre; recupero (locale `results_test/pid_physics_recovery_20261207/report.md`) | Gate primari di calibrazione falliti; argmax esplorativo. Stato remoto successivo non noto |
| Confronto PID 1998 | Ricevuta verifica χ², `raw`, nessun BDT evento; rettifica (locale `results_test/pid_band_benchmark_20261209/report.md`) | Non è confronto del nominale post-BDT corrente; concordanza finale non dimostra purezza né bias nullo |
| Frontiere PID | 64 bootstrap di training per detector, 128 fit; rapporto (locale `results_test/pid_boundary_20261209/report.md`) | Variabilità marginale condizionata; stream centrali/forward indipendenti. Non covarianza congiunta di Σ, né errore weak-label |
| Candle core/tails | Ellisse gaussiana al 50%, fit ±0.05 GeV; confronti appaiati a run disponibili; [guida](../../wiki/core-tail-candle-test.md) | Contorno fissato nelle repliche; errore di fit del contorno non propagato; controllo di stabilità, non purezza |
| Budget software | Registro di 11 sorgenti, matrici, bootstrap e maschere; [core](../../08_observable_extraction/core/systematics.py), [orchestrazione](../../08_observable_extraction/extraction_systematics.py) | Matrici legacy a rango uno; alcune sorgenti assenti. `final_inference=suspended` è corretto |
| Audit delle matrici | 30 ROOT, 153 matrici finite/simmetriche/PSD; rapporto (locale `results_test/post-bdt-physics-20261201/covariance/report.md`) | PSD e ricomposizione non provano completezza, indipendenza o copertura |
| Confronto pubblicato | Ajaka Fig.4 digitalizzata; benchmark ristretto 1.20–1.30 GeV nel manoscritto; [note](../../docs/papers_to_publish/method/note_lavoro.md) | Errori moderni condizionali; overlap con dati storici e digitalizzazione non quantificati. Non usare per tarare il risultato |

### 2.2 Disponibilità locale verificata oggi

Verificati esistenza e dimensioni; non riaperti tutti i ROOT, non ripetuti hash dei grandi input. Le ricevute pregresse restano la fonte dei conteggi. Un rapporto conservato non implica che tutti i suoi intermedi esistano ancora.

| Input/prodotto | Disponibilità | Uso corretto |
|---|---|---|
| h80 UV1998/VIS1999 (locale `data_test/pre_analyzed/`) | Due file presenti | Input locali completi legacy, non nuovo controllo indipendente |
| h85 selezionati (locale `data_test/post-bdt-physics-20261201/selected/`) | UV 84.674.021 byte; VIS 59.853.459 byte; manifest presente | Possibile replay locale futuro dopo preflight |
| Nominali storici importati (locale `data_test/post-bdt-physics-20261201/nominal/`) | UV 39.200.186 byte; VIS 4.683.873 byte | Riproduzione diagnostiche Stage1+χ² |
| Replay Stage2 UV (locale `results_test/flux-domain-followup-20261202/stage2/replay-uv/reco.root`), VIS (locale `results_test/flux-domain-followup-20261202/stage2/replay-vis/reco.root`) | 3.066.382 / 619.621 byte | Prima baseline locale da autenticare, PID/esposizione esatti da ricevuta |
| Nominali numerici C10 (locale `results_test/flux-completion-20261202/stage2/`) | JSON e operatori presenti | 240 slot UV, 60 VIS: 160/28 stimabili nel campione locale, entrambi gli estimatori compresi |
| Modelli congelati (locale `results/_cache/bdt_models/`) | Stage1 e Stage2 UV/VIS presenti | Riutilizzo previa verifica dei manifest, non retraining |
| [Risposta JSON](../../data/geant4_response/selected26_legacy09_v1/) | Presente | Contratto software e input del replay, non calibrazione fisica acquisita |
| [Flussi esterni](../../data/00_external/) | `flux.root`, `flux_calibrated.root` presenti | Contatori/assi secondo provenienza; nessuna sostituzione tacita |
| Coorte ridotta riservata `data_test/sample/` | Assente | Non ricostruirla né sostituirla con h80 completi senza task dedicato |
| Directory locali raw produzione (locale `data/01_raw/`) e h80 produzione (locale `data/02_pre_analyzed/`) | Vuote | Non promettere esecuzione completa locale |
| ROOT del replay MC6k | Rimossi dopo verifica; metadata, matrici e snapshot conservati | Consultare prove; rigenerare solo se necessario in campagna autorizzata |
| Tutti i periodi su trima | Non verificati oggi | Dopo riaccensione: inventario mirato, senza riprendere/modificare campagne esistenti |

Il grafo del 19 novembre è stato consultato solo come indice storico. Il censimento usa sorgenti e rapporti attuali; non dichiara ricostruita l'architettura dal grafo obsoleto.

### 2.3 Lacune ordinate per impatto sulla misura

1. **Fondo:** f, armoniche e trasferimento alla regione nominale non identificati da un modello validato; presenti fondi con forma simile al segnale.
2. **Risposta relativa V/H:** armonica strumentale capace di imitare Σ; stabilità delle rese integrate non la determina.
3. **Risposta angolare/cinematica e popolazione:** attenuazione e migrazioni importanti; ρ fisica non coincide con generatore o selezionati; risposta VIS non qualificata per periodo.
4. **Polarizzazione e scala energia:** fonte storica del 3% esiste, ma applicabilità, livello di confidenza, correlazioni e componenti comuni/differenziali vanno motivati. Quartiche recuperate non chiudono questo punto.
5. **Identità e covarianze:** manca genealogia generale originale tra ricostruzioni, controlli, training e vecchia analisi; statistiche Stage2 congiunte da ricostruire.
6. **Armoniche a tre corpi:** necessario distinguere seno fisico, offset del piano e leakage strumentale; non basta il fallback attuale.
7. **Copertura finale:** manca modello identificato sottoposto a prova prospettica, con repliche indipendenti e fallimenti contabilizzati.

Il proprietario aveva già dichiarato assenti ulteriori archivi/controlli. **Non riaprire una ricerca generica degli stessi input.** Prima usare controlli costruibili dai dati esistenti; se insufficienti, esplicitare dipendenza da ipotesi o non identificabilità. Un futuro input nuovo cambierebbe il protocollo con versione e validazione proprie.

## 3. Cosa imparare dagli altri esperimenti

Confronto mirato di testi originali, non revisione sistematica esaustiva. Fonti lette direttamente in PDF; numeri degli altri esperimenti non trasferiti al nostro budget.

| Fonte primaria | Procedura osservata | Applicazione GRAAL | Limite del trasferimento |
|---|---|---|---|
| **Ajaka et al., GRAAL, PRL 100, 052003 (2008)** [R1] | Tre coppie, azimut somma dei momenti, quattro bin energia/10 massa/12 φ; Fig.4 con errori del fit e **3% da polarizzazione fuori figura** | Fissa confronto storico e origine della prescrizione 3%; separare scala comune e barre punto per punto | Il 7% discusso a p.052003-3 riguarda sezioni d'urto. Il paper non fornisce matrice P tra tutti i nostri periodi né qualifica ricostruzione moderna |
| **Gutz et al., CBELSA/TAPS, PLB 687, 11 (2010)** [R2] | Stesso canale: Iˢ sin2φ + Iᶜ cos2φ; parità in φ*; confronto accettanza da spazio delle fasi e PWA; p.4–7 | Inserire controllo del seno fisico e della simmetria φ*↔2π−φ*; testare pesatura della popolazione | ΔP≤0.02 del loro fascio non è nostro errore; detector e generazione differenti |
| **Gutz et al., CBELSA/TAPS, EPJA 50, 74 (2014)** [R3] | §6.6: correzione accettanza 2D e 5D/PWA; maggiore scostamento assoluto per bin come stima di modello | Valutare sensibilità a variabili nascoste e regioni non viste; conservare vettori delle variazioni | Un inviluppo non definisce da solo distribuzione probabilistica o covarianza; qui nessuna nuova PWA automatica |
| **Zachariou et al., CLAS, PRC 91, 055202 (2015)** [R4] | §§V–VI: integrazione nei bin φ, accettanza comune, offset, flusso, PID, fondo; Tab.II distingue errori assoluti/relativi; controlli fra stati | Conservare divisori attuali; verificare accettanza dentro-bin e V/H; separare scala media di P e rapporto P_V/P_H | Reazione diversa; percentuali non applicabili. Il paper riconosce correlazione tra media e rapporto di P |
| **Collins et al., CLAS, PLB 771, 213 (2017)** [R5] | Momenti di Fourier per Σ; confronto impostazioni coerenti alla stessa energia; 4% P per orientazione e prescrizione complessiva 6%; §2.4 | Controlli tra impostazioni/periodi realmente sovrapposti; variante dei momenti solo se aggiunge un test indipendente del metodo | Non sostituisce la risposta 3-corpi. Cancellazione dell'accettanza richiede le loro ipotesi |
| **Adhikari et al., GlueX, PRC 100, 052201(R) (2019)** [R6] | Due coppie di orientazioni; Eq.(5) con flussi/P diversi e offset; Eq.(6) corregge con frazione e asimmetria sideband; Tab.I separata dalla scala P relativa 2.1% | Fit differenziale del fondo, verifica trasferimento sideband→picco, nuisance di fase; mostrare separatamente scala comune | Non possediamo automaticamente quattro orientazioni. Non simulare un controllo indipendente ruotando gli stessi eventi. Indipendenza delle sorgenti va provata nel nostro caso |
| **Sokhoyan et al., A2/MAMI, PRC 97, 055212 (2018)** [R7] | Stesso canale, spazio delle fasi multidimensionale; accettanza da ηΔ + contributo phase-space, variazioni MC | Famiglie di popolazione non polarizzata motivate da dati; controlli Dalitz/angoli per il trasferimento | 5–8% riportato per accettanza delle sezioni d'urto non è sistematica su Σ |
| **Barlow, hep-ex/0207026 (2002)** [R8] | Distingue valutazione di un nuisance da controllo arbitrario dei tagli; differenze correlate | Ricampionamento appaiato e classificazione delle variazioni; non sommare ogni differenza osservata | Formula di sottrazione delle varianze valida solo in casi speciali; usare covarianza esplicita per i nostri stimatori |

### 3.1 Controllo nuovo essenziale: il seno può essere fisico

Per lo stato finale a tre corpi, in una convenzione da tradurre esplicitamente alla nostra:

\[
d\sigma=d\sigma_0[1+P_\gamma(I^c\cos2\phi+I^s\sin2\phi)].
\]

In [R2–R3], Iˢ è dispari sotto φ*→2π−φ* e si annulla nella cinematica coplanare; Iᶜ è pari. L'integrazione fisica simmetrica elimina il contributo seno, ma una selezione/accettanza asimmetrica in φ* può impedirne la cancellazione osservata. Un fit del seno nei selezionati non distingue da solo questa possibilità da fase strumentale o accettanza V/H.

Azioni: definire φ* per ogni scelta di coppia; verificare identità/parità sulla truth e dopo ricostruzione; iniettare un termine seno dispari noto; misurare il bias indotto su Σ quando il modello nominale lo omette; trattarlo nella risposta congiunta quando necessario. Segni e piani verificati con un evento geometrico noto, non copiati dai paper. Il target pubblicato resta Σ nelle tre proiezioni; Iˢ è qui controllo della validità, non nuovo risultato da pubblicare implicitamente.

## 4. Quantità da stimare e modello minimo

### 4.1 Dal parametro osservato al target

Per proiezione a e bin vero j:

\[
\Sigma^{phys}_{a,j}=\frac{\int_{x\in j}\rho(x)\Sigma_a(x)\,dx}{\int_{x\in j}\rho(x)\,dx}.
\]

ρ è popolazione fisica non polarizzata. Un fit costante nel bin ricostruito può restituire una media dipendente da P, risposta e informazione statistica, diversa sia dalla media generata sia dalla media selezionata. Questa distinzione è già dimostrata nella decomposizione precedente (locale `results_test/post-bdt-physics-20261201/response/report.md`). Non correggerla soltanto cambiando etichetta sull'asse.

Il modello osservativo minimo deve avere, schematicamente:

\[
\mu_{rs}(y)=F_{rs}\int dx\,R_{rs}(y\mid x,\nu_R)\rho(x)
\{1+q_sP_{rs}(E;\nu_P)[C(x)\cos2(\phi-\delta_{rs})+S(x)\sin2(\phi-\delta_{rs})]\}
+\sum_c B_{c,rs}(y;\nu_B),
\]

con r strato periodo/run/strip, s stato, q_V=+1 e q_H=−1 nella nostra convenzione. y contiene osservabili ricostruite e discriminanti del fondo; R comprende selezione, perdite, migrazioni e risposta angolare. B sono intensità di fondo con propria dipendenza angolare/esposizione, non conteggi MC arbitrariamente normalizzati. Normalizzazioni di segnale possono rimanere libere: Σ non richiede da sola luminosità assoluta o BR per una sezione d'urto.

La likelihood condizionale dei soli label V/H si recupera normalizzando le due intensità, se le ipotesi permettono questa riduzione. Per f e trasferimento alle sideband occorrono anche informazioni di forma/resa: non condizionarle via prima di aver identificato il modello. Conservare rate non negativi e supporto; nessun clipping successivo di armoniche che alteri il target.

**Vincolo fisico congiunto:** per i coefficienti veri del modello armonico, C(x)²+S(x)²≤1. Serve positività per ogni orientazione anche a polarizzazione completa, non soltanto al P sperimentale, che può essere minore di uno. Imporre il vincolo nella parametrizzazione e nelle iniezioni, conservandolo nelle trasformazioni coerenti fra piani/proiezioni; |Σ|≤1 da solo non basta quando si libera il seno. I bordi di questo dominio entrano nella calibrazione degli intervalli. Le armoniche strumentali della risposta restano parametri distinti.

**Stesso evento, un'osservazione.** Non moltiplicare tre likelihood delle proiezioni come se gli eventi fossero distinti. Si può usare un modello evento con tre proiezioni derivate, oppure fit marginali accompagnati dalla covarianza appaiata per tutte le inferenze combinate. Le iniezioni fisiche simultanee devono derivare da una distribuzione evento comune e positiva: tre curve marginali scelte indipendentemente potrebbero essere incompatibili.

### 4.2 Identificabilità prima della potenza di calcolo

Nel limite semplificato A=(1−f)Σ+fβ, i dati di una sola miscela non determinano f, β e Σ. Con f libero fino a uno, qualsiasi Σ fisica può restare ammissibile. Analogamente un'armonica nel rapporto di accettanza V/H può imitare Σ anche a fondo nullo.

Prima di ogni fit finale: studiare rango/singolari dell'informazione **nelle unità standardizzate dei nuisance**, profili anche lontano dal minimo, degenerazioni con f/β/P/accettanza, dipendenza dai vincoli ausiliari. Una Hessiana numericamente invertibile grazie a un prior arbitrario non è identificazione dai dati. Separare identificazione strutturale da precisione insufficiente.

Se manca vincolo fisico, usare scenari espliciti o insiemi identificati. Un limite f_max è ammissibile solo con origine documentata; provare f_max=0.05, 0.10 ecc. è sensibilità, non misura della contaminazione. Nessuna regola «fondo piccolo perché il picco è pulito».

## 5. Registro delle sorgenti da completare

Ogni riga deve registrare: ID, meccanismo, dominio/periodi, fonte del vincolo, parametro e unità, valore centrale, legge o intervallo ammesso, correlazioni, fit/controlli condivisi, stadio minimo da rieseguire, vettore firmato di risposta, maschera dei punti supportati e stato (`measured`, `externally_constrained`, `assumed_scenario`, `diagnostic_only`, `unidentified`, `not_applicable`). Questi sono stati **proposti** del nuovo registro, non campi già disponibili. `executed` nel registro legacy descrive un calcolo, non un vincolo fisico misurato.

| ID / sorgente | Parametri e controllo | Trattamento proposto | Priorità |
|---|---|---|---|
| P01 scala P comune | Polarizzazione laser/trasferimento; fonte storica 3% | Nuisance moltiplicativo condiviso nei domini giustificati; livello di confidenza e correlazioni da attestare | Alta |
| P02 forma P(E), differenza V/H | Energia elettroni/laser/tagger; eventuale drift per stato | Modi comuni, per profilo, per periodo e differenziali; propagare insieme, non due errori duplicati | Alta |
| E01 scala/risoluzione energia | Quartiche e covarianze; limiti sistematici indipendenti | Variare E in P, membership, bin, masse e selezione; cross-fit ignoti restano dichiarati | Alta |
| F01 esposizione relativa | Contatori primitivi, live time/prescale/stato se documentati | Fattori correlati per strato; modo globale comune che cancella distinto dai modi V/H | Alta |
| F02 supporto del flusso | Esclusioni e recupero opzionale | Differenza di policy con eventi/esposizioni corretti; non Gaussianizzare evento aggiunto/perso | Media |
| A01 accettanza relativa V/H | Log(ε_V/ε_H), dipendenze in φ, energia, tempo | Vincoli da controlli compatibili; armoniche degeneri profilate o lasciate non identificate | Critica |
| A02 fase/allineamento | Offset piano P e assi detector | Variare a monte, distinguere fase comune/differenziale e seno fisico | Alta |
| B01 composizione del fondo | f_c(E,m,topologia,periodo) | Fit congiunto con componenti peaking/nonpeaking; MC finito; resa libera | Critica |
| B02 asimmetrie/trasferimento fondo | β_c e risposta sideband→nominale | Stessi dati/controlli ricampionati insieme; test di trasferimento angolare | Critica |
| R01 direzioni/energie/risoluzioni | Fotoni, protone, low-pT, code non gaussiane | Perturbazioni fisicamente vincolate della risposta e replay dal livello necessario | Critica |
| R02 trigger/geometria/materiali/periodo | H13/H14, V14, tracking, maschere, target, quenching | Separare fix software già adottati da incertezza residua fisica; niente confronto con codice noto difettoso come errore | Critica |
| R03 pairing e migrazioni | Stage2/χ², bin veri↔ricostruiti, overflow | Wrong pairing del vero canale nella risposta del segnale; non anche fondo indipendente | Alta |
| M01 popolazione non polarizzata | Dalitz, energie, angoli, correlazioni | Famiglie positive motivate e compatibili con controlli; effetti nelle regioni non viste espliciti | Critica |
| M02 statistica MC | Origini indipendenti, pesi/riuso | Likelihood ausiliaria o bootstrap per origine; una sola inclusione del MC finito | Alta |
| S01 BDT evento | Soglia, training finito, dominio/feature | Modello congelato; scansione e confronti appaiati come diagnostica; eventuale incertezza training distinta da mismatch fisico | Alta |
| S02 PID e tracce | Tagli per periodo, mis-ID, accettanza fuori contorno | Baseline storica; ML solo confronto dichiarato; controlli specie con limiti weak-label | Alta |
| S03 masse/χ²/core-tails/fotoni | Selezione esatta, contorno stimato, regioni annidate | Variazioni condivise; refit dei controlli quando fa parte della procedura; no doppio conteggio con B/R | Media |
| H01 armoniche fisiche omesse | Iˢ e dipendenza φ* | Parità, iniezioni e risposta congiunta; distinguere omissione fisica da offset detector | Alta |
| N01 estrazione/binning/fallback | Ratio vs likelihood; 8/12/16; sparse bins; bordo ±1 | Qualificare bias e copertura della procedura; non metà differenza automatica | Alta |
| T01 run/periodo/stabilità | Drift e eterogeneità residua | Confronti appaiati/stratificati; reweight della popolazione prima di interpretare differenze | Alta |
| U01 statistiche condivise | Eventi, ausiliari, training, repliche | Registro di overlap e blocchi incrociati; nessuna assenza trasformata in correlazione zero | Trasversale |

Effetti esclusi come errori diretti di Σ: BR e scala assoluta comune di luminosità **quando cancellano nel modello applicabile**. Variazioni del target o del live time possono invece cambiare risposta o bilancio V/H: verificare la cancellazione, non escluderli per nome.

## 6. Protocollo dei singoli studi

Le griglie e soglie aggiuntive in questa sezione sono **proposte da congelare prima dei risultati**, non decisioni già approvate né incertezze misurate. Gli input di calibrazione possono sostituire una griglia di stress con variazioni fisicamente motivate; il cambiamento va registrato prima di guardare gli effetti su Σ.

### 6.1 Congelare nominale, identità e universo dei punti

1. Partire da UV1998 e VIS1999 separati, usando i replay Stage2 locali autenticati e flusso canonico senza sidecar opzionale. Non mescolare la baseline all-period del 25 novembre con questi due periodi. Il recupero flusso resta braccio separato.
2. Registrare hash di input, modello/soglia, feature, tagli per periodo, codice, dipendenze, risposta, catalogo/esclusioni, flusso/QA e command line effettiva. Annotare quali hash sono ricalcolati e quali ereditati da ricevute.
3. Rappresentare tutti gli slot richiesti, compresi quelli non stimabili: `profile, period, selection, sample, estimator, pair, energy_low/high, mass_low/high, azimuth_policy`. Distinguere proibizione cinematica, assenza di esposizione, supporto MC assente, statistica insufficiente, fit fallito e punto qualificato. Conservare limiti fisici/overflow, senza interpolazioni.
4. Tracciare eventi dall'input più a monte disponibile con `(source_sha256, tree, source_entry)` e, se serve, indice candidato. MC: `(generator_sha256, origin_entry)` e seed/ID di ogni risposta derivata. Più ricostruzioni della stessa origine restano nello stesso cluster. Per raw già convertiti, dichiarare dove la genealogia originale si interrompe.
5. Propagare l'identità nella nuova estrazione/replay; non riscrivere ROOT storici. L'attuale [EventArrays](../../08_observable_extraction/io/reconstructed_events.py) non contiene un ID originale generale: il nuovo contratto deve vivere nel produttore e nel lettore, non in un matching per massa/run arrotondati.
6. Congelare registro del target e s_event del nominale corrente dopo la statistica di §6.2. Le 120 primarie storiche non costituiscono il nuovo registro. I 240+60 slot locali comprendono entrambi gli estimatori, prima della maschera di stimabilità.

**Uscita:** manifest del nominale, registry completo, tabella dei contatori per run/stato con uguaglianze di cutflow, mappa degli overlap noti/ignoti. Mancanza di identità tra archivi blocca un confronto evento-appaiato, non il resampling intra-file con identità tecnica dichiarata.

### 6.2 Statistica condivisa: base di tutti i confronti

- Riprodurre prima i punti centrali, scelta dei bin φ, fallback, membership e conteggi della baseline autenticata. Tolleranze numeriche riprese dal contratto del prodotto, non adattate per far passare il confronto.
- Ricampionamento evento: una molteplicità Poisson(1) per evento sorgente, condivisa da tre proiezioni, stimatori e selezioni. Per varianti non annidate estrarre pesi sull'**unione** delle identità prima dei tagli. Esposizioni complete fissate nella statistica condizionale evento.
- Ricampionare anche i dati che determinano fondo/contorno quando questi vengono stimati come parte della procedura. Se MC e flussi sono fissati, il nome del risultato deve specificarlo. Non ereditare una covarianza C3 storica cambiando il nominale.
- Pilot tecnico proposto: 200 repliche. Campagna iniziale proposta: 2.048 repliche indipendenti, senza arresto opportunistico sulla stabilità desiderata. Per gaussianità ideale, precisione relativa MC di una varianza ≈√[2/(B−1)] = 3.1%; per una SD ≈1.6%. Verificare anche la precisione con batch disgiunti: queste formule non descrivono automaticamente code o matrici quasi singolari.
- Per confronto A−B: stessa replica per A e B; conservare C_A, C_B e C_AB. Riportare Δ, errore di Δ, intervallo e relazione con bⱼ. `sqrt(σ_A²+σ_B²)` è scorretto quando condividono eventi; `sqrt(|σ_A²−σ_B²|)` non è formula generale.
- A parte, bootstrap a blocchi run stratificato per profilo/periodo, con run a resa zero e contatori riscalati dalla stessa molteplicità. Misura sensibilità a clustering/eterogeneità. Non sommare automaticamente questa matrice a quella Poisson: sono modelli di ripetizione diversi. Se necessario, definire e validare un solo modello gerarchico che includa entrambe le scale.
- Ogni replica conserva punto non stimabile, convergenza, bordo e motivo. Niente retry selettivi, eliminazione delle righe problematiche o riempimento con zero. Covarianza congiunta solo sul supporto dichiarato del protocollo; nessuna matrice pairwise costruita con insiemi diversi di repliche e poi “riparata” per renderla PSD.

**Uscita:** ensemble con identità/semi, registro dei fallimenti, C_event, correlazioni tra tre proiezioni/metodi, precisione MC delle matrici. Il confronto con il risultato pubblicato rimane separato quando l'overlap storico non è recuperabile.

### 6.3 Polarizzazione, energia ed esposizione

**Polarizzazione.** Documentare sorgente della scala laser, modello Compton, energia degli elettroni e convenzioni V/H. Riconciliare la [funzione corrente di trasferimento](../../00_common/physics/beam_profiles.py) con la fonte storica del 3%. Dividere i parametri in modo globale, modo UV/VIS, periodo, eventuale stato e forma in energia soltanto quando il meccanismo lo giustifica. Non dividere automaticamente l'errore comune per √N_periodi.

Per un modo relativo ε, P→P(1+ε), la sensibilità locale è ΔΣ≈−εΣ. Mostrare il vettore firmato: due Σ di segno opposto possono avere covarianza negativa sotto lo stesso errore di scala. ±3% è inizialmente un riferimento storico/sensibilità, finché non siano documentati applicabilità, significato statistico e ambito della correlazione. Non assegnare alle due orientazioni errori indipendenti solo perché sono due colonne.

**Energia.** Usare modi della covarianza della quartica, preservando la correlazione delle strip appartenenti allo stesso fit. Ripetere ±1 e ±0.5 unità del modo per controllare linearità, non soltanto un passo. Distinguere:

1. contributo di regressione recuperato, a selezione fissa, già studiato;
2. spostamento coerente dell'energia che modifica P, bin energetico, recoil/missing mass, eventuale gate e supporto dell'esposizione;
3. scala/risoluzione fisica non coperta dal residuo di regressione.

Il punto 2 richiede replay dallo stadio che usa l'energia: non basta spostare l'asse di un istogramma. Conservare migrazioni attraverso 1.10 GeV e i bordi estremi; non duplicare gli eventi al bordo UV/VIS. Per cross-fit ignoti dare scenari o bound della sola componente nota, senza chiamarli matrice totale.

**Flusso.** Variare primitivi una volta e ricostruire gli strati da essi, così punti che condividono contatori restano correlati. Un fattore comune a F_V/F_H cancella nell'estimatore ideale; il rapporto e la dipendenza cinematica no. Conservare flusso delle run a resa zero. Audit specifico di correzioni già incluse, contatori duplicati, live/dead time e dipendenze da rate; indisponibilità dei dati non autorizza un valore numerico inventato.

**Recupero opzionale.** Rifare confronto canonico/sidecar sullo stesso registry Stage2, con campione ed esposizioni coerenti per ciascun braccio. Le +27 righe UV sono un cambiamento di supporto, non una deviazione standard. Usare C10 dove compatibile; covarianze 1442 e 1505 non sommate come indipendenti senza prova. 2001 UV resta task distinto: pilot legacy non basta per ammettere il periodo.

**Uscita:** sensitività a primitive, vincoli e correlazioni documentati, quota nota della covarianza, componenti ignote esplicite; matrice di transizioni dei punti/eventi per variazioni che cambiano selezione.

### 6.4 Fondo: priorità scientifica insieme alla risposta

**Campione di controllo.** Ricostruire una selezione ampia che includa la regione nominale esatta e regioni laterali informative, salvando masse raw, missing mass, χ², score Stage1/Stage2, stato, run/strip e ID. Le sideband dopo un gate basato sulle masse possono essere fortemente scolpite: controllare il trasferimento anche rispetto al campione prima del gate. Allargare masse dopo aver scartato gli eventi a monte non recupera il controllo mancante.

**Componenti.** Separare almeno: segnale correttamente/erroneamente ricostruito, π⁰π⁰ e altri canali che imitano il segnale, contributi peaking, continuo combinatorio, accidentali quando distinguibili. η2π⁰/3π⁰ e mis-ID entrano se supportati dalla topologia e da campioni compatibili. Wrong pairing di un'origine pηπ⁰ appartiene alla risposta del segnale; classificarlo anche come canale di fondo conterebbe due volte lo stesso effetto.

**Modello.** Preferire fit congiunto di discriminanti e stato/angolo, con trasferimento esatto alla selezione nominale. Partire dalle strutture già disponibili in [background](../../08_observable_extraction/core/background.py) e dalle diagnostiche C1. Non riusare come nominale una delle famiglie respinte. Il modello fattorizzato delle tre masse è un confronto, non un'ipotesi da accettare dopo aver osservato correlazioni.

**Controlli obbligatori:**

1. Predire conteggi e forme in regioni/partizioni non usate per il fit; verificare masse congiunte, φ/φ*, energia, score e condizioni V/H. Se si riusano regioni già viste per progettare il modello, chiamarle sviluppo e riservare un controllo successivo.
2. Misurare contaminazione del segnale nelle sideband e trasporto di ciascun fondo verso il nominale. Un bound sul leakage del segnale non è la purezza della sideband.
3. Verificare stabilità del trasferimento sotto famiglie alternative, includendo peaking e finite-MC. Variare forme con meccanismo fisico, non solo il grado di un polinomio finché il fit passa.
4. Eseguire pseudo-dati con fondo noto e non nullo, β diversa da zero e dipendenza differenziale; stesso algoritmo di fit/trasferimento usato sui dati.
5. Contabilizzare correlazioni tra f, β e Σ_obs, perché provengono da eventi e calibrazioni in parte condivisi. Limiti f≈1 richiedono profili o insiemi identificati, non propagazione gaussiana.

Il controllo di bontà del fit deve avere distribuzione calibrata con le dimensioni reali dei dati/MC; fissare metrica e regioni prima di osservare la discrepanza. Un p-value non piccolo è requisito debole: richiedere anche potenza per rilevare distorsioni che causano |bias|>bⱼ. Se tale potenza manca, esito **inconcludente**, non modello validato.

La correzione scalare usata da GlueX è un controllo analitico utile, non una licenza a ignorare dipendenze da massa/angolo/stato nel nostro canale. sWeights o Q-factors non eliminano la necessità di verificare correlazioni fra discriminante e angolo e di propagare l'incertezza del fit; non introdurli come scorciatoia predefinita.

**Uscita:** frazioni/armoniche/trasferimenti congiunti, verifiche held-out, overlap e supporto; oppure limiti condizionati documentati. Se fondo indistinguibile da segnale rimane libero, non esiste un errore totale finito informativo ottenibile aumentando le repliche.

### 6.5 Risposta, popolazione e MC finito

**Baseline detector:** usare catena corretta del 2 dicembre autenticata per la nuova campagna. Le vecchie risposte H13/H14/V14 restano evidenze diagnostiche, non membri equiprobabili di un ensemble di incertezza. Una correzione di bug nota cambia baseline; non va trasformata in “sistematica del bug”.

**Contabilità MC:** mantenere tutte le origini generate, non selezionate e overflow compresi; distinguere trigger inefficiente da risposta software indisponibile. Separare acquisizione, profilo energetico e sorgente della risposta. Una label VIS non rende VIS la risposta UV1321. Verificare compatibilità del trasporto, inclusi physics list/cuts/deexcitation, prima di aggregare campioni.

**Operatori da costruire:** probabilità di selezione e migrazione vero→ricostruito più momenti armonici cos2φ_true e sin2φ_true, con dipendenze minime in E, massa della proiezione, pT della coppia, angoli sensibili e φ*. Conservare forme o momenti sufficienti al modello, non solo efficienza media per massa. La discretizzazione interna può essere più fine dei bin pubblicati; non cambia automaticamente il binning della misura.

**Controlli di risposta:**

- Residui di direzione/energia dei fotoni e protone, code, pT piccolo, regione detector e periodo. Le larghezze delle masse selezionate non sono da sole risoluzioni detector.
- Componenti mancanti segnalate nei metadati: maschere, quenching, inefficienze, cilindri idealizzati. Collegare ogni perturbazione a un controllo o a scenario assunto. Non fissare ampiezze fisiche dalle sole differenze fra programmi.
- Closure per Σ=0 e ±0.5, andamento a gradino, liscio e dipendente da variabile non usata nel fit; seno dispari in φ*; bande energetiche non bilanciate, P_V≠P_H e fondi non nulli.
- Se low-pT concentra la perdita, migliorare/qualificare il modello. Un eventuale taglio cambia popolazione/target e richiede nuova decisione e protocollo; niente scelta dopo aver visto chiusura migliorata.

**Popolazione ρ:** confrontare modelli positivi motivati da Dalitz, ηΔ, altre componenti ammesse e dati di controllo. Un fit della popolazione sui dati selezionati deve includere accettanza e fondo. Non leggere N_V+N_H come distribuzione non polarizzata quando esposizioni/P differiscono. Usare il modello congiunto o una combinazione che dimostri la cancellazione della modulazione. Se ρ e Σ sono stimate dagli stessi dati, la loro covarianza appartiene al fit.

Reweighting su sole masse marginali può lasciare errate le correlazioni multidimensionali. Verificare nelle regioni di controllo tenute fuori; confrontare i momenti che determinano l'inferenza, non soltanto somiglianza visiva dei plot. Nei buchi di accettanza, nessuna ripesatura ricrea informazione: full-phase-space resta dipendente dal modello. Un risultato fiduciale sarebbe un target alternativo da dichiarare e approvare, non una sostituzione tacita.

**MC finito:** riusare nucleo di profilazione diagnostica (locale `results_test/asymmetry-production-qualification-20261128/inference.py`) come riferimento verificato, adattandolo solo dopo specifica del modello fisico. Non presumere che profilo bilanciato di segnale puro già implementato includa tutti i nuovi nuisance. Contare le origini, non repliche della risposta come eventi indipendenti; mantenere correlazioni tra celle e proiezioni. Per pesi usare N_eff=(Σw)²/Σw² come indicatore, non sostituto universale della likelihood.

Nuovo MC destinato alla validazione deve essere indipendente per origine dai campioni di training, scelta del modello, calibrazione e sviluppo della correzione. Dividere un corpus già ispezionato produce una validazione interna, non un test finale intatto. Il requisito di 2% sulle efficienze del piano sezioni d'urto non dimensiona automaticamente questa misura: qui contano incertezza degli operatori armonici e modi deboli delle migrazioni.

**Uscita:** risposta condizionata per periodo/stato con supporto, vincoli, covarianza MC e test di trasferimento; oppure quantificazione esplicita delle ipotesi che impediscono la misura fisica.

### 6.6 Accettanza V/H, fase e null test

Usare una parametrizzazione positiva, ad esempio log(ε_V/ε_H)=a₀+a_c cos2φ+a_s sin2φ+…, con dipendenze per strato giustificate dai controlli. Non assegnare a priori gli stessi a_c alle tre proiezioni: sono funzioni degli stessi eventi in coordinate diverse.

Il [nucleo likelihood](../../08_observable_extraction/core/conditional_likelihood.py) supporta già un offset log-V/H fissato per evento. Estenderne il vincolo/profilazione nel proprietario del modello congiunto; non duplicare l'estimatore. Vicino a Σ=0, P_V=P_H=P, un offset α cos2φ imita ΔΣ≈α/(2P). **α non coincide** con la semidifferenza ε del modello ε_V,H∝1±ε cos2φ: al primo ordine α≈2ε. Non mescolare i requisiti derivati con le due parametrizzazioni.

Controlli, con limiti dichiarati:

1. Split entro condizioni quanto più comparabili: periodo, run/blocco temporale, strip, rate, geometria. Usare esposizioni dei blocchi se disponibili; se mancano, non inventarle.
2. Permutazioni o pseudo-label soltanto sotto una null exchangeable esplicitamente costruita. Rimescolare globalmente V/H in presenza di esposizioni diverse o fisica non nulla non è test valido dell'apparato.
3. BREM calibrato, se disponibile e confrontabile, con pseudo-stati e proprio universo: controllo di pipeline/correlazioni spurie. Non misura automaticamente ε_V/ε_H nei periodi polarizzati.
4. Armoniche residue, φ* riflesso, detector/settori, coppie di periodi sovrapposti. La presenza di sin2φ può dipendere da Iˢ o rotazione del piano; analizzarla nel modello.
5. Rotazione comune degli assi e del piano di polarizzazione: test di equivarianza del software. Non è un nuovo setting fisico come le quattro orientazioni GlueX.

Griglia iniziale di **sensibilità**, riusando studi precedenti: α∈{−0.01,−0.005,0,0.005,0.01}; variazione relativa di P∈{−0.01,0,0.01}, più riferimento ±0.03 separato. Per la fase, proposta di stress ±0.5°, ±1°, ±2°; conversione in radianti e nessuna interpretazione come ±1σ senza calibrazione. Includere interazioni P×accettanza×fase×fondo: non basta variare ogni parametro da solo.

**Uscita:** falsi effetti con errore appaiato e potenza, vincoli su modi realmente identificati, profili dei modi degeneri. Più run o maggiore stabilità integrata non chiudono da soli una degenerazione armonica.

### 6.7 Selezione, PID, BDT, pairing e candle

Proposta di scansione limitata, congelata prima dei risultati:

| Studio | Varianti diagnostiche | Condizioni |
|---|---|---|
| χ² | 8, 10 nominale, 12 | Stesso PID/gate/pairing; disponibilità di eventi prima del taglio |
| Missing mass | ±0.05, ±0.06 nominale, ±0.07 GeV | Studiare interazione con χ² e fondo; non attribuire le tre finestre a errori di scala |
| Stage1 | t₀−0.02, t₀, t₀+0.02 | Score/bundle invariati; solo dominio validato, membership appaiata; ampiezza diagnostica |
| Modello Stage1 | SpazioFasi vs SpazioFasi+Geant4 congelati | Input comuni e dominio energetico comune; distinguere training/model mismatch da statistical noise |
| Pairing | Stage2 vs χ² con lo stesso gate Stage1 | Ricostruzione e risposta coerenti in entrambi i bracci; wrong pairing già in R03 |
| PID | Storico vs modelli congelati già studiati | Nuovo confronto prima/dopo lo stesso gate evento; non usare il vecchio confronto `raw` come equivalente |
| Core/tails | Ellisse nominale 50%; sensibilità proposta 40%/60% | Probabilità del modello, non frazioni osservate forzate; refit del contorno se la procedura lo prevede |
| Fotoni/tracce | Esattamente quattro vs alternativa soltanto se ammessa dal modello | Stage2 ha dominio esattamente quattro: differenza strutturalmente nulla non misura effetto di fotoni mancanti |

Leggere la tabella come disegno di controlli, **non lista di componenti da sommare**. Se una variazione cambia il target selezionato, confrontare con risposta/fondo coerenti per valutare l'effetto sullo stesso target vero. Non imporre accordo tra campioni fisicamente diversi.

Il candle corrente non supporta contemporaneamente la sua modalità e correzione sideband/diagnostica bootstrap separata; [contratto](../../wiki/core-tail-candle-test.md). Nel primo passaggio usare campagne distinte. Un'inferenza congiunta successiva deve modellare le partizioni dello stesso campione, non aggirare gli argomenti incompatibili. L'incertezza del contorno richiede refit per replica o campione di calibrazione separato; la covarianza a contorno fisso resta un prodotto distinto.

Per PID ML, bootstrap di training deve usare gli stessi draw delle run nei due detector se si vuole la covarianza congiunta della selezione. Le bande già prodotte da stream indipendenti non la forniscono. Tenere separati training finito, iperparametri fissati, weak-label bias, dominio e policy di astensione/fallback. Nessun nuovo training necessario per iniziare i controlli nominali.

**Uscita:** matrice dei contrasti con covarianza, mappe di membership, variazioni del target/contaminazione/risposta. Ogni scostamento significativo va spiegato o trattato nel nuisance responsabile; non aggiungerlo come “errore del taglio” oltre all'effetto già modellato.

### 6.8 Estimatore, binning e stabilità per periodo

- Conservare likelihood primaria e ratio come test correlato. La prescrizione legacy “metà differenza” va riportata come diagnosi storica, non adottata automaticamente nel nuovo budget.
- Confrontare 8/12/16 fissi e algoritmo adattivo corrente. Nel bootstrap che valuta l'algoritmo completo ripetere la selezione del binning. Per il confronto candle condizionale conservare la scelta del full sample come previsto e indicare la differenza di domanda.
- Testare nonuniformità dell'accettanza dentro-bin e forma di Σ/P nella cella. I divisori geometrici restano letterali, non nuisance: la possibile inadeguatezza dell'ipotesi che li rende sufficienti appartiene a risposta/modello.
- Calibrare p-value, fallback e intervalli in celle sparse o al bordo fisico. Non scartare punti perché non compatibili con zero o con Ajaka. Allargare i bin pubblicati è un cambiamento di protocollo, non rimedio silenzioso al fallimento.
- Stimare per periodo prima di combinare; confrontare stesso dominio/target o applicare il modello del trasferimento. Differenza fra periodi può provenire da popolazioni diverse oltre che da detector.
- UV e VIS nominali si toccano a 1.10 GeV ma non hanno una regione estesa comune: non sono due misure indipendenti della stessa Σ da mediare indiscriminatamente.

**Uscita:** bias/coverage per procedura, confronti di stabilità con molteplicità dichiarata, ammissibilità della combinazione dei periodi. Il registro deve distinguere “non significativo” da “abbastanza preciso da escludere un effetto >bⱼ”.

## 7. Costruzione del budget e delle correlazioni

### 7.1 Tre prodotti distinti

1. **Statistica condizionale evento** C_event, con intervalli dell'estimatore e correlazioni evento-condivise.
2. **Incertezza propagata** da nuisance vincolati: misure ausiliarie, MC finito, calibrazione, fondo/risposta. Classificazione “statistica ausiliaria” o “sistematica” dichiarata; tutti presenti una volta nel totale.
3. **Sensibilità/insiemi sotto ipotesi:** sorgenti prive di distribuzione probabilistica fisicamente motivata. Non convertirle automaticamente in SD o aggiungerle al totale gaussianizzato.

Se z contiene osservazioni/parametri ausiliari con covarianza completa C_z, localmente C_Σ=J C_z Jᵀ. I blocchi incrociati dati–fondo, dati–calibrazione, training–controllo, periodo–periodo restano dove supportati. Se più sorgenti sono indipendenti per disegno, la somma è lecita; se l'indipendenza è ignota, registrarla come ignota e valutare sensibilità/bound pertinenti.

Per differenze appaiate:

\[
C_{A-B}=C_A+C_B-C_{AB}-C_{AB}^{T}.
\]

Per controllo scalare del fondo, Σ=(A−fβ)/(1−f), con ordine (A,β,f):

\[
J=\left(\frac1{1-f},-\frac f{1-f},\frac{A-\beta}{(1-f)^2}\right).
\]

Questa algebra serve a verificare limiti semplici del fit congiunto. Non sostituisce intervalli profilati vicino a f=1, vincoli fisici, forme dipendenti dall'angolo o multi-componenti.

### 7.2 Evitare doppio conteggio e false covarianze

- Correzione centrale del fondo ≠ errore della correzione. Non sommare sia il suo spostamento integrale sia l'incertezza di f/β già profilata.
- MC finito nel profilo e repliche della medesima risposta rappresentano la stessa sorgente; usare l'una come validazione dell'altra, non sommarle.
- Variazione dei tagli spesso risponde a fondo/risposta già nel modello. Verificare residuo non spiegato prima di aggiungere un nuisance.
- Intervalli del fit nominale e bootstrap degli stessi eventi non sono due contributi indipendenti.
- Una scala comune di P è un modo coerente; per inferenze/medie non costruire una likelihood usando soltanto errori proporzionali ai valori osservati fluttuanti. Modellare P nella previsione, evitando bias da normalizzazione dipendente dai dati.
- δδᵀ rappresenta una sorgente di un solo grado di libertà con ampiezza probabilistica specificata. Il fatto che un codice costruisca un prodotto esterno non dimostra tale modello.
- Un inviluppo ottenuto scegliendo una variante diversa in ogni bin non definisce un nuisance comune. Conservare ciascun vettore completo di variante; dichiarare l'inviluppo senza inventare correlazioni.
- Non stimare una covarianza “sistematica depurata” sottraendo rumore e troncando autovalori negativi. Prima identificare un modello di risposta ai nuisance oppure lasciare il confronto come diagnostico.

**Output finale richiesto:** registry ordinato, C_event, componenti o fattori C_aux/C_nuisance, blocchi incrociati, C_total soltanto quando completa nel modello dichiarato; correlazioni e stati dei bin; profili/intervalli quando la matrice non descrive bene la forma. Un sottoblocco noto può essere pubblicato come tale senza chiamarlo totale.

### 7.3 Intervalli fisici e nuisance non identificati

Usare likelihood congiunta e profilazione dei nuisance identificati, con calibrazione mediante pseudoesperimenti dove Wilks non è verificato. Il valore asintotico 2ΔNLL=3.841 per una coordinata non garantisce copertura al bordo ±1, con pochi eventi, template finiti o non identificabilità. Gli attuali ΔNLL=0.5 non diventano 95% moltiplicando la barra per 1.96.

Per nuisance vincolati solo in un insieme fisico dichiarato, costruire unione degli intervalli o test conservativo su quell'insieme; se l'insieme viene stimato, includere anche probabilità di mancata copertura del vincolo ausiliario. Un intervallo condizionato a uno scenario non è robusto rispetto agli scenari esclusi. Se l'insieme risultante è tutto [−1,1], consegnare quel limite: non restringerlo con prior non dichiarato.

## 8. Qualificazione prospettica: bias, copertura e dimensionamento

### 8.1 Tre livelli da non confondere

1. **Controlli matematici attesi:** rate esatti e verità nota; isolano segni, algebra, normalizzazioni, migrazioni, integrazione e target.
2. **Pseudoesperimenti del modello:** dati, ausiliari e MC generati indipendentemente secondo protocollo. Verificano procedura inferenziale e dipendenza dalle dimensioni dei campioni.
3. **Trasferimento fisico:** risposta/popolazione alternative plausibili e controlli dati indipendenti o con overlap modellato. Serve a sostenere applicabilità agli eventi reali.

Molte riassegnazioni V/H degli stessi eventi verificano una popolazione empirica; non sono nuove origini o nuove condizioni detector. Coverage nel livello 2 non dimostra automaticamente il livello 3.

### 8.2 Scenari da fissare prima dei risultati

| Asse | Scenari minimi |
|---|---|
| Σ/armoniche | 0, ±0.5, valori prossimi ai bordi del dominio C²+S²≤1; costante, gradino, andamento liscio; Iˢ dispari con integrazione e accettanza controllate |
| Popolazione | Nominale e famiglie indipendenti positive che cambiano correlazioni/variabili non esplicitamente modellate |
| P/esposizione | Bilanciato come prova algebrica; poi distribuzioni effettive per run/strip, P_V≠P_H, zero-yield runs |
| Fondo | Nullo solo controllo; miscela con β=0 e β≠0, peaking/continuo, trasferimento angolare diverso e nuisance ai bordi ammessi |
| Risposta | Nominale, periodi non usati nella calibrazione, modi detector vincolati, low-pT e migrazione attraverso bordi |
| Dimensioni | Taglia dati reale; stress dati aumentati a MC fisso; MC aumentato a dati fissi, per distinguere i limiti |
| Procedura | Stessa selezione/adattività/fallback/fit del futuro nominale; nessuna correzione decisa dopo il test finale |

Non eseguire il prodotto cartesiano ingenuo di tutte le varianti. Scegliere prima casi nominali, estremi fisicamente ammessi e interazioni motivate da identifiabilità/sensibilità; identificatori, valori, semi e motivazione nel manifest. Il pilot può orientare il disegno **prima** del freeze finale. Le tre proiezioni condividono ogni pseudo-dataset fisico.

Per copertura frequentista, fissare i veri nuisance per scenario e fluttuare dati e misure ausiliarie secondo il modello di ripetizione. Estrarre anche il valore vero da un prior misura copertura media su quel prior, non copertura garantita a nuisance fissato. Riportare l'eventuale esperimento ibrido separatamente.

### 8.3 Criteri e regole d'arresto

- **Bias:** |media(Σ̂−Σ_true)| ≤ bⱼ sul target vero dichiarato. Per sostenere il passaggio, costruire un limite superiore al 95% sul bias assoluto, con metodo valido per la distribuzione osservata delle repliche, non solo stima puntuale. Precisione MC della stima del bias proposta ≤bⱼ/5; se bⱼ non definito, nessun PASS. La media richiede uno stimatore definito nell'esperimento di ripetizione: prima del freeze specificare eventuale procedura deterministica di recupero/fallback, con propria validazione e gli stessi criteri fisici. Non sostituire post hoc fallimenti con zero o nuovi draw. Se rimangono repliche senza stima, riportare bias sui successi come **condizionale**, tasso/motivi dei fallimenti e stato **INCONCLUSIVE** del bias complessivo; non promuovere quel solo bias condizionale a PASS.
- **Copertura:** intervalli al 95%; limite inferiore monolaterale esatto binomiale Clopper–Pearson al 95% ≥0.93, scelto ora come implementazione proposta del requisito precedente. Fallimenti/non disponibilità contano come non copertura. Riportare anche tasso di disponibilità e distribuzione dei bordi.
- **Famiglia di affermazioni:** se si dichiara che tutti M punti/scenari superano il criterio di copertura, usare limiti MC simultanei, per esempio Bonferroni con α_MC=0.05/M sui limiti inferiori. Se si rivendica congiuntamente anche il superamento del bias, ripartire prima del freeze α_MC totale fra entrambe le famiglie di affermazioni. Non confondere questa simultaneità della verifica MC con intervalli fisici simultanei: questi ultimi richiedono una costruzione separata.
- **Numerica:** errore dimostrato del solver/integratore molto inferiore a bⱼ e s_event; proposta di massimo ≤min(0.1·bⱼ, 0.01·s_event,j), con controlli diretti del minimo/profilo. Non aumentare tolleranze dopo un fallimento.
- **Niente optional stopping:** numero di repliche e criterio fissati dopo il pilot e prima del campione finale; estensione motivata solo con nuovo protocollo o metodo sequenziale esplicitamente valido.
- **Revisione del modello:** un fallimento nel test finale riapre sviluppo e richiede nuovo test indipendente. Non scartare lo scenario né calibrare un fattore globale sullo stesso test.

Il precedente dimensionamento conservativo Hoeffding, per errore ±0.02 sulla stima di copertura con probabilità congiunta 95%, è

\[
B\ge\left\lceil\frac{\log(2M/0.05)}{2(0.02)^2}\right\rceil.
\]

Per M=1 dà 4.612; per le **120 coordinate storiche** 10.596 per scenario; per 240, 11.462. M va ricalcolato sul nuovo registry, includendo gli scenari se la garanzia dichiarata li comprende. Questi sono numeri per precisione MC, non garanzia di superare il gate 0.93. Possibile dimensionamento meno conservativo con binomiale esatta: fissare potenza di passare se copertura vera=0.95 e rischio di passare se ≤0.93, poi congelare B. Il costo si decide solo dopo throughput del modello completo.

### 8.4 Dimensionamento del nuovo MC detector

Prima stimare quali modi della risposta dominano l'errore/bias sulle coordinate. Allocare nuove origini a celle/canali/periodi con scarso supporto, includendo low-pT, code e fondo peaking; conservare la probabilità di generazione e i pesi per ricostruire ρ. Non ottimizzare soltanto N selezionati totali.

Obiettivo iniziale proposto di precisione **numerica**: l'incertezza dovuta alla stima di una sensibilità deve essere abbastanza piccola da risolvere bⱼ/5. Se non raggiungibile, riportare limite di precisione e maggiore intervallo, non attribuire effetto nullo. Per code rare con zero passaggi, usare limite binomiale superiore (circa 3/N al 95% nelle ipotesi appropriate), non efficienza esattamente zero. Trasformare questa efficienza in frazione di fondo richiede anche resa/normalizzazione del canale: generare più eventi non fornisce quel vincolo.

Nuovo training non è prerequisito. Nuovo trasporto è richiesto solo quando mancano origini indipendenti o variazioni fisiche non ottenibili dal trasporto salvato. Replay detector possibile solo quando la modifica appartiene a quel livello e il trasporto è compatibile. Le molte repliche elettroniche di un'origine migliorano il campionamento condizionale ma non la numerosità indipendente della popolazione generata.

## 9. Pacchetti esecutivi, responsabilità e dipendenze

Questi pacchetti sono lavoro **futuro**. Percorsi di output sono nomi proposti sotto una nuova radice `results_test/asymmetry_systematics_<data>/`, indicata qui come `<campagna>`. Non sovrascrivere le campagne del censimento. Le modifiche mantenute passano dai proprietari indicati, con test mirati e review; i risultati finali vanno in una nuova campagna di produzione solo dopo qualificazione.

### P0 — Nominale e tracciabilità

**Dipendenza:** nessuna computazione fisica; trima non necessario per preparazione locale. **Responsabilità:** [provenance ricostruzione](../../05_reconstruction/runtime/provenance.py), [lettore eventi](../../08_observable_extraction/io/reconstructed_events.py), [chiavi output](../../08_observable_extraction/io/root_output.py), [catalogo](../../config/support/run_manifest.csv).

- [ ] Autenticare input/replay locali, calibrazione, modelli e codice; separare prova storica da ricalcolo corrente.
- [ ] Verificare PID effettivo: gli h85 legacy possono dichiararlo `unspecified`. Il nominale desiderato usa tagli storici per periodo, ma la dichiarazione deve essere dimostrata; un'etichetta non sostituisce la genealogia.
- [ ] Formalizzare event/origin ID e loro propagazione senza cambiare selezione; testare collisioni, duplicati reali, candidati multipli e join perso. Nuovi prodotti conservano schema/compatibilità; vecchi file non vengono modificati.
- [ ] Riprodurre centrale e cutflow, esposizioni inclusive e tutti gli slot; distinguere limiti dei dati mancanti.

**Produce:** `<campagna>/manifest.json`, `point_registry.json`, `event_identity_audit.json`, `cutflow.csv`, `baseline.json`. Il registry include chiavi, bordi, status e motivo. **Gate G0:** parità nominale e provenienza coerenti; nessuna variazione scientifica prima di identificare la baseline. Un prodotto legacy può proseguire come diagnostico col proprio limite, non come prova di indipendenza finale.

### P1 — Statistica comune e registro dei nuisance

**Dipendenza:** P0. **Responsabilità:** [core sistematiche](../../08_observable_extraction/core/systematics.py), [orchestrazione](../../08_observable_extraction/extraction_systematics.py), [confronti](../../08_observable_extraction/comparison.py). Riutilizzare C3 (locale `results_test/post-bdt-constraints-20261201/statistics/protocol.md`) come specifica di riferimento, non copia dei numeri.

- [ ] Definire nuovi stati del registro e separazione fra diagnostiche e nuisance vincolati.
- [ ] Portare resampling per identità nel confine responsabile, con pesi condivisi sull'unione delle selezioni.
- [ ] Verificare con fixture: due selezioni identiche danno Δ=0; eventi disgiunti hanno covarianza nulla nel modello Poisson; overlap parziale riproduce formula analitica; stessa origine MC con due risposte non raddoppia N indipendente.
- [ ] Eseguire pilot, poi ensemble congelato; testare run vuote, maschere, fallimenti senza redraw, ordine delle chiavi e precisione MC delle matrici.
- [ ] Congelare s_event e bⱼ del nuovo nominale, con `null` dove non supportati.

**Produce:** `event_bootstrap.npz`, `statistical_covariance.npz`, `source_registry.json`, `bias_budget.csv`, `failures.json`. **Gate G1:** statistica condizionale riproducibile e scope esatto; nessun totale fisico con sorgenti non identificate.

### P2 — Calibrazioni, flussi, V/H e armoniche

**Dipendenza:** P0; P1 per significatività dei contrasti. **Responsabilità:** [Stage06](../../06_calibration/), [loader flussi](../../08_observable_extraction/calibration/flux_v2.py), [dominio opzionale](../../08_observable_extraction/calibration/domain_flux.py), [likelihood](../../08_observable_extraction/core/conditional_likelihood.py), [cinematica](../../08_observable_extraction/core/kinematics.py).

- [ ] Completare scheda P/energia e attribuzione del 3% storico; segnare componenti non documentate.
- [ ] Collegare primitivi noti e covarianze ai punti Stage2; verificare derivate analitiche/differenze finite e migrazioni quando si varia energia a monte.
- [ ] Specificare φ* e prove geometriche di segno/parità. Verificare che un seno fisico dispari integri a zero nella verità simmetrica e quantificare cosa accade dopo accettanza.
- [ ] Eseguire null/stabilità sotto null appropriata e griglie di sensibilità con etichetta `assumed_scenario`.
- [ ] Verificare rango e profili di Σ/P/accettanza; non promuovere stress a calibrazione.

**Produce:** `calibration_constraints.json`, `primitive_factors.npz`, `vh_controls/`, `harmonic_controls/`, `identifiability.json`. **Gate G2:** ogni vincolo ha provenienza e correlazione; nuisance non determinati rimangono aperti. Si può completare parte numerica senza chiudere G2 fisico.

### P3 — Modello del fondo e trasferimento

**Dipendenza:** P0; P1 per covarianze; P2 per separare armoniche/fase. **Responsabilità:** [core fondo](../../08_observable_extraction/core/background.py), [integrazione fondo](../../08_observable_extraction/extraction_background.py), produttore della ricostruzione ampia già usato nelle diagnostiche (locale `results_test/post-bdt-physics-20261201/background/`).

- [ ] Produrre controllo ampio compatibile col nominale corrente e identità originali disponibili.
- [ ] Congelare famiglie, partizioni, trasferimenti e metriche prima del fit di validazione; documentare perché differiscono da C1 respinto.
- [ ] Implementare soltanto la parte mancante del modello congiunto; testare caso scalare, f=0, fondo asimmetrico, f→1, componente peaking e supporto nullo.
- [ ] Misurare bontà predittiva e potenza; testare recupero e copertura con MC finito e controlli condivisi.

**Produce:** `background_model.json`, `control_regions.json`, `background_fit/`, `background_validation/`, covariance/profili di f e armoniche. **Gate G3:** fondo identificato e trasferimento verificato, oppure risultato esplicitamente parziale. Un modello respinto non passa con errore aumentato arbitrariamente.

### P4 — Risposta e popolazione fisica

**Dipendenza:** P0, definizioni P2, modello/limiti del fondo P3. Preparazione degli operatori può procedere mentre P3 viene studiato; fit della popolazione non ignora il fondo. **Responsabilità:** [simulazione](../../03_mc_simulation/), [ricostruzione](../../05_reconstruction/), nucleo diagnostico di profilazione (locale `results_test/asymmetry-production-qualification-20261128/inference.py`).

- [ ] Autenticare trasporti/risposte e ruolo delle origini; non aggregare coorti incompatibili o già usate per training.
- [ ] Definire discretizzazione interna e modi di risposta minimi guidati dai residui, con perdite/overflow.
- [ ] Calibrare o delimitare popolazione, detector, periodo/stato; studiare low-pT e armoniche omesse.
- [ ] Eseguire controlli attesi, trasferimenti e dimensionamento MC; autorizzare futura generazione/replay solo dopo stima dei costi e del guadagno informativo.
- [ ] Integrare MC finito nel modello senza duplicarlo nel bootstrap; testare che limite MC infinito riproduca soluzione di risposta nota.

**Produce:** `response_manifest.json`, `response_operators.npz`, `population_models.json`, `support_maps/`, `mc_precision.json`. **Gate G4:** supporto e risposta applicabili, target recuperabile; eventuali estrapolazioni esplicite. VIS con risposta UV non passa per il solo buon andamento dei plot.

### P5 — Stabilità e inferenza congiunta

**Dipendenza:** G1 e specifica fisica P2–P4; controlli condizionali possono precedere chiusura dei gate ma devono conservarne lo stato. **Responsabilità:** [workflow Stage08](../../08_observable_extraction/workflow.py), [estrazione](../../08_observable_extraction/extraction.py), [sistematiche](../../08_observable_extraction/extraction_systematics.py), [confronti](../../08_observable_extraction/comparison.py), [candle](../../08_observable_extraction/candle_comparison.py).

- [ ] Eseguire griglia limitata di §6.7 e confronti per periodo, mantenendo nominale fissato.
- [ ] Integrare un solo modello dei nuisance; scegliere livelli di condizionamento e preservare i cross-block.
- [ ] Verificare casi analitici della correzione di fondo, cancellazione di scala flusso comune, sensibilità scala P, correlazioni di segno opposto e convenzioni finite-bin.
- [ ] Produrre profili, stime e matrici separate; riprodurre nominale storico quando si imposta esattamente il suo modello diagnostico.

**Produce:** `contrasts/`, `joint_model.json`, `fit_results/`, `covariance_blocks/`, `uncertainty_ledger.csv`. **Gate G5:** nessun doppio conteggio, modello identificato nei bin rivendicati, verifiche numeriche e supporto completi. Finché ciò manca, `final_inference=suspended`.

### P6 — Prova prospettica e review indipendente

**Dipendenza:** G5 e protocollo congelato. **Responsabilità:** harness scientifico di campagna nuovo e circoscritto; funzioni degli estimatori sempre dai proprietari mantenuti.

- [ ] Congelare scenario registry, dimensionamento, dati/MC indipendenti, semi, dominio fisico delle armoniche, policy di fallback e regole d'arresto.
- [ ] Generare pseudoesperimenti con stesso intero processo di inferenza, incluse stime ausiliarie e selezioni adattive.
- [ ] Calcolare bias con precisione MC, copertura, disponibilità e limiti simultanei della verifica, senza rimuovere fallimenti.
- [ ] Far riesaminare algebra, indipendenza, campioni, codice e risultati da revisore che ricalcoli metriche dai prodotti conservati.

**Produce:** `qualification_protocol.md`, `scenario_manifest.json`, repliche compatte, `bias_coverage.csv`, `independent_review.md`, `qualification_decision.json`. **Gate G6:** criteri §8 soddisfatti per ogni affermazione qualificata; FAIL/INCONCLUSIVE visibili e motivati.

### P7 — Estensione per periodo e pacchetto referee

**Dipendenza:** G6 sui periodi pilota; trima disponibile per inventario/restanti input. **Responsabilità:** [workflow per periodo](../../08_observable_extraction/period_workflow.py), [composizione profili](../../08_observable_extraction/combine_profiles.py), [output](../../08_observable_extraction/io/root_output.py), documentazione scientifica.

- [ ] Estendere solo a periodi con risposta/esposizione supportate; controllare trasferimento prima del pooling. Stato delle altre campagne nuovamente ispezionato, senza modificarle.
- [ ] Ricalcolare registry/M/budget/copertura quando cambiano popolazioni o punti. I numeri del pilot non autorizzano tutti i periodi.
- [ ] Conservare covarianze comuni fra periodi; non duplicare informazione delle tre proiezioni né del riferimento Ajaka.
- [ ] Preparare tabella fisica, dataset leggibile dalla macchina, scheda dei nuisance, figure e dossier §10.

**Produce:** nuova release candidata, elenco esplicito di bin/periodi qualificati e non qualificati, `report.md` di campagna, rapporto referee. Resta un solo README di progetto alla radice. **Gate G7:** review finale e decisione scientifica prima di produzione/pubblicazione; nessuna pubblicazione automatica da questo piano.

### 9.1 Sequenza e minimo utile

**Ordine raccomandato:** P0 → P1; P2 e preparazione P3/P4; chiusura delle degenerazioni → P5 → P6 → P7. La prima milestone utile comprende P0/P1, scheda polarizzazione e riesame dell'identificabilità del fondo/VH. Se questi mostrano che la precisione desiderata non è raggiungibile con gli input disponibili, si evita una grande produzione MC che non risolverebbe la degenerazione.

La prima consegna numerica dopo riaccensione non deve essere “errore totale”: deve essere **nominale Stage2 autenticato + statistica congiunta + registro delle sorgenti e dei blocchi mancanti**, con primi controlli prioritari fondo/risposta. La parte già completata nelle campagne precedenti si riusa ove il contratto coincide; cambia solo ciò che dipende dal nuovo nominale o dalla nuova domanda.

### 9.2 Risorse e lifecycle

- Oggi: lettura, documentazione e verifica del piano. Nessun fit scientifico, training, trasporto, SSH o polling trima.
- Alla futura esecuzione: leggere CPU realmente allocate, RAM libera, eventuali GPU compatibili, I/O e lavori concorrenti. Il valore storico di 48 core non è una prenotazione corrente.
- Misurare pilot rappresentativo di ogni collo di bottiglia: lettura/cache, replay, fit con nuisance, bootstrap. Stimare core-hour, RSS e spazio dall'intera catena.
- Parallelizzare periodi/scenari/repliche indipendenti con memoria e thread limitati; evitare oversubscription fra processi e BLAS/estimatori. Disegnare i semi prima del dispatch; ordine dei worker non deve cambiare risultati o retry.
- Controlli 1/pochi/molti worker su fixture e pilot prima del freeze. Non cambiare configurazione di campagne attive per applicare retroattivamente la compute policy.
- Impostare `PYTHONDONTWRITEBYTECODE=1`, `TMPDIR` e `MPLCONFIGDIR` assoluti sotto la nuova campagna; pytest con `--basetemp` e `cache_dir` lì. Test scientificamente pertinenti e integrazione del confine modificato; non rilanciare l'intera analisi per una modifica documentale.
- Conservare manifest, piccoli log, semi, repliche necessarie, matrici/maschere e review. Rimuovere copie, build, rendering e cache riproducibili dopo aver verificato assenza di job e preservazione dei sorgenti. Non rimuovere raw, modelli, origini o evidenza storica.

Non fornisco una durata di campagna: ora manca un modello completo identificato e trima è spento. Un preventivo basato sui pochi secondi dei vecchi fit condizionali sottostimerebbe profilazione e nuovi controlli. Il piano contiene i pilot necessari per formulare quel preventivo senza arbitrarietà.

## 10. Criteri del dossier per i referee

La documentazione deve permettere di passare da ogni punto pubblicato ai dati, alla selezione e alle assunzioni che lo rendono interpretabile.

| Domanda del referee | Prova da consegnare |
|---|---|
| Quale Σ misurate e con quale peso? | Formula del target, dominio vero/fiduciale, ρ, convenzioni di azimut e parità; differenza dal parametro osservato |
| I dati nominali sono quelli effettivamente analizzati? | Manifest/hash, cutflow per run/stato, PID/gate/pairing, universo esposizioni e lista dei bin |
| Perché il rapporto elimina l'accettanza? | Ipotesi esplicite; controlli V/H/dentro-bin; termini non cancellanti inclusi nella risposta |
| Il seno è strumentale? | Definizione φ*, test Iˢ/Iᶜ, parità, offset e trasferimento detector |
| Come separate fondo con picco e segnale? | Modello congiunto, dati di controllo, trasferimento, prova di identificabilità e test held-out |
| La risposta recupera un'asimmetria variabile? | Closure su costanti, gradini, forme lisce e dipendenze non usate nel fit, con MC indipendente |
| Quanto è indipendente la simulazione? | Genealogia per origine, overlap training/calibrazione/development/qualification, snapshot transport/response |
| Perché usate 3% di polarizzazione? | Fonte esatta, applicabilità, livello di confidenza, componenti comuni/differenziali; nessuna confusione col 7% di σ |
| Le differenze di selezione sono significative? | Repliche condivise, C_AB, target coerente, test globale e sensibilità a effetti oltre bⱼ |
| Avete contato due volte effetti correlati? | Mappa nuisance→meccanismo→dati→blocco di covarianza; varianti diagnostiche escluse dal totale |
| Perché credere agli intervalli? | Protocollo prospettico, coverage 95%, limiti MC, fallimenti inclusi, test ai bordi e con MC finito |
| Si possono combinare punti e periodi? | Chiavi ordinate, matrici con cross-block, metadati dei nuisance comuni e maschere di qualificazione |
| Il confronto con Ajaka è indipendente? | Overlap noto/ignoto, digitalizzazione e selezioni; nessuna normalizzazione ottenuta forzando accordo |
| Cosa resta non misurato? | Tabella esplicita di sorgenti/bin non identificati e dipendenza dalle ipotesi |

### Figure e tabelle minime

1. Cutflow/esposizioni per periodo e stato, inclusi zero selezionati.
2. Controlli di masse congiunte, Dalitz, pT/angoli/φ*, score, V/H, regioni del fondo e predizioni held-out.
3. Matrici vero→ricostruito e risposta armonica con supporto/overflow; evidenza dell'attenuazione residua prima/dopo trattamento.
4. Contrasti appaiati per selezione/periodo, con intervalli e target dichiarati.
5. Budget per sorgente, distinguendo SD assoluta su Σ, scala relativa comune e scenari senza distribuzione probabilistica.
6. Matrici di correlazione intra/inter-proiezione e periodo; interazione delle sorgenti principali.
7. Bias, copertura, disponibilità e precisione MC per scenario; tabella completa dei FAIL/INCONCLUSIVE.
8. Risultati fisici qualificati con intervalli al 95%; scala comune dichiarata, tabella numerica e covarianza/fattori. Per risultati non gaussiani conservare profili o parametrizzazione della likelihood quando possibile.

**Criterio di completamento:** ogni sorgente rilevante ha vincolo, trattamento e correlazioni motivati, oppure impedisce esplicitamente la relativa affermazione fisica. Totale completo nel modello dichiarato, bias sotto budget, coverage verificata e review indipendente chiusa. Nessun numero mancante codificato come zero. Questo costituisce difendibilità; non una promessa di accettazione editoriale.

## 11. Decisioni ancora aperte e cosa non serve chiedere di nuovo

### Decisioni già fissate o risolvibili dal repository

- Target vero pesato con ρ, `pair_sum`, likelihood primaria, intervalli 95% e bias budget: conservati.
- Nominale di partenza: Stage1+Stage2, PID storico da autenticare, flusso canonico. Recupero/PID ML/complementary restano confronti separati.
- Prima scala operativa: UV1998 e VIS1999 disponibili localmente, poi periodi ammissibili. Questo è ordine di lavoro, non riduzione del target finale.
- Nessuna nuova ricerca degli archivi già dichiarati assenti; nessuna riapertura del replay MC esteso già declinato solo per popolare una figura.
- Manoscritto metodologico: resta il benchmark autorizzato nel dominio Ajaka; questo piano non vi aggiunge griglie inedite o nuovi risultati fisici.

### Bivi scientifici da portare al proprietario con evidenza concreta

1. **Trasferibilità del 3% storico:** prima presentare fonte e mappa dei periodi. Se manca giustificazione per applicarlo come vincolo fisico, decidere se mantenerlo solo come scenario o adottare esplicitamente un'ipotesi esterna con ambito/limiti. Non serve chiedere genericamente “qual è l'errore di P?”.
2. **Target full-phase-space non recuperabile:** se buchi/risposta restano non vincolati, presentare confronto fra risultati condizionati e possibile target fiduciale. Cambiare target richiede scelta scientifica esplicita.
3. **Fondo/VH non identificati con i controlli realizzabili:** presentare gli insiemi compatibili e la precisione dei vincoli che servirebbe, non chiedere nuovamente archivi assenti. Possibili esiti: misura sotto ipotesi esplicite, limiti o rinvio della misura finale.
4. **Campagna aggiuntiva costosa:** autorizzazione soltanto dopo pilot, computo delle origini indipendenti necessarie e prova che esse risolvono una limitazione statistica/di risposta, non una degenerazione strutturale.

Nessuno di questi bivi blocca la redazione del piano né il futuro lavoro diagnostico P0/P1. Bloccano soltanto le affermazioni scientifiche che dipendono da quella scelta.

## 12. Fonti e tracciabilità bibliografica

I rimandi di pagina sotto si riferiscono alle versioni lette; non attribuire al journal la paginazione del preprint. Citazioni esterne sostengono metodi e limiti, non certificano la nostra analisi.

- **[R1]** J. Ajaka et al., *Simultaneous Photoproduction of η and π⁰ Mesons on the Proton*, **Phys. Rev. Lett. 100, 052003 (2008)**. [DOI](https://doi.org/10.1103/PhysRevLett.100.052003), [PDF locale](../reference_papers/Ajaka_2008_EtaPi0_Photoproduction_PRL100_052003.pdf). p.052003-3: 7% per sezioni d'urto; p.052003-4: definizione dell'azimut, binning e 3% di polarizzazione separato dalle barre Fig.4.
- **[R2]** E. Gutz et al. (CBELSA/TAPS), *Photoproduction of meson pairs: First measurement of the polarization observable Iˢ*, **Phys. Lett. B 687, 11–15 (2010)**. [DOI](https://doi.org/10.1016/j.physletb.2010.02.076), [arXiv:0912.2632v2](https://arxiv.org/abs/0912.2632v2). Preprint pp.4–7, Eq.(2), controlli di accettanza e simmetrie.
- **[R3]** E. Gutz et al. (CBELSA/TAPS), *High statistics study of the reaction γp→pπ⁰η*, **Eur. Phys. J. A 50, 74 (2014)**. [DOI](https://doi.org/10.1140/epja/i2014-14074-1), [arXiv:1402.4125v1](https://arxiv.org/abs/1402.4125v1). §6.6, pp.16–18, Eq.(19)–(23), Fig.31–32; accettanza 2D/5D e armoniche.
- **[R4]** N. Zachariou et al. (CLAS), *Determination of the beam-spin asymmetry of deuteron photodisintegration in the energy region Eγ=1.1–2.3 GeV*, **Phys. Rev. C 91, 055202 (2015)**. [DOI](https://doi.org/10.1103/PhysRevC.91.055202), [arXiv:1503.05435v1](https://arxiv.org/abs/1503.05435v1). §§V–VI, pp.10–13; Eq.(15)–(19), Tab.II. “Beam-spin” è il titolo originale; l'applicazione qui riguarda il formalismo di polarizzazione lineare discusso nell'articolo.
- **[R5]** P. Collins et al. (CLAS), *Photon beam asymmetry Σ for η and η′ photoproduction from the proton*, **Phys. Lett. B 771, 213–221 (2017)**. [DOI](https://doi.org/10.1016/j.physletb.2017.05.045), [arXiv:1703.00433v1](https://arxiv.org/abs/1703.00433v1). §§2.2–2.4, p.5 del preprint; momenti di Fourier, controlli delle impostazioni e incertezza della polarizzazione.
- **[R6]** S. Adhikari et al. (GlueX), *Beam Asymmetry Σ for the Photoproduction of η and η′ Mesons at Eγ=8.8 GeV*, **Phys. Rev. C 100, 052201(R) (2019)**. [DOI](https://doi.org/10.1103/PhysRevC.100.052201), [arXiv:1908.05563v2](https://arxiv.org/abs/1908.05563v2). Eq.(3)–(6), pp.10–13 e Tab.I; trasferimento della sideband, fase e scala relativa 2.1% distinta.
- **[R7]** V. Sokhoyan et al. (A2), *Experimental study of the γp→π⁰ηp reaction with the A2 setup at the Mainz Microtron*, **Phys. Rev. C 97, 055212 (2018)**. [DOI](https://doi.org/10.1103/PhysRevC.97.055212), [arXiv:1803.00727v2](https://arxiv.org/abs/1803.00727v2), [PDF locale](../reference_papers/Sokhoyan_2018_1803.00727v2.pdf). p.6: modello ηΔ più phase-space e dipendenza dell'accettanza 5–8% per sezioni d'urto.
- **[R8]** R. Barlow, *Systematic Errors: Facts and Fictions*, **hep-ex/0207026v1 (2002)**. [Testo](https://arxiv.org/abs/hep-ex/0207026v1). §§3–4, soprattutto §4.1–4.2: covarianza dei confronti e distinzione fra test dei tagli e valutazione dei nuisance. Nota metodologica di conferenza, non misura sperimentale GRAAL.

Prove documentali della ricerca, identità delle fonti, revisione e verifica dei collegamenti sono conservate nel rapporto di preparazione (locale `results_test/systematics_plan_20261210/report.md`). Sorgenti e output scientifici precedenti non sono stati modificati. I PDF pubblici scaricati per consultazione sono temporanei; riferimenti versionati e hash ne permettono il recupero.
