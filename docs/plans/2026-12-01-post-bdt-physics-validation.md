# Dalla selezione BDT alla misura fisica delle asimmetrie

**Aggiornamento:** 2 dicembre 2026. **Stato:** prima esecuzione diagnostica completata e revisionata tramite subagent non Astra secondo il [protocollo dettagliato conservato](../../results_test/post-bdt-physics-20261201/execution-plan.md). Secondo ciclo di vincoli e covarianze condizionali eseguito e revisionato numericamente secondo il [nuovo piano dettagliato](../../results_test/post-bdt-constraints-20261201/execution-plan.md): [risultati](../../results_test/post-bdt-constraints-20261201/report.md). Il [terzo ciclo](../../results_test/post-bdt-calibration-20261202/report.md) recupera covarianze di regressione e quantifica requisiti dei controlli, con revisione indipendente. Il [quarto ciclo](../../results_test/post-bdt-robustness-20261202/report.md) completa i calcoli di robustezza con i soli input disponibili; revisione indipendente PASS nel perimetro condizionale. Il [quinto ciclo](../../results_test/post-bdt-target-transfer-20261202/report.md) fissa target e criteri sotto delega e verifica il trasferimento alla selezione corrente. Roadmap fisica ancora aperta; requisiti scelti e qualificazione dimostrata restano distinti.

**Obiettivo:** ottenere misure di Σ nelle proiezioni pπ⁰, pη e ηπ⁰, nei domini UV/VIS già stabiliti, con fondo vincolato, risposta applicabile ai dati e incertezze congiunte qualificate.

**Verdetto dell'ultimo controllo:** [accettazione finale dei controlli](../../results_test/post-bdt-final-acceptance-20261202/report.md): PASS per diagnostica e confini software verificati, **misura fisica finale non qualificata**. 322 test correnti e 264 controlli indipendenti della nuova diagnosi passano; attenuazione ancora presente fra i pairing proxy-corretti. Non è stato applicato alcun taglio o fattore universale per ottenere chiusura.

Il BDT Stage 1 SpazioFasi+Geant4 resta chiuso operativamente. Il lavoro seguente riguarda l'affidabilità della misura ottenuta dopo la selezione. Priorità proposta: inventario degli input, fondo e risposta, quindi inferenza e covarianze complete. Sezioni d'urto assolute richiederebbero un obiettivo aggiuntivo e una verifica specifica della normalizzazione assoluta.

## Material Passport

- Origin Skill: academic-research-suite / experiment-agent
- Origin Mode: plan
- Origin Date: 2026-12-01
- Verification Status: nuove evidenze diagnostiche locali prodotte e revisionate indipendentemente; qualificazione fisica aperta
- Version Label: post_bdt_physics_v7_final_acceptance
- Perimetro: roadmap scientifica; protocolli esecutivi e decisioni conservati nel piano di esecuzione e nella campagna

## Avanzamento della prima esecuzione

Il [rapporto della campagna](../../results_test/post-bdt-physics-20261201/report.md) raccoglie i risultati. La checklist scientifica seguente resta aperta quando il requisito fisico eccede il controllo diagnostico eseguito.

| Fase | Eseguito il 1 dicembre | Ancora necessario |
|---|---|---|
| P0 | Inventario con hash, nominali correnti recuperati, universo run/esposizioni e lacune documentati; target e criteri fissati nel quinto ciclo | Indipendenza globale e identità originali mancanti; registro esatto del futuro nominale prima delle prove |
| P1 | Controlli ampi su interi periodi UV1998/VIS1999, replay segnale/fondo, parità col nominale e correlazioni | Purezza/trasferimento, f e asimmetria del fondo con vincoli congiunti |
| P2 | Truth completa, efficienze e migrazioni locali, 4.320 confronti e 800 bootstrap, decomposizione dei target | Risposta per periodo e stato V/H in UV e VIS e popolazioni fisicamente motivate |
| P3 | 6.800 repliche/27.200 fit ricalcolati, aggregati coincidenti; copertura 2 PASS/2 INCONCLUSIVE e dimensionamento prospettico | Nuova inferenza identificabile con vincoli fisici e copertura qualificata |
| P4 | 30 ROOT e 153 matrici controllati; registro delle sistematiche disponibile | Correlazioni e componenti fisiche mancanti; totale finale sospeso |
| P5 | Due revisioni indipendenti PASS nell'ambito diagnostico; rilievi documentali risolti | Revisione dei futuri risultati fisici qualificati; nessuna promozione implicita |

## Secondo ciclo: vincoli e statistica condivisa

Il [contratto della misura](../../results_test/post-bdt-constraints-20261201/measurement-contract.md) distingue target fisico nei bin veri, parametro osservato e precisione ancora da fissare. V/H significa polarizzazione verticale/orizzontale, separatamente per UV e VIS; non è un terzo profilo. L'ambito numerico resta la baseline GEANT4 Stage 1 `raw_bdt`, pairing χ² del 25 novembre, senza reinterpretare i nominali secondo nuovi default Stage 2.

- **Fondo:** il [fit congiunto](../../results_test/post-bdt-constraints-20261201/background/report.md) conserva la selezione nominale esatta e include componente con picchi. Entrambe le famiglie del continuo falliscono il controllo tenuto fuori dal fit, anche con fluttuazioni del MC. La frazione stimata non è adottabile. Il limite conservativo f≥0,1592 dipende dalla forma e dallo spettro integrato del segnale simulato; liberando lo spettro nei quattro bin di energia, l'intervallo diventa [0,1]. Serve un vincolo indipendente che separi canali con picchi/forma simile al segnale e il loro trasferimento nominale/angolare.
- **Flusso e V/H:** i [fattori primitivi](../../results_test/post-bdt-constraints-20261201/response/report.md) ricostruiscono 75.593 strati e consentono covarianza tra punti che condividono contatori. L'indipendenza dei primitivi distinti resta un'ipotesi. La covarianza dei coefficienti di calibrazione non è disponibile; dP/dE è una sensibilità, non un errore misurato di P. La stabilità delle rese V/H per run è descrittiva e non identifica l'armonica strumentale.
- **Statistica congiunta:** [protocollo e repliche congelate](../../results_test/post-bdt-constraints-20261201/statistics/protocol.md) riusano la stessa molteplicità Poisson per ogni riga attraverso tre proiezioni e due estimatori, a esposizione completa fissata. Completate e conservate 512 repliche UV e 512 VIS: matrici supportate su 197/206 e 33/34 coordinate nominali; mancanze esplicite, nessuna replica eliminata. L'identità tecnica intra-file basta per questa domanda, senza provare deduplicazione fisica o overlap fra archivi.
- **Integrazione:** [flusso propagato](../../results_test/post-bdt-constraints-20261201/integration/report.md) tramite proprietari e derivate verificate, separato dalla statistica evento. Massimo s_flux/s_event sui punti supportati: 1,75×10⁻⁴ UV e 9,88×10⁻⁵ VIS; riguarda solo gli errori marginali dei contatori nel modello dichiarato. Covarianze ignote dati–flusso, calibrazione, fondo e risposta non diventano zero. La [revisione indipendente C1/C2](../../results_test/post-bdt-constraints-20261201/review/wave-a-report.md), il [ricalcolo C3](../../results_test/post-bdt-constraints-20261201/review/c3-check.json) e la [verifica dell'allineamento](../../results_test/post-bdt-constraints-20261201/review/alignment-check.json) confermano l'ambito condizionale.

## Terzo ciclo: calibrazione recuperabile e requisiti quantitativi

Il [ciclo del 2 dicembre](../../results_test/post-bdt-calibration-20261202/report.md) riproduce 4.651/4.651 fit quartici energia–strip e recupera la covarianza condizionale dei residui di regressione, verificata contro ROOT e una soluzione polinomiale indipendente. I fattori si collegano a tutti i 75.593 strati UV/VIS precedenti, conservando correlazioni interne al fit senza assegnare covarianze fra fit. Questo non è un vincolo fisico completo di energia/P, né una promozione del default Stage 2.

Le [tabelle dei requisiti](../../results_test/post-bdt-calibration-20261202/precision/report.md) traducono le sensibilità dei 230 punti statisticamente supportati in precisione dei controlli per un budget scelto. Per l'esempio allora non adottato `b=0,25 s_event`, il modo comune di P richiede al più circa 0,823% sul punto più sensibile, se riceve da solo l'intero budget. I contributi devono condividere il budget; i limiti sono locali e non qualificano risposta o copertura. Il [contratto minimo degli input](../../results_test/post-bdt-calibration-20261202/inputs/report.md) distingue controllo di fondo con trasferimento angolare, controllo indipendente V/H e dati di calibrazione ancora necessari. La successiva conferma del proprietario chiude la ricerca degli stessi archivi assenti; non si presume nuova acquisizione o necessità di luminosità assoluta per Σ. Il quinto ciclo adotta il budget con cap assoluto e ne deriva i requisiti aggiornati.

## Quarto ciclo: robustezza con gli input disponibili

Il proprietario scientifico conferma «no non ci sono, procedi»: non sono disponibili ulteriori archivi/controlli. Il [piano esecutivo](../../results_test/post-bdt-robustness-20261202/execution-plan.md) prosegue con identificazione parziale e perturbazioni esplicite; la ricerca degli stessi input non è più un prerequisito operativo. La conferma non approva un target o una soglia di precisione finale e non restringe fisicamente i nuisance mancanti.

- **Calibrazione:** contratti tutti i fattori recuperati con le sensibilità P sui 240 punti. Correlazioni inter-gruppo arbitrarie danno limiti marginali superiori del contributo di regressione pari al massimo a 0,07981% dell'errore statistico UV e 0,01708% VIS, sui 230 punti supportati. Sono limiti del percorso energia→P a selezione fissa, non di tutta la calibrazione; non definiscono una covarianza simultaneamente estrema o fisica totale. [Operatori e prove](../../results_test/post-bdt-robustness-20261202/calibration/report.md).
- **Accettanza e scala P:** esteso il proprietario esistente con un offset V/H fissato per evento, senza cambi ai default. Eseguiti 1.800 rifit su 120 coordinate likelihood: armonica log-accettanza alpha∈{−0,01;−0,005;0;0,005;0,01}, scala P epsilon∈{−0,01;0;0,01}. Zero fallimenti/bordi; massimo |ΔΣ| 0,01079 UV e 0,006897 VIS. Tutti i risultati nominali riproducono esattamente il proprietario precedente. Questi sono scenari assunti, non incertezze misurate. [Rifit e verifiche](../../results_test/post-bdt-robustness-20261202/nuisance/report.md).
- **Fondo:** proiezione della miscela scalare per f≤fmax e asimmetria del fondo libera in [−1,1], poi unione esatta degli intervalli sui 15 scenari. Conservati supporto e possibili disconnessioni. Per fmax=1 ogni Σ fisica resta possibile; un'accettanza relativa arbitraria produce una degenerazione distinta anche senza fondo. Griglie finite e intervalli ΔNLL=0,5 non certificano copertura fisica. [Insiemi e identificabilità](../../results_test/post-bdt-robustness-20261202/background/report.md).

Il percorso disponibile consegna parametro osservato, statistica condizionale e limiti dipendenti dalle ipotesi. La covarianza fisica totale non è identificata da questi input. Prima del trasferimento al nominale attuale occorre un confronto con ricostruzione Stage 2 e risposta aggiornata compatibili; i prodotti congelati del 25 novembre rimangono invariati. La qualifica del target vero, della risposta per periodo e dei nuisance richiede restrizioni fisiche motivate o nuovi vincoli: non si chiude assegnando loro errore nullo.

## Quinto ciclo: target scelto e trasferimento alla selezione corrente

Dopo «ok procedi e pensaci tu», l'orchestratore adotta il [contratto prospettico](../../results_test/post-bdt-target-transfer-20261202/target/contract.md): media fisica pesata con la distribuzione non polarizzata nel bin vero, tre proiezioni `pair_sum`, bordi esistenti, likelihood primaria e ratio controllo correlato. Budget totale di bias residuo `min(0,05;0,25*s_event)`; intervalli finali richiesti al 95% puntuale e gate futuro di copertura con limite inferiore monolaterale Monte Carlo al 95% almeno 93%. Sono scelte operative ora definite sotto delega, non una conferma di precisione o copertura già ottenute. Gli intervalli storici ΔNLL=0,5 rimangono diagnostici.

La [derivazione dei requisiti](../../results_test/post-bdt-target-transfer-20261202/target/report.md) conserva 240 coordinate e supporto esplicito: 230 complessive e 116 delle 120 likelihood storiche. Fra i precedenti scenari assunti, 217/1.740 superano il budget e 50/116 coordinate hanno almeno un'eccedenza. Ciò misura sensibilità alle ipotesi, non il bias presente nei dati. Prima di una prova futura va congelato il registro corrente: nuovi punti Stage2 richiedono ricalcolo della numerosità e della molteplicità, senza riutilizzare implicitamente il numero 120.

Il [confronto appaiato corrente](../../results_test/post-bdt-target-transfer-20261202/report.md) usa 5.000 origini UV e 1.000 VIS già trasportate, risposta allineata e snapshot diagnostico dei sorgenti e modelli correnti. Lo stesso h85 e lo stesso gate Stage1 alimentano χ² e Stage2; i gate storici del benchmark precedente non sono usati come braccio di confronto. Non vengono generati nuovi eventi né riaddestrati i modelli. Le coorti restano di sviluppo, e VIS conserva il riferimento di risposta UV1321. Il replay e le verifiche di provenienza non dimostrano risposta fisica per periodo, indipendenza, popolazione non polarizzata o vincoli su fondo e V/H.

Il replay è completato: **739 UV e 220 VIS selezionati in entrambi i bracci**, zero origini aggiunte o perse. Stage2 cambia 29/7 pairing fra gli ammessi Stage1 UV/VIS, di cui 6/0 fra i selezionati. Sul comune selezionato abbinabile geometricamente ai fotoni veri, UV ha 634/641 corretti in entrambi i metodi (due recuperati e due peggiorati); VIS 181/181. Tutte le 6.000 origini, non selezionati e overflow compresi, restano nei prodotti delle migrazioni. [Conteggi, matrici e metodo](../../results_test/post-bdt-target-transfer-20261202/transfer/analysis/report.md).

Le aspettative a cinematica fissa per Σ=±0,5, P=0,7 ed esposizioni uguali mostrano variazione massima Stage2−χ² di 0,002237, ma attenuazione residua: pη VIS restituisce circa ±0,3035 in entrambi. Sono controlli integrati condizionali, non copertura, correzioni adottate sui dati o prove del budget differenziale. La [revisione indipendente](../../results_test/post-bdt-target-transfer-20261202/review/report.md) verifica join ROOT, 48 matrici e 36 aspettative, oltre ai budget. Chiusi scelta dei requisiti e trasferimento tecnico appaiato; restano aperte qualificazione fisica della risposta, identificazione di fondo/VH, covarianza totale e copertura sul futuro registro corrente.

## Sesto ciclo: controlli finali e giudizio di accettabilità

Il [ciclo finale](../../results_test/post-bdt-final-acceptance-20261202/report.md) completa i controlli pertinenti agli input disponibili e distingue accettabilità diagnostica da misura finale. **322 test mantenuti, zero fallimenti/errori/skip**, coprono gate, release/pairing, likelihood/ratio, fondo/covarianze, output e integrazione per periodo. Le 554 identità testate restano invariate; tutti i 395 file dello snapshot del quinto ciclo coincidono con il checkout verificato.

La nuova [diagnosi angolare](../../results_test/post-bdt-final-acceptance-20261202/response/report.md) non individua un errore di segno o convenzione `pair_sum`. L'attenuazione persiste fra i pairing corretti secondo proxy: pη VIS restituisce circa 0,3153 per iniezione condizionale 0,5. Si concentra descrittivamente a piccolo pT della coppia; i quartili non sono nuovi tagli o una calibrazione. La somma ηπ⁰ è invariabile rispetto al pairing sullo stesso insieme selezionato, quindi la risposta residua va oltre la scelta di abbinamento. [264 controlli indipendenti](../../results_test/post-bdt-final-acceptance-20261202/audit/response-review.md) confermano denominatori, score, miscela e convenzioni.

L'[audit P0–P5](../../results_test/post-bdt-final-acceptance-20261202/audit/report.md) conclude PASS entro il perimetro diagnostico; fondo, risposta applicabile, covarianza totale e copertura fisica restano non qualificati. Le evidenze recenti sui flussi non eliminano queste dipendenze. Non si autorizza pubblicazione o adozione fisica finale, né si richiedono nuovamente gli archivi già dichiarati assenti. La roadmap resta aperta per queste dipendenze scientifiche, non per ripetere i controlli tecnici conclusi.

## 1. Punto di partenza verificato

| Tema | Evidenza disponibile | Lavoro ancora necessario |
|---|---|---|
| Selezione BDT | Bundle e soglie congelati adottati il 25 novembre; confronto sugli stessi dati completato | Verificarne la compatibilità con ogni nuovo controllo o variante della risposta |
| Controllo nullo | Chiusura integrata Σ=0 accettata nel controllo bilanciato di segnale puro | Fondo reale, risposta V/H e validità differenziale non seguono da quel risultato |
| Risposta non nulla | Forward folding diagnostico: Σ costante ±0,5 recuperata entro 2,01% | Residuo massimo 10,88% nel test VIS a gradino in massa; risposta fisica per periodo e stato |
| MC finito e intervalli | Profilazione MC: bias relativo medio 0,34–0,62% nel test empirico primario del 28 novembre | Solo 2/4 criteri primari di equivalenza della copertura superati; qualificazione complessiva inconcludente |
| Vincoli fisici | Varianze marginali del flusso per 75.593 strati; contratto diagnostico degli input | Covarianze congiunte, contaminazione, asimmetria del fondo, polarizzazione e differenze di efficienza V/H compatibili |

Fonti: [stato scientifico](../../wiki/status.md), [BDT operativo](../../wiki/04-bdt-training.md), [confronto BDT](../../results_test/bdt-asymmetry-20261125/rapporto.md), [qualificazione del 28 novembre](../../results_test/asymmetry-production-qualification-20261128/rapporto.md), [vincoli e identificabilità](../../results_test/asymmetry-production-qualification-20261128/constraints/report.md). Le percentuali appartengono a prove e popolazioni diverse: non sono un'incertezza totale della misura.

Il grafo locale del 19 novembre è stato consultato solo come indice storico. Le descrizioni operative qui riportate sono state controllate sui file correnti. Il repository contiene altre modifiche in corso; questo piano non ne cambia lo stato.

## 2. Significato dei tre filoni

### Fondo residuo: quantità, forma e distorsione

Dopo tutti i tagli, alcuni candidati possono provenire da altre reazioni o combinazioni spurie. Occorre stimare quanti entrano nella regione del segnale e come si distribuiscono in energia, masse, angolo e stato di polarizzazione. Le numerosità dei campioni generati non determinano le abbondanze fisiche nei dati.

Nel modello semplificato di miscela, con risposta e pesi di esposizione compatibili,

`Σ_obs = (1 − f) Σ_sig + f Σ_bkg`, quindi `Σ_sig = (Σ_obs − f Σ_bkg)/(1 − f)`.

Qui `f = B/(S+B)` è la frazione di fondo selezionato. Con f=0,10, Σ_bkg=0 e Σ_sig=0,50 si osserva 0,45: esempio didattico, non stima GRAAL. Se il fondo è asimmetrico può anche creare un segnale apparente o cambiarne il segno. La formula non sostituisce un modello differenziale quando composizione o risposta dipendono da angolo e stato.

La misura deve vincolare sia f sia Σ_bkg, compresa la correlazione con Σ_obs. Sideband significa regione laterale alle masse del segnale, utile come controllo soltanto dopo aver verificato contaminazione di segnale e trasferibilità verso la regione nominale. Fondi con picchi simili al segnale richiedono controlli o template specifici. Un evento del vero canale ricostruito con pairing errato va classificato coerentemente: normalmente contribuisce alla risposta del segnale, senza essere contato di nuovo come reazione di fondo.

### Risposta e accettanza: cosa perdiamo e cosa deformiamo

L'accettanza/efficienza complessiva descrive la probabilità che un evento vero attraversi geometria, trigger, rivelazione, ricostruzione e selezione. La risposta descrive anche come energia, massa e angolo veri si trasformano in quantità ricostruite, includendo migrazioni e pairing.

Per un campione non pesato, `ε_j = N_selezionati,vero j / N_generati,vero j`. Una matrice `R_ij = P(ricostruito nel bin i e selezionato | vero nel bin j)` ha somma di colonna ε_j; una matrice condizionata alla sola selezione è un oggetto diverso. Con pesi servono denominatori coerenti e trattamento della statistica MC, non una formula binomiale applicata ai conteggi pesati.

Per Σ, un'accettanza comune a V/H può cancellarsi sotto precise ipotesi e a condizioni cinematiche/esposizioni compatibili. Risoluzione angolare, migrazioni, integrazione di composizioni diverse e differenze V/H possono comunque attenuare o falsare l'ampiezza. Servono iniezioni non nulle e variabili in cinematica oltre al controllo a zero. Per una misura in bin veri va inoltre definita la distribuzione con cui Σ è mediata nel bin: la media del campione selezionato non coincide automaticamente con quella fisica.

### Sistematiche e covarianze: incertezza della procedura completa

Le sorgenti comprendono fondo, calibrazione energetica, risposta del rivelatore, flusso, polarizzazione, selezione, binning e metodo di inferenza. La statistica finita del MC e dei controlli è distinta dalla modellizzazione fisica, anche quando entrambe entrano nel bilancio finale.

La matrice `C_ij = Cov(Σ_i, Σ_j)` descrive quali risultati si muovono insieme. Gli stessi eventi alimentano tutte e tre le proiezioni; flusso, polarizzazione, template e calibrazioni possono essere condivisi fra bin e periodi. Per un confronto appaiato, `Cov(A−B) = C_A + C_B − C_AB − C_ABᵀ`.

Somma in quadratura delle sole barre ignora queste relazioni. La forma locale `C_Σ = J C_input Jᵀ` richiede tutti i blocchi pertinenti, incluso l'overlap dati/controlli; vicino a limiti fisici o con forte non linearità servono likelihood e verifica degli intervalli. Uno spostamento fra due metodi non è automaticamente una sistematica indipendente; una correzione non coincide con la propria incertezza.

## 3. Approccio proposto e alternative

1. **Controlli sui dati e MC vincolato — proposta iniziale.** Riutilizzare sideband, controlli di massa e canali MC per misurare composizione e trasferimento, quindi collegarli alla risposta applicabile. Riduce la dipendenza da normalizzazioni assolute dei canali, ma richiede verifica delle correlazioni fra masse, angoli e stato e dei fondi con picchi.
2. **Normalizzazione MC assoluta per canale.** Utile come controllo incrociato quando sono disponibili sezioni d'urto, branching ratio, luminosità/esposizione ed efficienze coerenti. I conteggi generati attuali non bastano a sceglierla come riferimento.
3. **Fit congiunto di discriminanti, angoli e risposta.** Necessario se le fattorizzazioni o il trasferimento dalle sideband falliscono. Richiede controlli identificanti e validazione degli intervalli; aumentare i parametri senza nuovi vincoli non risolve le degenerazioni. Valutarlo dopo l'audit, estendendo i proprietari esistenti.

Il percorso è stato autorizzato dall'utente il 1 dicembre 2026. Il registro delle sorgenti e delle correlazioni parte subito; la composizione finale della covarianza dipende dai risultati dei filoni fondo e risposta. L'autorizzazione a eseguire il lavoro non converte ipotesi o tolleranze diagnostiche in vincoli fisici misurati.

## 4. Invarianti

- Congelare riferimenti e hash dei bundle Stage 1, soglie, ordine delle 26 feature e tagli per periodo. Le variazioni diagnostiche restano prodotti separati, non nuovi ottimi scelti osservando Σ.
- Conservare schema 2 / `pairing_missing_mass`, domini UV 1,10–1,50 GeV e VIS 0,9313–1,10 GeV, universo dei run e politica `paired_pol_independent_brem`, compresi strati esposti con zero eventi.
- Mantenere `pair_sum` come riferimento corrente; `complementary` e forward folding restano candidati dichiarati. L'opzione angolare non abilita la calibrazione diagnostica.
- Conservare convenzioni ratio/likelihood, best binning 8/12/16 e divisori 0,9003 / 0,9549 / 0,9745 applicati una sola volta al ratio; nessun divisore alla likelihood. Qualificare anche la selezione adattiva del binning.
- Non scegliere metodo, tagli o bin in base all'accordo con Ajaka o al valore finale desiderato. Valutare i criteri su controlli e simulazioni dichiarati.
- Preservare input grezzi, coorte immutabile UV+VIS, origini MC, bundle, output storici e campagne attive. Stage 09 resta inattivo.
- Nuove diagnosi in radici esplicite sotto `results_test/`; nuovi risultati di produzione solo dopo qualificazione. Nuovi calcoli diagnostici hanno pilot e budget congelati; nessuna campagna di training o produzione remota viene avviata implicitamente.

## 5. Sequenza operativa e criteri di chiusura

### P0 — Congelare domanda fisica e inventario compatibile

**Scopo:** stabilire cosa misuriamo e quali controlli possono sostenerlo, prima di rifare elaborazioni.

- [x] Definire target e regola di qualificazione sotto delega: media fisica nei bin veri, tre proiezioni `pair_sum`, bordi esistenti; bin non identificabili o non supportati non diventano punti pubblicabili. [Contratto scelto](../../results_test/post-bdt-target-transfer-20261202/target/contract.md). Il registro esatto del futuro nominale va congelato prima delle prove di copertura.
- [x] Inventariare ricostruiti nominali del confronto del 25 novembre, sideband disponibili, MC di segnale/fondo e flussi calibrati: percorso, hash, evento/origine, periodo/stato, selezione, risposta, supporto e overlap. [Inventario e limiti della ricerca](../../results_test/post-bdt-physics-20261201/inventory/report.md); gli identificatori assenti restano lacune esplicite.
- [x] Separare file presenti, prodotti ancora da ricostruire e vincoli fisici realmente mancanti. Il solo audit locale non provava l'assenza negli archivi remoti; successivamente il proprietario ha confermato che ulteriori controlli non sono disponibili. Non ripetere la stessa ricerca come prerequisito. [Mappa di disponibilità storica](../../results_test/post-bdt-physics-20261201/inventory/input-readiness.csv).
- [ ] Confrontare origini con training, sviluppo e studi già svolti; una divisione disgiunta degli stessi eventi non crea nuove origini fisiche indipendenti.
- [x] Fissare criteri prospettici sotto delega: budget complessivo `min(0,05;0,25*s_event)`, intervalli finali 95% puntuali e limite inferiore MC 95% sulla copertura ≥93%; precisione prospettica della stima ±2 punti. [Significato e dimensionamento](../../results_test/post-bdt-target-transfer-20261202/target/contract.md). Nessuna qualificazione retroattiva delle prove storiche.

**Output:** inventario con stati e motivazioni; definizione della misura; registro iniziale dei nuisance con sorgente, unità, ambito e correlazioni note/ignote. **Chiusura:** ogni input obbligatorio ha un'identità verificabile o una lacuna esplicita con azione necessaria. Non richiede aver già colmato tutte le lacune.

Riutilizzare il [contratto fisico diagnostico](../../results_test/asymmetry-production-qualification-20261128/constraints/input-contract.json) come lista di requisiti, non certificato generico: include la convenzione `complementary` pη della campagna precedente. Un futuro contratto per tre proiezioni e diversa politica azimutale va versionato senza riscrivere quello storico.

### P1 — Misurare il fondo residuo e il trasferimento alle regioni nominali

**Dipendenza:** P0; partire da controlli locali compatibili e un sottoinsieme rappresentativo con statistica sufficiente, scelto prima di guardare l'effetto sulla Σ.

- [ ] Esaminare distribuzioni congiunte di mγγ per η/π⁰, massa mancante, energia, massa della coppia, azimut e stato; distinguere reazioni di fondo, combinazioni e migrazioni del segnale.
- [ ] Valutare purezza delle sideband, leakage del segnale, fondi con picchi e correlazioni tra le tre masse. Il controllo software di leakage al 5% non dimostra da solo la validità del trasferimento fisico.
- [ ] Stimare f nella regione nominale e il suo ambito di condivisione fra bin/periodi. Verificare la sufficienza dell'attuale parametrizzazione per sola energia; estenderla solo dove la dipendenza fisica lo richiede e i controlli la vincolano.
- [ ] Misurare o vincolare la distribuzione angolare del fondo e Σ_bkg; verificare trasferimento sideband→segnale per stato e cinematica. Un Σ_bkg non misurato resta non vincolato, non diventa zero.
- [ ] Chiudere miscele con composizione nota e varianti delle forme: bias su Σ, incertezza di f e Σ_bkg, overlap con i dati, sensibilità alle finestre e stabilità del risultato.

**Output:** frazioni/forme del fondo, vincoli congiunti e mappe dello spostamento atteso di Σ; elenco dei bin non identificabili. **Chiusura:** modello di contaminazione compatibile e test di trasferimento entro criteri predefiniti; altrimenti specificare quale controllo aggiuntivo serve.

### P2 — Qualificare accettanza, risposta e migrazioni

**Dipendenza:** P0. Può progredire accanto a P1; la verifica sui dati deve usare il suo modello di fondo o mantenerne esplicita l'incertezza.

- [ ] Costruire efficienze e risposta con denominatori di tutte le origini generate pertinenti, incluse perdite e fallimenti; registrare pesi e incertezza MC.
- [ ] Separare profilo, periodo e stato. Per VIS verificare risposta applicabile: i 5.000 eventi freschi già elaborati usano riferimento UV 1321 e non qualificano il trasferimento VIS/VH.
- [ ] Verificare mappatura continua energia–strip, supporto esposto, direzioni/energie dei fotoni, pairing e dipendenze in massa/energia/azimut. Un bin senza MC non equivale a efficienza reale zero.
- [ ] Verificare la dipendenza dalla distribuzione non polarizzata del segnale: popolazione del Dalitz, angoli e correlazioni nelle variabili integrate. Una risposta proiettata da spazio delle fasi può chiudere sul proprio generatore e restare inadeguata ai dati. Usare distribuzioni alternative o ripesature multidimensionali fisicamente motivate, vincolate da controlli con fondo trattato e overlap dichiarato; verificarle su campioni separati, senza inventare supporto nelle regioni MC vuote. Propagare l'incertezza della ripesatura e la dipendenza residua dal modello.
- [ ] Vincolare differenze di efficienza V/H con controlli identificanti. BREM è un controllo supplementare quando misurato; da solo non certifica la risposta relativa V/H in condizioni diverse.
- [ ] Eseguire closure a Σ=0, valori positivi/negativi e forme variabili in massa ed energia, con verifica su origini separate e risposta/esposizioni realistiche. Conservare falsi positivi, migrazioni e celle non supportate.
- [ ] Dimensionare eventuale MC aggiuntivo dall'incertezza su Σ e dal costo del contributo dominante. Il 20–33% di errore sull'efficienza del raro fondo UV η2π⁰ non è automaticamente l'errore della misura. Verificare compatibilità prima di riusare i vecchi trasporti.

**Output:** risposta con provenienza, efficienze, migrazioni e covarianza/likelihood di calibrazione; mappa di validità per periodo/bin. **Chiusura:** applicabilità fisica e recupero non nullo entro tolleranza nelle regioni dichiarate; controlli insufficienti restano tali.

### P3 — Qualificare inferenza e intervalli con fondo e risposta incerti

**Dipendenza:** input di P1/P2 qualificati o scenari diagnostici esplicitamente separati.

- [ ] Integrare separatamente le rese V/H con flussi e polarizzazioni misurati; mantenere positività, dominio fisico e identità dei bin. Controllare identificabilità prima di aumentare la complessità del fit.
- [ ] Riprendere il prototipo di profilazione MC del 28 novembre come candidato; preservare il suo esito inconcludente e verificare ogni estensione a esposizioni/fondi reali con prove nuove.
- [ ] Separare MC di sviluppo e validazione; congelare scenari, semi, numero di repliche e regole d'arresto prima dei risultati di qualificazione. Scegliere numero di repliche dalla precisione sulla copertura, non da una cifra standard.
- [ ] Misurare bias, disponibilità degli intervalli e copertura ai livelli dichiarati, incluse celle sparse e limiti fisici. Conservare fallimenti e non identificabilità nei denominatori; nessuna eliminazione delle repliche sfavorevoli.

**Output:** protocollo congelato e rapporto di qualificazione con ambito preciso. **Chiusura:** passano criteri numerici, di bias e copertura; un risultato inconcludente non autorizza promozione.

### P4 — Completare bilancio delle incertezze e covarianze

**Dipendenza:** registro avviato in P0; propagazione finale dopo P1–P3.

- [x] Consegnare statistica condizionale condivisa intra-file fra tre proiezioni e due estimatori, con esposizione fissata, disponibilità e precisione Monte Carlo; propagare separatamente i primitivi di flusso sotto ipotesi dichiarate. [Secondo ciclo e limiti](../../results_test/post-bdt-constraints-20261201/report.md). Non chiude la covarianza fisica totale o quella fra archivi.
- [x] Recuperare covarianza condizionale dei fit energia–strip conservati e mapparla agli strati esposti; quantificare requisiti dei controlli dalle sensibilità già disponibili. [Terzo ciclo](../../results_test/post-bdt-calibration-20261202/report.md). Restano non misurate le componenti fisiche comuni di energia/P, le dipendenze fra fit e la migrazione indotta dalla variazione degli assi.
- [ ] Per ogni sorgente dichiarare vincolo misurato o variazione giustificata, categorie statistica/modello, correlazioni per bin/periodo/proiezione, overlap e proprietario scientifico.
- [ ] Includere fondo e suo trasferimento, scala/energia della polarizzazione, bilanciamento/calibrazione del flusso, risposta V/H, risoluzioni/scale energetiche, MC finito, soglia BDT congelata e sue variazioni diagnostiche, pairing/tagli, binning e stabilità per periodo.
- [ ] Includere la dipendenza della risposta e delle medie nei bin dalla distribuzione fisica del segnale, con correlazioni e incertezza delle eventuali ripesature determinate in P2.
- [ ] Distinguere confronti fra estimatori e selezioni dalla loro fluttuazione statistica comune; evitare doppio conteggio di correzione del fondo, errore della frazione e variazione del template.
- [ ] Costruire propagazione congiunta fra tre proiezioni, periodi e controlli appaiati. Riutilizzare bootstrap per run per la domanda di stabilità a blocchi; non sommarlo alla statistica del fit se misura la stessa fluttuazione e non promuoverlo a modello evento/Poisson senza verifica.
- [ ] Verificare identità/ordine dei punti, simmetria, semidefinitezza positiva, rango, stabilità numerica e ricomposizione dei periodi. Per sorgenti condivise includere covarianze incrociate; indipendenza va motivata.
- [ ] Verificare gli intervalli del risultato congiunto includendo nuisance correlati; fonti non valutate e correlazioni ignote non diventano zeri.

**Output:** risultati con errori/intervalli, matrici statistiche e componenti fisiche con modello di correlazione, covarianza congiunta o likelihood riusabile, registro di completezza. **Chiusura:** ogni sorgente rilevante è misurata, limitata con evidenza o dichiarata limitante; totale riproducibile senza doppio conteggio.

### P5 — Revisione fisica e consegna

- [x] Revisione indipendente dei controlli diagnostici eseguiti, identità degli input, significato dei target, copertura e riproducibilità: [T1–T3](../../results_test/post-bdt-physics-20261201/review/wave-a-report.md) e [T4/T5/sintesi](../../results_test/post-bdt-physics-20261201/review/final-report.md). Non sostituisce la revisione della futura misura fisica.
- [ ] Pubblicare risultati solo nel dominio qualificato; riportare esclusioni e limiti senza riempire bin non stimabili.
- [ ] Integrare eventuali nuovi metodi nei proprietari correnti solo dopo qualificazione e verifiche dei confini interessati; aggiornare la documentazione attiva e conservare le evidenze necessarie.

## 6. Codice esistente da riutilizzare

| Responsabilità | Proprietario corrente | Limite da affrontare |
|---|---|---|
| Regionizzazione e fit delle frazioni | [extraction_background.py](../../08_observable_extraction/extraction_background.py) | Template di fondo fattorizzato e f per energia: validità fisica e trasferimento da dimostrare |
| Correzione con covarianza congiunta | [core/background.py](../../08_observable_extraction/core/background.py) | Helper già presente; il percorso ordinario usa ancora propagazione indipendente e simmetrizza gli intervalli |
| Bootstrap appaiato, covarianze e differenze | [core/systematics.py](../../08_observable_extraction/core/systematics.py) | Bootstrap per run diagnostico; non include automaticamente ogni componente statistica o fisica |
| Inventario e orchestrazione incertezze | [extraction_systematics.py](../../08_observable_extraction/extraction_systematics.py) | `final_inference="suspended"`; variazioni di rango uno e correlazioni non tutte qualificate |
| Inferenza MC finita candidata | [inference.py diagnostico](../../results_test/asymmetry-production-qualification-20261128/inference.py) | Non è motore di produzione; ambito empirico limitato e copertura inconcludente |
| Identità dei punti e prodotti | [root_output.py](../../08_observable_extraction/io/root_output.py) | Conservare policy azimutale, selezione, periodi e ordine delle matrici |

Non creare un secondo motore di sideband o di covarianza. Prima individuare se manca evidenza fisica, un collegamento fra componenti già presenti o un nuovo comportamento realmente necessario. Test scientifici pertinenti già mantenuti: [background](../../08_observable_extraction/tests/test_background.py), [systematics](../../08_observable_extraction/tests/test_systematics.py), [period extraction](../../08_observable_extraction/tests/test_period_extraction.py), [ROOT output](../../08_observable_extraction/tests/test_root_output.py).

## 7. Stato di accettabilità e dipendenze residue

**Inventario e controlli locali consegnati:** la [prima campagna](../../results_test/post-bdt-physics-20261201/report.md) identifica gli input e i limiti. Il [secondo ciclo](../../results_test/post-bdt-constraints-20261201/report.md) aggiunge fit congiunti del fondo e controlli fuori campione, fattori del flusso propagati e statistica condivisa delle proiezioni. I modelli del fondo provati non superano i controlli; nuovi fit sugli stessi input non valgono automaticamente come normalizzazione fisica.

**Vincoli fisici ancora necessari:** controllo indipendente dei canali con picchi/forma simile al segnale e del loro trasporto nominale/angolare; risposta di segnale e fondo applicabile ai periodi UV/VIS e agli stati V/H, con denominatori e popolazione fisica; calibrazione congiunta di energia/P e monitor. Ogni eventuale nuovo input deve dichiarare popolazione, selezione, stato, provenienza e correlazioni con i dati già usati. Il proprietario ha confermato l'assenza di ulteriori controlli: queste sono dipendenze scientifiche non soddisfatte, non nuove richieste degli stessi archivi. Il pilot dell'inferenza fisica e la verifica di copertura dipendono dall'identificazione del modello. Le sensibilità e i blocchi condizionali già prodotti dimensionano la precisione rispetto al budget ora scelto.

**Decisioni fissate sotto delega:** media fisica nei bin veri, budget complessivo `min(0,05;0,25*s_event)`, intervalli finali richiesti al 95% puntuale, limite inferiore monolaterale Monte Carlo al 95% della copertura ≥93%; bin non qualificabili non pubblicabili. Il [contratto prospettico](../../results_test/post-bdt-target-transfer-20261202/target/contract.md) conserva queste scelte e il dimensionamento condizionato al registro storico. Prima della futura prova va congelato il registro corrente effettivo e ricalcolata la molteplicità. Il vecchio dimensionamento empirico `complementary`/pη non qualifica `pair_sum` sulle tre proiezioni; nessun dimensionamento dimostra copertura.

**Criterio di consegna:** gli esiti diagnostici possono essere accettati nei loro ambiti; non si dichiara accettabile la misura fisica quando fondo, risposta relativa V/H, popolazione e covarianza totale non sono identificati. Più eventi o ulteriori rifit delle stesse ipotesi non rimuovono queste degenerazioni. Nuova inferenza fisica solo dopo vincoli identificanti e validazione della risposta applicabile; nessuna soglia viene allargata per ottenere un PASS.

Per ogni esecuzione successiva usare una radice dedicata `results_test/post-bdt-<tema>-<data>/`, con bytecode disattivato, `TMPDIR`/`MPLCONFIGDIR` assoluti e directory pytest esplicite. Prima di nuovi lavori pesanti verificare CPU/GPU/RAM e carichi concorrenti, misurare un pilot e rispettare le allocazioni attive. Conservare manifest, statistiche sufficienti, log e grafici finali; eliminare temporanei dopo aver verificato che nessun job li usi. Al completamento trasferire conclusioni permanenti nella wiki e ritirare il piano operativo secondo la politica del repository.
