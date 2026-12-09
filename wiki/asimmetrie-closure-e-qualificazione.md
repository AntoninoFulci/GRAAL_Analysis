# Dalla verifica a zero alla misura delle asimmetrie: lavoro svolto, risultati e limiti

**Stato delle verifiche: 28 novembre 2026.**

Questo documento ricostruisce il percorso seguito per verificare e migliorare la misura dell’asimmetria di fascio nell’analisi GRAAL. GRAAL è il nome dell’esperimento di fotoproduzione a cui appartengono i dati. Il testo parte dalle quantità fisiche e dai concetti statistici necessari, poi descrive gli esperimenti numerici, i risultati e ciò che manca prima dell’uso scientifico ordinario.

Il lavoro nasce da una domanda concreta: **se sappiamo quale asimmetria è presente negli eventi simulati, la nostra catena di analisi riesce a ritrovarla dopo simulazione del rivelatore, ricostruzione e selezione?**

Abbiamo prima verificato il caso di asimmetria nulla. Abbiamo poi studiato perché un’asimmetria diversa da zero venisse recuperata con ampiezza ridotta. Infine abbiamo controllato anche l’affidabilità degli intervalli di confidenza, cioè delle barre d’errore associate alla misura.

Le sezioni 1–4 introducono il problema; le sezioni 5–12 spiegano diagnosi e metodi; le sezioni 13–18 presentano risultati, qualificazione fisica e stato del software. Le fonti originali sono raccolte alla fine. Le formule aiutano a precisare i concetti, ma ogni formula è accompagnata da una spiegazione.

## 1. Quale processo fisico stiamo studiando

Il processo di interesse è:

$$
\gamma p \longrightarrow p\eta\pi^0.
$$

I simboli indicano:

- **γ, gamma:** un fotone, cioè una particella di luce. Nel membro sinistro della reazione è il fotone incidente del fascio.
- **p:** un protone. A sinistra appartiene al bersaglio; a destra è il protone dello stato finale.
- **η, eta:** un mesone eta.
- **π⁰, pi greco zero:** un pione neutro.

Eta e pione appartengono alla famiglia dei **mesoni**, particelle composte da un quark e un antiquark. Per comprendere i controlli descritti qui basta sapere che li ricostruiamo attraverso i fotoni prodotti nei loro decadimenti.

Nel canale analizzato, eta e pione neutro decadono ciascuno in due fotoni. La ricostruzione deve quindi riconoscere il protone e associare correttamente quattro fotoni alle due particelle madri. L’associazione dei fotoni alle coppie viene chiamata **pairing**, termine inglese per “accoppiamento”.

Un **evento** è una singola interazione candidata, con le informazioni registrate o simulate. La **ricostruzione** trasforma i segnali del rivelatore in stime di energie, direzioni e identità delle particelle. La **selezione** applica requisiti agli eventi per ottenere un campione adatto all’analisi.

Studiamo anche tre sistemi di due particelle: pη, pπ⁰ e ηπ⁰. Per ciascun sistema possiamo calcolare massa e direzione del momento totale. La **massa invariante** di una coppia combina energie e quantità di moto delle due particelle ed è indipendente dal sistema di riferimento scelto. Non va confusa con la massa di una singola particella.

### 1.1 Azimut e momento trasverso

Prendiamo l’asse z lungo il fascio incidente. Il **momento trasverso**, indicato con pT, è la parte della quantità di moto nel piano perpendicolare al fascio. Le sue componenti sono px e py.

L’**angolo azimutale**, indicato con φ, descrive la direzione nel piano trasverso. Per un vettore con componenti px e py si ricava dalla funzione geometrica `atan2(py, px)`, che identifica il quadrante corretto.

Questa direzione può essere ricostruita male anche quando altri aspetti dell’evento, come le masse delle particelle, appaiono ragionevoli. In particolare, un vettore trasverso molto piccolo ha una direzione fragile: una piccola perturbazione delle componenti può ruotarlo molto.

### 1.2 Polarizzazione e asimmetria Σ

La **polarizzazione lineare** descrive l’orientamento preferenziale del campo elettrico dei fotoni. Nell’analisi confrontiamo due orientamenti, verticale e orizzontale, abbreviati **V** e **H** dall’inglese *vertical* e *horizontal*. I prodotti sperimentali li identificano anche come **POL1**, verticale, e **POL2**, orizzontale.

Il **grado di polarizzazione**, indicato con P, misura quanto il fascio è polarizzato: P=0 corrisponde all’assenza di polarizzazione lineare netta, P=1 a polarizzazione completa. Nei controlli bilanciati descritti qui usiamo P=0,7 per entrambi gli stati.

L’**asimmetria di fascio**, indicata con Σ e letta “sigma”, è una quantità adimensionale che descrive una modulazione della distribuzione angolare legata alla polarizzazione. Il modello considerato limita Σ all’intervallo da −1 a +1. La modulazione rilevante contiene cos(2φ): per questo una rotazione di 180 gradi lascia invariato il termine angolare.

Nel controllo semplificato con uguali esposizioni e risposta del rivelatore comune ai due stati, la convenzione di segno usata nelle iniezioni è:

$$
\Pr(V\mid\phi_{\mathrm{vero}})
=\frac{1+P\Sigma\cos(2\phi_{\mathrm{vero}})}{2}.
$$

Qui `Pr` significa probabilità e φ vero è l’angolo prima delle imperfezioni della misura. La probabilità dello stato H è il complemento a uno. La formula specifica la convenzione del controllo; non autorizza a cambiare segni o definizioni angolari nelle altre parti dell’analisi.

Con Σ=0, questa probabilità vale 1/2: in tale controllo lo stato assegnato non dipende dall’angolo. Con Σ diverso da zero compare invece una modulazione nota.

**Σ=0 non significa che il rivelatore debba osservare una distribuzione azimutale piatta.** Il rivelatore può avere una propria accettanza angolare, cioè una probabilità di osservare un evento diversa a seconda della direzione. Il test nullo verifica che tale accettanza comune non diventi una falsa differenza fra V e H.

## 2. Simulazione, classificatore e campioni

### 2.1 Monte Carlo, verità simulata e Geant4

Una simulazione **Monte Carlo**, abbreviata **MC**, usa estrazioni casuali per generare eventi e descriverne evoluzione e misura. Nel nostro lavoro permette di conoscere sia le caratteristiche iniziali dell’evento sia le quantità ricostruite dopo la risposta del rivelatore.

La **verità simulata**, spesso chiamata *truth*, contiene le quantità note nella simulazione prima degli errori di ricostruzione. Nei dati sperimentali questa informazione non è disponibile. Usarla per verificare un algoritmo è lecito; usarla come se fosse un dato misurato nella futura analisi sperimentale non lo sarebbe.

**Geant4** è il programma di simulazione del trasporto delle particelle e delle loro interazioni con materiali e geometria del rivelatore. Il nome “SpazioFasi+Geant4” distingue la configurazione di addestramento usata nel progetto: generazione nello spazio delle fasi associata alla simulazione del rivelatore. Lo **spazio delle fasi** è l’insieme delle configurazioni cinematiche possibili; generare eventi in questo spazio non equivale, da solo, a riprodurre ogni dettaglio della dinamica fisica reale.

Queste verifiche non costituiscono un nuovo addestramento del classificatore e non certificano automaticamente l’intera simulazione Geant4.

### 2.2 Che cos’è il BDT

**BDT** significa *Boosted Decision Trees*, cioè alberi decisionali combinati mediante un processo di apprendimento chiamato *boosting*. È un classificatore che usa più caratteristiche ricostruite degli eventi per attribuire un punteggio e aiutare a distinguere il segnale dai fondi.

Il **segnale** è il processo fisico che vogliamo misurare. Il **fondo** comprende altri processi o combinazioni ricostruite che possono superare la selezione pur non appartenendo al segnale desiderato.

Nel progetto, il BDT del primo stadio usa un ordine fissato di 26 caratteristiche, dette anche *feature*. Una soglia sul punteggio stabilisce se un evento supera il filtro. “Modello congelato” significa che modello, caratteristiche e soglia restano fissati durante il confronto: non vengono ritoccati dopo aver visto la chiusura.

Nel primo test, **prima/dopo BDT** significa confronto a parità degli altri tagli finali. Non confrontiamo un campione iniziale quasi non selezionato con un campione finale molto diverso. Questa scelta permette di isolare l’effetto aggiuntivo del filtro BDT nel dominio analizzato.

### 2.3 Che cosa indicano UV e VIS

**UV** significa ultravioletto; **VIS** indica il visibile. Nel progetto sono le etichette dei due profili di fascio e acquisizione. Non indicano due algoritmi statistici diversi, ma campioni con condizioni ed energie proprie.

Gli intervalli energetici nominali qui rilevanti sono circa 1,10–1,50 **GeV** per UV e 0,9313–1,10 GeV per VIS. GeV significa *gigaelettronvolt*, un’unità di energia pari a un miliardo di elettronvolt. Quando si esprimono anche momenti con questa unità si adotta la convenzione usuale della fisica delle particelle in cui la velocità della luce c è posta uguale a uno.

Una risposta del rivelatore verificata per un profilo non diventa automaticamente valida per l’altro. Contano periodo, energia, configurazione del rivelatore e condizioni di acquisizione.

### 2.4 Origini, campioni separati e riuso

Un’**origine** identifica l’interazione iniziale generata. Riassegnare la polarizzazione o ripetere una risposta strumentale dello stesso evento non crea una nuova origine fisica.

Uno **split** è una divisione del campione in sottoinsiemi. Un sottoinsieme *held-out* è tenuto fuori da un determinato adattamento e usato per verificarlo. Questo evita di verificare un modello sugli stessi eventi con cui lo si è calibrato, ma non rende il sottoinsieme nuovo rispetto a ogni precedente attività di sviluppo.

Questa distinzione è essenziale: possiamo avere metà disgiunte per origine e tuttavia appartenenti a un corpus già studiato. Abbiamo mantenuto esplicito questo limite nei risultati.

## 3. Che cosa significa fare un closure test

Un **closure test**, o test di chiusura, parte da un valore noto della quantità fisica, attraversa la catena di analisi e controlla se il valore estratto torna a quello iniziale entro criteri dichiarati.

Nel nostro caso **iniettare Σ** significa generare le etichette sintetiche V/H usando l’angolo vero e un valore scelto di Σ. Successivamente il fit, cioè l’adattamento statistico del modello ai dati, usa soltanto le informazioni previste per l’analisi.

Abbiamo distinto tre domande:

1. **Chiusura nulla:** imponendo Σ=0, compare un’asimmetria artificiale?
2. **Risposta in ampiezza:** imponendo Σ=+0,5 oppure −0,5, recuperiamo la giusta grandezza e il giusto segno?
3. **Affidabilità degli intervalli:** gli intervalli di confidenza contengono il valore vero con la frequenza attesa?

Le tre verifiche non sono equivalenti. Una procedura che restituisse sempre zero supererebbe una verifica molto limitata del solo valore medio nullo, ma fallirebbe completamente la risposta a un segnale non nullo.

### 3.1 Integrato e differenziale

Un risultato **integrato** riassume tutto il dominio selezionato. Un risultato **differenziale** considera separatamente intervalli di energia, massa o altre variabili cinematiche.

Un **bin** è uno di questi intervalli. Una **cella** può combinare più suddivisioni, per esempio un intervallo azimutale e una regione di massa. Una cella senza eventi simulati adeguati è priva di **supporto**: manca l’informazione necessaria per stimarne la risposta.

Un integrale corretto può nascondere errori locali di segno opposto che si compensano. Per questo il successo integrato non qualifica tutte le celle differenziali. Una cella non stimabile viene dichiarata tale; non viene riempita con un falso valore zero.

### 3.2 Controlli attesi e pseudo-esperimenti

Un **controllo atteso** usa le probabilità o i conteggi medi previsti dal modello, senza aggiungere una particolare fluttuazione casuale dei dati. Serve a verificare algebra, convenzioni e risposta deterministica.

Uno **pseudo-esperimento** è invece un campione sintetico estratto casualmente secondo un modello dichiarato. Ripetendolo molte volte osserviamo quanto oscillano le stime e quante volte i relativi intervalli contengono il valore iniettato.

Una singola stima vicina a zero non basta per qualificare una procedura. Un insieme di pseudo-esperimenti consente una verifica più precisa, ma la conclusione resta condizionata al modello con cui sono stati generati.

## 4. Come leggere errori, bias e copertura

### 4.1 Bias e perdita di ampiezza

Indichiamo con Σ vero il valore iniettato e con Σ stimato il risultato di un fit. Il **bias**, o distorsione sistematica dello stimatore, è la differenza fra la media delle stime ripetute e il valore vero:

$$
b=\operatorname{media}(\widehat{\Sigma})-\Sigma_{\mathrm{vero}}.
$$

Il cappello sopra Σ indica una stima. Se il valore vero è 0,5 e la media restituita è 0,44, il bias è −0,06. La perdita relativa di ampiezza è 0,06/0,5=12%.

In alcune figure e nei file tecnici il parametro del fit è indicato con **θ**, letto “theta”: in quei contesti rappresenta Σ, oppure l’insieme dei valori di Σ nelle diverse regioni. Non indica un ulteriore angolo misurato.

Il **bias relativo assoluto** usa il valore assoluto della differenza e del riferimento. È utile per confrontare i due segni ±0,5, ma non si può usare dividendo per Σ=0. Al nullo si esaminano scostamento assoluto e sua incertezza.

Dire “bias sotto l’1%” non significa che ogni singola misura abbia precisione migliore dell’1%. Una media di molte misure può essere molto vicina al valore vero anche quando le singole misure fluttuano sensibilmente.

### 4.2 Errore del singolo fit ed errore della media

La **deviazione standard** descrive la dispersione delle stime fra pseudo-esperimenti. L’**errore Monte Carlo della media**, abbreviato **MCSE** dall’inglese *Monte Carlo Standard Error*, descrive invece quanto precisamente abbiamo stimato la loro media usando un numero finito di repliche.

Con R repliche indipendenti e deviazione standard s, il MCSE della media è circa s/√R. Non è l’errore del singolo evento, non è l’errore di un singolo fit e non comprende automaticamente tutte le incertezze del rivelatore.

Per esempio, una media scritta come 0,0084 ± 0,0040 MCSE può derivare da stime individuali molto più disperse. Aumentare il numero di repliche riduce l’incertezza con cui misuriamo quella media; non aggiunge nuovi eventi fisici alla simulazione di base.

### 4.3 Intervallo di confidenza e copertura

Un **intervallo di confidenza** è prodotto da una procedura statistica con una frequenza di copertura dichiarata. Nel significato frequentista usato qui, un intervallo nominale al 68,27% dovrebbe contenere il valore vero in circa il 68,27% delle ripetizioni dell’esperimento, quando valgono le ipotesi del modello.

La **copertura** è la frazione di pseudo-esperimenti in cui ciò accade. È distinta dal bias: possiamo ottenere una stima centrale corretta con intervalli troppo stretti, oppure intervalli larghi che coprono spesso pur con una stima centrale distorta.

Anche la copertura misurata ha incertezza. Osservare il 66% su 200 repliche è meno preciso che osservarlo su 2.000. Per questo abbiamo costruito un intervallo anche sulla percentuale di copertura, oltre agli intervalli dei singoli fit.

### 4.4 Tre sorgenti diverse di incertezza

Nel lavoro abbiamo separato, per quanto possibile:

| Sorgente | Da dove nasce | Che cosa richiede |
|---|---|---|
| Statistica dei dati | Numero finito di eventi misurati o pseudo-dati | Una procedura statistica per il segnale osservato |
| Statistica della risposta MC | Numero finito di eventi usati per calibrare il rivelatore | Propagazione o trattamento esplicito della risposta incerta |
| Differenze fisiche e strumentali | Simulazione non perfettamente rappresentativa, fondo, polarizzazione, condizioni diverse | Misure e controlli fisici applicabili |

Correggere una di queste sorgenti non corregge automaticamente le altre due.

## 5. Prima tappa: Σ=0 prima e dopo il BDT

Il primo controllo ha usato segnale puro, esposizioni bilanciate e risposta comune ai due stati di polarizzazione. **Esposizione** indica qui la quantità di fascio disponibile per ciascuna condizione; bilanciata significa uguale per V e H.

Ogni origine riceveva una sola etichetta sintetica V/H, condivisa dal confronto prima/dopo BDT. Questo è un confronto **appaiato**: gli stessi sorteggi sono usati nei due metodi, evitando di confondere il cambiamento del metodo con una diversa fluttuazione casuale.

I campioni dopo i tagli comuni contenevano:

| Profilo | Prima del filtro BDT | Dopo il filtro BDT | Eventi rimossi dal filtro aggiuntivo |
|---|---:|---:|---:|
| UV | 1.402 | 1.397 | 5 |
| VIS | 4.405 | 4.402 | 3 |

Con 400 riassegnazioni nulle per profilo, il metodo basato sulla verosimiglianza — la funzione che misura quanto i dati sono compatibili con i parametri del modello — ha dato:

| Profilo | Coppia | Media prima BDT ± MCSE | Media dopo BDT ± MCSE |
|---|---|---:|---:|
| UV | ηπ⁰ | −0,00287 ± 0,00247 | −0,00272 ± 0,00247 |
| UV | pπ⁰ | +0,00061 ± 0,00261 | +0,00077 ± 0,00262 |
| UV | pη | +0,00380 ± 0,00249 | +0,00391 ± 0,00247 |
| VIS | ηπ⁰ | −0,00133 ± 0,00148 | −0,00132 ± 0,00148 |
| VIS | pπ⁰ | −0,00008 ± 0,00143 | −0,00009 ± 0,00143 |
| VIS | pη | +0,00189 ± 0,00151 | +0,00190 ± 0,00151 |

Il risultato accettato è: **nel controllo integrato eseguito, Σ=0 ritorna compatibile con zero e non emerge un bias integrato aggiunto dal BDT.**

Controllo nullo originale prima e dopo BDT (local evidence: `results_test/asymmetry-closure-20261125/plots/zero-prima-dopo.png`)

Questo traguardo resta acquisito. Il suo perimetro va però conservato: segnale puro, campioni specifici, esposizioni bilanciate e risposta V/H comune. Non dimostra l’assenza di fondo o di differenze strumentali nei dati reali. Il fatto che il BDT rimuova pochi eventi dopo gli altri tagli non ne misura la capacità di eliminare i fondi.

## 6. Seconda tappa: il nullo funziona, l’ampiezza può ridursi

Passando a Σ=±0,5 è comparsa una **diluizione**, cioè una riduzione dell’ampiezza ricostruita. Nel controllo iniziale VIS pη, per esempio, una media dopo BDT di circa +0,3205 corrispondeva a un’iniezione +0,5. Usando l’angolo vero, la media era invece circa +0,5040.

La perdita era già presente prima del BDT. Questo confronto ha spostato l’attenzione dalla sola selezione alla ricostruzione dell’angolo e al suo uso nel modello statistico.

Se il modello utilizza cos(2φ ricostruito) come se fosse cos(2φ vero), attribuisce alla misura una precisione angolare che non possiede. Le rotazioni casuali tendono a ridurre una modulazione reale. Una modulazione già nulla può invece restare nulla: per questo il successo a Σ=0 non era in contraddizione con la perdita a Σ=±0,5.

## 7. La scelta dell’azimut: che cosa fa `complementary`

La modalità storica `pair_sum`, cioè “somma della coppia”, prende la direzione del momento totale delle due particelle considerate.

La modalità esplicita `--azimuth-policy complementary` usa, per due delle tre coppie, la direzione opposta della particella complementare:

| Sistema osservato | Direzione con `complementary` |
|---|---|
| ηπ⁰ | Opposta al protone ricostruito |
| pη | Opposta al pione neutro ricostruito |
| pπ⁰ | Resta la direzione della somma della coppia |

Per il modello con fascio lungo z e bersaglio fermo, la conservazione del momento trasverso impone:

$$
\mathbf p_T(\text{coppia})=-\mathbf p_T(\text{particella complementare}).
$$

Alla verità simulata le due direzioni coincidono secondo questa relazione; dopo la misura hanno errori diversi. Scegliere un’altra combinazione ricostruita può quindi ridurre la diluizione.

La modifica riguarda **l’angolo usato nell’estrazione**, non le masse, i tagli, il modello BDT o i quadrivettori salvati. Un **quadrivettore** raccoglie energia e tre componenti della quantità di moto di una particella.

L’opzione è stata propagata ai diversi stimatori, confronti, controlli e ricalcoli del framework. Qui **framework** significa l’insieme coordinato di programmi, convenzioni e controlli della catena di analisi. I risultati registrano la scelta angolare, così da impedire confronti involontari fra definizioni incompatibili.

`pair_sum` resta la scelta predefinita. Migliorare alcuni casi integrati non dimostra ancora che l’alternativa sia qualificata per tutte le regioni, gli intervalli e i periodi. Inoltre **attivare `complementary` non attiva le successive calibrazioni diagnostiche della risposta descritte sotto**.

## 8. Da dove veniva il residuo VIS pη del 12,02%

Con `complementary`, il controllo atteso VIS pη restituiva 0,439901 per un’iniezione 0,5: perdita relativa 12,02%. Questo numero appartiene a un controllo atteso successivo, non alla stessa media delle 100 repliche del confronto iniziale a circa 0,3205.

Il pione neutro complementare è comunque ricostruito con precisione finita. Per piccole perturbazioni delle componenti del momento, la variazione dell’azimut è approssimativamente:

$$
\delta\phi\simeq
\frac{p_x\,\delta p_y-p_y\,\delta p_x}{p_T^2}.
$$

Il simbolo δ indica una piccola variazione. Il denominatore mostra perché un piccolo momento trasverso può rendere l’angolo molto sensibile agli errori.

La diagnosi ha trovato:

- Il quarto degli eventi con pT del pione neutro più piccolo contribuiva a circa l’82,63% del deficit integrato.
- Il 5,66% degli eventi con grandi errori azimutali, oltre 30 gradi secondo la convenzione periodica usata, contribuiva al 63,02% del deficit.

I due gruppi si sovrappongono: le percentuali dei contributi non vanno sommate.

### 8.1 Separare energie e direzioni dei fotoni

Abbiamo sostituito, soltanto per diagnosi, alcuni ingredienti ricostruiti con i corrispondenti valori veri. Questi controlli sono spesso detti **oracle**: verifiche con accesso a informazioni perfette che nei dati reali non possiamo conoscere.

| Ingredienti usati nel controllo VIS pη | Σ attesa | Perdita rispetto a 0,5 |
|---|---:|---:|
| Energie e direzioni ricostruite | 0,439901 | 12,02% |
| Energie dei fotoni vere, direzioni ricostruite | 0,457294 | 8,54% |
| Direzioni dei fotoni vere, energie ricostruite | 0,476681 | 4,66% |
| Energie e direzioni vere | 0,500000 | 0% |

Le direzioni hanno il contributo dominante nel campione studiato; le energie relative contribuiscono anch’esse. Gli effetti sono correlati e non additivi.

Una riscalatura uguale di tutte le energie moltiplica il momento risultante per un fattore comune, senza cambiarne la direzione. Non può quindi correggere questo errore azimutale. Modificare le energie relative dei fotoni, invece, può ruotare la somma.

Il controllo delle associazioni dei fotoni non ha indicato un errore dominante di pairing nel campione VIS esaminato. Questo non equivale a una certificazione universale del pairing.

## 9. Prima correzione della risposta: calibrazione angolare

Invece di trattare l’angolo ricostruito come perfetto, abbiamo introdotto una stima della risposta media:

$$
m(x)=E[\cos(2\phi_{\mathrm{vero}})\mid x].
$$

La lettera E indica una media attesa; x rappresenta le informazioni ricostruite. Il significato è: “fra gli eventi che appaiono così al rivelatore, quale valore medio dell’armonica vera ci aspettiamo?”. **Armonica** indica qui il termine periodico cos(2φ), o il corrispondente sin(2φ), usato per descrivere la dipendenza angolare.

La probabilità del controllo bilanciato diventa:

$$
\Pr(V\mid x)=\frac{1+P\Sigma m(x)}{2}.
$$

Una prima calibrazione usava tre coefficienti: termine costante, coseno e seno dell’angolo doppio. La **calibrazione della risposta** stima come le quantità vere si riflettono in quelle misurate; è distinta dall’addestramento del BDT.

Abbiamo diviso le origini in due metà: calibrazione sulla prima e verifica sulla seconda, poi scambio dei ruoli. Per VIS pη e Σ=+0,5:

| Metodo | Prima metà di verifica | Seconda metà di verifica |
|---|---:|---:|
| `complementary` senza calibrazione della risposta | 0,436778 | 0,442841 |
| Calibrazione globale a tre coefficienti | 0,492906 | 0,507199 |

Il recupero integrato era già buono. Sulla griglia di iniezioni esaminata il massimo bias relativo era circa 1,46%. Ma questa dimostrazione non comprendeva ancora tutti gli effetti dell’incertezza della calibrazione, delle migrazioni fra regioni e delle differenze fisiche fra periodi.

## 10. Perché serviva un modello delle migrazioni

Una **migrazione** avviene quando un evento generato in una regione di massa o energia viene ricostruito in un’altra. Se Σ cambia fra regioni, il valore estratto in una regione ricostruita mescola contributi con asimmetrie vere diverse.

Un esempio: imponiamo Σ=−0,5 nella regione di massa bassa e Σ=+0,5 in quella alta. Questo profilo a due valori è chiamato **gradino**. Se eventi della prima regione finiscono nella seconda, non basta correggere l’angolo con un unico fattore globale.

Abbiamo quindi studiato modelli congiunti della risposta angolare e delle migrazioni. Un prototipo basato su regressione — una funzione adattata ai dati per predire la risposta — migliorava alcuni casi, ma poteva peggiorarne altri.

Un controllo indipendente ha individuato un problema specifico del prototipo: riportare a posteriori i coefficienti stimati entro un dominio fisicamente ammesso, mediante una proiezione radiale, poteva introdurre ulteriore bias. **Proiezione radiale** significa ridurre insieme le componenti di un vettore finché rientrano nel limite prescritto. Il rispetto dei limiti fisici va incorporato nel modello, non ottenuto con una trasformazione finale priva di una giustificazione statistica adeguata.

Il prototipo non è stato promosso. Il risultato utile di questa fase è stata l’identificazione del problema e la scelta di una rappresentazione della risposta che rispettasse i limiti per costruzione.

## 11. Forward folding: prevedere ciò che vede il rivelatore

**Forward folding** significa propagare una proposta di distribuzione vera attraverso il modello della risposta, per prevedere ciò che dovrebbe osservare il rivelatore. Nel nostro caso adattiamo Σ confrontando questa previsione con i conteggi V/H ricostruiti.

Un **template** è una descrizione numerica di riferimento della risposta, costruita dagli eventi simulati. Per ogni cella ricostruita r e regione vera j abbiamo contato gli eventi e sommato le loro armoniche vere:

- B[r,j]: numero di eventi della regione vera j che finiscono nella cella ricostruita r;
- C[r,j]: somma di cos(2φ vero) per quegli eventi;
- K[r,j]: rapporto fra C[r,j] e il numero totale di eventi nella cella ricostruita r.

In formule:

$$
K_{rj}=\frac{C_{rj}}{\sum_j B_{rj}},
\qquad
q_V(r)=\frac{1+P\sum_j K_{rj}\Sigma_j}{2}.
$$

qV(r) è la probabilità di V nella cella r. Σj è l’asimmetria della regione vera j. Il simbolo di sommatoria indica di aggiungere i contributi di tutte le regioni vere.

I conteggi B sono non negativi; le somme armoniche C e i coefficienti K possono avere entrambi i segni. Poiché ogni coseno è compreso fra −1 e +1, vale:

$$
\sum_j |K_{rj}|\leq 1.
$$

Con parametri Σj fisici, questa relazione mantiene valide le probabilità senza la proiezione correttiva del prototipo precedente.

### 11.1 Quali convenzioni sono state conservate

Le celle del diagnostico usano otto intervalli azimutali uniformi. Nei modelli a due parametri si aggiunge la divisione in due regioni di massa o energia. I confini non sono stati spostati dopo aver visto i risultati.

I momenti MC integrano già la risposta dentro ciascuna cella angolare. Non va applicato un secondo fattore per la larghezza finita dei bin. La **correzione di bin finito** è un fattore che tiene conto della media di una funzione dentro un intervallo angolare; nelle procedure del progetto si applica dove previsto dallo stimatore a rapporto, non indiscriminatamente a ogni modello di verosimiglianza.

Questa versione del forward folding è condizionata alla popolazione già selezionata e ai conteggi totali delle celle. Descrive il controllo bilanciato con risposta comune V/H; non ricostruisce automaticamente l’accettanza al di fuori della popolazione selezionata e non produce una misura assoluta della sezione d’urto.

La **sezione d’urto** quantifica la probabilità fisica di una reazione e richiede anche una normalizzazione assoluta appropriata. Non è la stessa quantità di Σ.

### 11.2 Risultato con Σ costante

Per input +0,5, la verifica sulle due metà disgiunte ha dato:

| Profilo | Primo verso dello split | Secondo verso dello split | Massimo errore relativo |
|---|---:|---:|---:|
| UV | 0,502108 | 0,492196 | 1,56% |
| VIS | 0,489976 | 0,508255 | 2,01% |

Per −0,5 i risultati attesi sono speculari. Il controllo atteso a zero restituisce zero entro precisione numerica; le repliche casuali fluttuano.

### 11.3 Risultato con Σ diversa fra regioni

Per il gradino −0,5/+0,5, il massimo errore relativo sulle regioni e sui due versi dello split era:

| Profilo e suddivisione | Massimo errore relativo |
|---|---:|
| UV, massa | 6,40% |
| UV, energia | 8,53% |
| VIS, massa | 10,88% |
| VIS, energia | 3,17% |

Il VIS in massa restava il caso critico. Le stime erano (−0,497023; +0,448727) in un verso e (−0,445593; +0,473401) nell’altro. Due delle quattro coordinate superavano la tolleranza assoluta 0,05, equivalente al 10% di un’ampiezza 0,5.

L’analisi del residuo ha mostrato contributi sia dalle diverse frazioni delle regioni vere sia dalle diverse risposte angolari dentro le regioni. Le metà finite del campione non hanno composizione identica. Non emergeva quindi una correzione universale ottenibile moltiplicando tutto per un solo numero.

Questo **10,88% differenziale fra metà distinte** è diverso dal precedente **12,02% integrato senza calibrazione angolare**. I due numeri rispondono a domande diverse e non vanno confrontati come se fossero la stessa misura.

Recupero dei gradini con risposta fisica (local evidence: `results_test/asymmetry-forward-folding-20261127/step-recovery.png`)

*Le bande verdi rappresentano la tolleranza dichiarata, non l’errore del singolo fit. Le regioni larghe di questo diagnostico non sostituiscono automaticamente i bin di produzione.*

## 12. L’ultimo problema statistico: anche il template MC è incerto

I coefficienti K vengono stimati da un numero finito di eventi. Quindi fluttuano. Un metodo può usare il loro valore stimato come se fosse esatto per trovare il punto migliore e aggiungere soltanto dopo un contributo alla barra d’errore.

Nel metodo precedente la propagazione dell’incertezza era già non banale: includeva la **covarianza**, cioè il modo in cui le fluttuazioni di quantità diverse sono collegate, e i termini fra regioni. Il problema non era semplicemente avere dimenticato ogni errore MC. Era che il template restava fissato durante la stima centrale.

Un controllo successivo ha usato una **popolazione empirica comune**: l’intero insieme di eventi selezionati è trattato come una distribuzione di riferimento fissa. Campione di calibrazione e pseudo-dati vengono estratti indipendentemente da questa stessa distribuzione, permettendo la ripetizione delle origini.

Questo rimuove la differenza sistematica fra due metà fisse. Non crea però nuovi eventi fisici, né una nuova risposta del rivelatore. Anche così, il vecchio metodo conservava bias medi circa 0,022–0,033 e coperture insufficienti nel caso VIS in massa con molti più pseudo-dati che eventi di calibrazione.

### 12.1 Profilare la distribuzione MC

Abbiamo quindi introdotto una **verosimiglianza profilata**. Profilare significa adattare, insieme al parametro di interesse, anche quantità accessorie incerte, lasciando che siano vincolate dai dati che le misurano.

Queste quantità accessorie sono chiamate **parametri nuisance**: influenzano la misura, ma non sono l’obiettivo scientifico principale. In questo caso descrivono la distribuzione degli eventi MC nella risposta. Non sono gli stessi nuisance fisici di fondo e accettanza V/H discussi più avanti.

Per ogni cella ricostruita attribuiamo probabilità positive pi ai vettori armonici osservati nella simulazione. Il vettore Yi di un evento contiene il suo coseno nella componente della regione vera di appartenenza e zero nelle altre componenti. Se mi è la molteplicità con cui quell’evento compare nel campione MC, il suo peso è vincolato dalla statistica simulata.

La risposta profilata è:

$$
K_r=\sum_i p_{ri}Y_{ri},
\qquad p_{ri}\geq 0,
\qquad\sum_i p_{ri}=1.
$$

Il fit minimizza la somma di due contributi:

$$
L=-\sum_r\left[V_r\log q_r+(T_r-V_r)\log(1-q_r)\right]
  -\sum_{r,i}m_{ri}\log p_{ri}.
$$

I simboli indicano:

- L: meno il logaritmo della verosimiglianza, una funzione da minimizzare;
- Vr: conteggio verticale nella cella r;
- Tr: conteggio totale V+H nella stessa cella;
- qr: probabilità verticale prevista usando Σ e la risposta profilata;
- mri: molteplicità MC dell’osservazione i nella cella r;
- pri: probabilità incerta assegnata a quell’osservazione.

Il primo termine chiede di descrivere i pseudo-dati. Il secondo impedisce alla risposta di cambiare arbitrariamente: spostarla lontano da quanto suggerisce il MC ha un costo statistico. La positività e la normalizzazione mantengono il modello fisico.

Si tratta di una **verosimiglianza empirica sul supporto osservato**. Il metodo non può inventare informazione in una cella per cui non esistono eventi simulati appropriati. Con una cella occupata dai dati ma vuota nel MC il fit non è valido; con meno di due osservazioni MC nella cella occupata, gli intervalli del candidato non vengono qualificati.

### 12.2 Come vengono costruiti gli intervalli

Per un valore candidato di Σ confrontiamo la migliore verosimiglianza con Σ fissata con il miglior adattamento complessivo. La statistica del **rapporto di verosimiglianza**, abbreviata **LR** dall’inglese *likelihood ratio*, è:

$$
\mathrm{LR}=2\,[L_{\mathrm{vincolato}}-L_{\mathrm{minimo}}].
$$

Il nuovo intervallo nominale comprende i valori per cui LR≤1, entro i limiti fisici del parametro. Il livello nominale associato è circa 68,27% nelle condizioni regolari di riferimento; proprio la sua accuratezza con campioni finiti deve essere verificata, non assunta.

Il metodo precedente usava intervalli di tipo **Wald**, costruiti a partire da una stima locale dell’errore e da un’approssimazione della forma della verosimiglianza attorno al minimo. Profilare direttamente consente di seguire una forma non necessariamente simmetrica e di trattare esplicitamente i bordi fisici.

Per misurare la copertura non serve trovare ogni volta entrambi gli estremi: basta verificare se il valore iniettato soddisfa LR≤1. È il test di **appartenenza all’intervallo**, chiamato *membership* nei file tecnici. Gli estremi completi sono stati calcolati soltanto per un sottoinsieme prefissato di repliche e per controlli dedicati.

### 12.3 Che cosa è stato verificato nel calcolo

L’ottimizzazione parte da più punti deterministici e confronta una griglia di valori. Verifichiamo anche derivate, normalizzazione delle probabilità e condizioni di **Karush–Kuhn–Tucker**, abbreviate **KKT**, che esprimono condizioni necessarie di ottimalità in presenza di vincoli.

Un revisore indipendente ha confrontato piccoli problemi con un’ottimizzazione diretta delle probabilità, costruita diversamente dal nucleo principale. È stata controllata anche una radice numerica spuria che soddisfaceva un’equazione incompleta, ma non il problema originale.

Queste sono verifiche numeriche forti, non una dimostrazione matematica capace di escludere ogni possibile minimo molto stretto fra i punti esplorati. Anche la scansione degli intervalli ha risoluzione finita. Questa limitazione resta esplicita nella qualificazione.

## 13. Come abbiamo progettato il confronto finale

La campagna conclusiva ha separato quattro procedure, applicandole agli **stessi pseudo-dati** di ogni replica:

| Procedura | Risposta usata | Stima e intervallo | Domanda isolata |
|---|---|---|---|
| Risposta esatta, Wald | Momenti dell’intera popolazione empirica fissa | Fit con risposta nota, intervallo locale | Che cosa succede senza rumore di calibrazione? |
| Risposta esatta, profile | Stessa risposta nota | Rapporto di verosimiglianza | Quanto conta l’approssimazione dell’intervallo? |
| Risposta MC finita, Wald | Template stimato da un campione MC finito | Metodo precedente, con covarianza MC propagata | Quanto resta distorta la procedura precedente? |
| Risposta MC finita, profile | Distribuzione MC adattata con i suoi vincoli statistici | Nuovo metodo congiunto | Quanto miglioriamo includendo la risposta incerta già nel fit? |

Qui “**esatta**” significa nota esattamente rispetto alla distribuzione empirica scelta per l’esperimento numerico. Non significa che conosciamo esattamente il rivelatore reale.

### 13.1 Campioni e casualità

Le popolazioni selezionate congelate contengono 1.397 origini UV e 4.402 VIS. Per ogni replica estraiamo con ripetizione un campione MC pari alla metà intera della popolazione: 698 eventi UV o 2.201 VIS.

Estraiamo separatamente i pseudo-dati. Nel controllo ordinario hanno la stessa numerosità del campione MC; nello stress VIS denominato **×10** sono dieci volte più numerosi, cioè 22.010. Lo scopo è verificare che cosa accade quando la statistica dei dati è grande rispetto a quella con cui abbiamo calibrato la risposta.

Questi 22.010 eventi sintetici non sono 22.010 nuove interazioni trasportate nel rivelatore. Sono estrazioni dalla popolazione empirica fissa.

I sorteggi MC, quelli dei pseudo-dati e quelli delle etichette V/H usano flussi casuali separati. Le etichette sono generate dall’angolo e dalla regione **veri** dell’origine, prima di aggregare gli eventi ricostruiti. Non vengono generate dal template rumoroso che il fit dovrà poi utilizzare: farlo creerebbe una verifica circolare troppo favorevole.

Un **seed**, cioè seme del generatore casuale, identifica una sequenza riproducibile di estrazioni. Pilot ingegneristico e validazione hanno sequenze distinte. Il pilot misura tempi, memoria e stabilità del calcolo; non viene usato per scegliere a posteriori soglie statistiche favorevoli.

### 13.2 Numero di prove

Il confronto primario comprende VIS in massa a scala ×10, con i gradini:

- Σ bassa=−0,5 e Σ alta=+0,5;
- Σ bassa=+0,5 e Σ alta=−0,5.

Sono state eseguite 2.000 repliche per ciascun gradino. Ogni gradino ha due parametri: in totale quattro affermazioni marginali principali, una per ogni combinazione di segno e regione.

A queste si aggiungono 14 scenari secondari, con 200 repliche ciascuno: Σ costante nulla e ±0,5 in UV/VIS, più i gradini di massa e di energia nei due versi.

Il totale è **6.800 pseudo-esperimenti** e **27.200 fit principali dei quattro metodi**. Il conteggio dei fit non comprende ogni singola minimizzazione interna necessaria a profilare i parametri o cercare gli estremi.

### 13.3 Criteri fissati prima dei risultati

Il **protocollo** descrive metodo, scenari e criteri prima dell’esecuzione. Il **freeze**, o congelamento della configurazione, registra anche sorgenti, input, semi casuali e impostazioni numeriche esatte.

Per il bias primario, la tolleranza resta ±0,05 in valore assoluto: a |Σ|=0,5 equivale al 10%. L’intera banda d’incertezza del bias deve stare dentro quella tolleranza.

Per la copertura nominale 68,2689%, il margine diagnostico scelto è ±5 **punti percentuali**, quindi da 63,2689% a 73,2689%. Cinque punti percentuali non significano il 5% relativo del 68,2689%.

Non basta che la copertura osservata cada nel margine. Deve starci **tutto l’intervallo di confidenza sulla copertura**.

Poiché formuliamo quattro affermazioni principali, usiamo la correzione di **Bonferroni**: dividiamo la probabilità complessiva di errore 0,05 fra i quattro confronti, ottenendo 0,0125 per ciascuno. Gli intervalli binomiali esatti, costruiti con il metodo **Clopper–Pearson**, forniscono così una garanzia simultanea almeno del 95% per quella famiglia di quattro affermazioni. La distribuzione binomiale descrive un numero di successi su un numero fissato di prove; qui il successo è “l’intervallo contiene il valore vero”.

Questa garanzia non richiede indipendenza fra le due coordinate di uno stesso fit. Non va estesa automaticamente a tutti gli scenari secondari.

Gli esiti sono distinti:

- **PASS:** l’intera banda è dentro il margine di accettazione;
- **FAIL:** l’intera banda è fuori dal margine ammesso;
- **INCONCLUSIVE:** la banda attraversa il confine; i dati disponibili non dimostrano l’equivalenza richiesta.

Per la disponibilità numerica primaria richiediamo zero appartenenze all’intervallo non certificate e un limite superiore unilaterale al 95% sul tasso di fallimento non maggiore dello 0,5%. Gli intervalli mancanti non scompaiono dal campione: vengono contati come non coperti nel denominatore qualificante.

## 14. Risultati finali: quanto migliorano ampiezza e intervalli

### 14.1 Recupero dell’ampiezza nel test empirico primario

Nella tabella, “prima” è il metodo con template MC finito fissato nel punto di fit e covarianza propagata; “dopo” è il nuovo profilo congiunto della distribuzione MC.

| Σ iniettata bassa / alta | Regione | Media prima | Media dopo | Bias relativo assoluto prima → dopo |
|---|---|---:|---:|---:|
| −0,5 / +0,5 | Massa bassa | −0,477574 | −0,501724 | 4,49% → 0,34% |
| −0,5 / +0,5 | Massa alta | +0,469233 | +0,503111 | 6,15% → 0,62% |
| +0,5 / −0,5 | Massa bassa | +0,478025 | +0,502487 | 4,39% → 0,50% |
| +0,5 / −0,5 | Massa alta | −0,467572 | −0,501850 | 6,49% → 0,37% |

Il massimo bias medio assoluto del nuovo metodo è circa 0,003111: lo 0,62% di 0,5. Tutte le quattro bande simultanee del bias rientrano nella tolleranza ±0,05 e includono zero.

Bias medio prima e dopo il trattamento congiunto della risposta (local evidence: `results_test/asymmetry-production-qualification-20261128/plots/01-primary-bias.png`)

**Come leggere la figura:** arancione indica il metodo precedente, verde il nuovo metodo, blu il riferimento con risposta esatta. L’asse verticale mostra lo scostamento della media dal valore iniettato. La linea a zero rappresenta assenza di bias. Le barre sono incertezze sulla media; la fascia verde indica la tolleranza prefissata.

Il risultato non è ottenuto moltiplicando a posteriori le stime per un fattore scelto conoscendo Σ vero. Cambia il modo in cui la risposta incerta entra nella stima.

### 14.2 Copertura: progresso misurato, accettazione incompleta

| Gradino e regione | Copertura prima | Copertura dopo | Banda simultanea sulla copertura dopo | Esito dopo |
|---|---:|---:|---:|---|
| −0,5/+0,5; bassa | 62,45% | 65,55% | 62,838–68,191% | INCONCLUSIVE |
| −0,5/+0,5; alta | 61,45% | 66,20% | 63,499–68,828% | PASS |
| +0,5/−0,5; bassa | 62,80% | 67,65% | 64,974–70,245% | PASS |
| +0,5/−0,5; alta | 62,45% | 65,60% | 62,889–68,240% | INCONCLUSIVE |

I conteggi coperti del nuovo metodo sono rispettivamente 1.311, 1.324, 1.353 e 1.312 su 2.000. Nessuna delle quattro percentuali è ottenuta eliminando i casi sfavorevoli.

Copertura prima e dopo (local evidence: `results_test/asymmetry-production-qualification-20261128/plots/02-primary-coverage.png`)

**Come leggere la figura:** la linea tratteggiata indica il nominale 68,27%; la fascia verde è il margine di equivalenza scelto. Per ottenere PASS deve rientrare nella fascia tutta la barra d’incertezza, non solo il punto centrale.

Nei due casi inconcludenti il limite inferiore è circa 62,84–62,89%, poco sotto il 63,27% richiesto. “Vicino” non equivale a “dimostrato”. Non possiamo neppure concludere che una maggiore numerosità farebbe sicuramente passare il criterio: potrebbe confermare un limite reale della copertura. Non abbiamo aumentato le repliche dopo il risultato per cercare un esito favorevole.

### 14.3 Il miglioramento è soltanto dovuto a barre più larghe?

No: cambia anche la posizione delle stime, come mostra la tabella del bias.

Gli estremi completi sono stati calcolati per le repliche 0–19 di ciascun gradino, scelte prima dell’esecuzione. In questo sottoinsieme le larghezze medie passano:

| Gradino | Regione | Larghezza media prima | Larghezza media dopo |
|---|---|---:|---:|
| −0,5/+0,5 | Bassa | 0,097534 | 0,100049 |
| −0,5/+0,5 | Alta | 0,138393 | 0,142446 |
| +0,5/−0,5 | Bassa | 0,095042 | 0,097299 |
| +0,5/−0,5 | Alta | 0,131184 | 0,134696 |

L’aumento è circa 2,4–2,9%. Le cifre descrivono quel sottoinsieme di 20 repliche per gradino, non la larghezza media di tutti i 2.000 intervalli.

### 14.4 Che cosa chiarisce il confronto con la risposta esatta

Con risposta esatta, i metodi Wald e profile restituiscono praticamente lo stesso punto. Le coperture del profile sono 66,65–68,85% e tutte le quattro equivalenze passano; il massimo bias assoluto delle medie è circa 0,001524.

Passando al template finito nel metodo precedente, compaiono invece bias verso ampiezze ridotte. Il nuovo metodo recupera gran parte di questa perdita e aumenta la copertura di 3,10–4,85 punti percentuali sulle stesse repliche.

Separazione fra risposta esatta, risposta finita e scelta dell’intervallo (local evidence: `results_test/asymmetry-production-qualification-20261128/plots/03-exact-noisy-decomposition.png`)

**Conclusione causale nel perimetro del test:** trattare come fissa la risposta stimata da MC finito durante la ricerca del punto migliore era una causa importante della distorsione. Aggiungere soltanto dopo una covarianza locale non correggeva il bias della stima centrale.

La conclusione non attribuisce tutto il problema a un errore di programmazione, né certifica che il nuovo modello descriva ogni possibile popolazione fisica.

### 14.5 Che cosa non abbiamo dimostrato

Il bias inferiore all’1% appartiene al test con **popolazione empirica comune**. Il precedente 10,88% appartiene al confronto fra **due metà distinte**, con differenze della risposta e della composizione.

**Non abbiamo dimostrato che il residuo del 10,88% fra metà distinte sia stato eliminato dal nuovo metodo.** Abbiamo isolato e ridotto una componente statistica della procedura, in un esperimento che controlla le differenze fra popolazioni.

Inoltre, due parametri costanti in due regioni non descrivono ogni variazione continua di Σ all’interno delle regioni. Una buona chiusura del gradino non qualifica automaticamente forme più complesse.

## 15. Controlli secondari e nuova verifica a zero

Nei controlli costanti con 200 repliche per scenario, il nuovo metodo ha dato:

| Profilo | Σ iniettata −0,5: media | Σ iniettata +0,5: media |
|---|---:|---:|
| UV | −0,496593 | +0,498266 |
| VIS | −0,502509 | +0,497377 |

Per Σ=0, le medie sono:

| Profilo | Media | MCSE della media | Scostamento da zero in unità MCSE |
|---|---:|---:|---:|
| UV | +0,007779 | 0,006091 | Circa 1,28 |
| VIS | +0,008365 | 0,003958 | Circa 2,11 |

Il controllo VIS è appena fuori dall’intervallo individuale normale al 95% attorno alla media. Lo stesso campione di pseudo-dati, analizzato con risposta esatta, dà una media circa +0,008433. Non emerge quindi un nuovo spostamento specifico del candidato; resta corretto riportare lo scostamento, senza affermare che tutti i nuovi controlli nulli siano compatibili con zero al 95% individuale.

Questi sono controlli diagnostici su 200 repliche, diversi dal test nullo originale. Il traguardo storico accettato resta documentato nel proprio ambito; non viene trasformato in una garanzia che ogni futura media casuale cada entro due errori standard da zero.

Controlli costanti, zero e ampiezze positive e negative (local evidence: `results_test/asymmetry-production-qualification-20261128/plots/04-secondary-constant-closure.png`)

**Come leggere la figura:** l’asse orizzontale mostra il valore iniettato, quello verticale la media estratta. La diagonale è il recupero ideale. Le barre sottili descrivono l’incertezza della media, quelle larghe la dispersione fra repliche. I piccoli spostamenti orizzontali servono soltanto a separare graficamente i metodi.

Tutti i punti e le appartenenze agli intervalli del candidato risultano certificati. Nei metodi Wald secondari restano cinque fit al bordo fisico con intervallo non disponibile secondo la regola precedente. Sono stati conservati nei denominatori come non coperti; non sono cinque fallimenti numerici del nuovo metodo.

## 16. Verifica dei campioni fisici e dei controlli sperimentali

Una procedura statistica può funzionare bene nel modello simulato e restare inadatta ai dati se la simulazione descrive condizioni sbagliate. Per questo l’ultima campagna ha eseguito un filone fisico distinto dal confronto statistico.

### 16.1 Le 5.000 origini VIS fresche

Abbiamo riesaminato 23 prodotti locali contenenti la verità simulata. Le 5.000 origini del candidato fresco sono uniche e non coincidono con gli altri 22 prodotti scanditi, secondo identità delle sorgenti e impronte delle quantità cinematiche iniziali.

Il confronto completo con tutte le sorgenti remote dell’addestramento non è stato possibile. La conclusione corretta è quindi **novità rispetto al corpus locale scandito**, non indipendenza universale da tutto il training. *Training* significa addestramento del modello.

Il campione era inoltre già stato studiato per aspetti della risposta temporale del rivelatore: non è un campione mai osservato prima sotto ogni punto di vista.

### 16.2 Che cosa abbiamo elaborato concretamente

Abbiamo percorso la catena locale successiva alla simulazione, fino al BDT e alla ricostruzione, per due versioni già disponibili della risposta: `unit` e `historical`. Sono etichette di due trattamenti diagnostici della risposta H13/H14, codici interni di componenti della risposta del rivelatore; **non indicano gli stati di polarizzazione V e H**.

I nomi h70, h80 e h85 sono codici storici dei prodotti intermedi: rappresentano rispettivamente il prodotto in ingresso alla preanalisi, quello preanalizzato e quello successivo alla selezione di candidati. Non sono numeri di test statistici.

| Versione | Origini iniziali | h70 / h80 | h85 | Dopo BDT e ricostruzione |
|---|---:|---:|---:|---:|
| `unit` | 5.000 | 4.969 / 4.969 | 1.317 | 1.076 |
| `historical` | 5.000 | 4.969 / 4.969 | 1.322 | 1.082 |

La lavorazione completa dei due bracci è durata 10,30 secondi. Non sono stati eseguiti nuovi trasporti Geant4 né nuovi addestramenti BDT.

Il collegamento fra ciascun evento ricostruito e l’origine vera è completo, senza duplicati. I prodotti dichiarano **schema 2**, versione del formato di provenienza, e `pairing_missing_mass`, etichetta della procedura di ricostruzione con accoppiamento dei fotoni e selezione tramite massa mancante. La **massa mancante** si ricava dal bilancio del quadrivettore iniziale e di quelli misurati, per verificare la compatibilità con il processo atteso.

I campioni compatti conservano ciò che serve per riesaminare i risultati senza mantenere tutti i temporanei intermedi.

### 16.3 Perché questi eventi non qualificano ancora VIS

Entrambi i bracci utilizzano una risposta di riferimento UV del 1998, associata al **run 1321**. Un *run* è una sessione o unità identificata di acquisizione. Etichettare gli eventi come VIS non rende quella risposta applicabile al periodo VIS.

Inoltre:

- non è stata qualificata una risposta differenziale reale V/H;
- l’applicabilità del BDT alla variante della risposta H13/H14 resta da verificare;
- 561 eventi selezionati nel braccio `unit` e 564 nel braccio `historical` appartengono a strip senza supporto nelle esposizioni VIS precedentemente associate.

Una **strip** è un canale o segmento del sistema di etichettatura del fascio, usato per associare informazioni energetiche e di esposizione. Qui il gruppo problematico comprende le strip 18–27. Un **tagger**, o sistema di etichettatura del fascio, associa al fotone incidente informazioni necessarie alla ricostruzione della sua energia.

La ricostruzione riuscita dimostra interoperabilità tecnica della catena. Non sostituisce la verifica fisica della risposta nel periodo corretto.

### 16.4 Flusso misurato e varianze marginali

Il **flusso** quantifica i fotoni disponibili nelle condizioni considerate. Per confrontare rese V e H occorre tener conto delle rispettive esposizioni, non assumere che due conteggi diversi implichino direttamente un’asimmetria fisica.

Le esposizioni sono organizzate in **strati**, gruppi definiti da run, strip e condizioni energetiche o di polarizzazione. Abbiamo estratto valori e varianze statistiche marginali per **75.593 strati**: 67.242 UV e 8.351 VIS.

La **varianza** è il quadrato della deviazione standard. “Marginale” significa che descrive la singola quantità considerata, senza specificare tutte le correlazioni con le altre.

I file sperimentali contengono queste varianze. La loro disponibilità non fornisce automaticamente la matrice completa delle covarianze fra run, strip e stati, né l’incertezza di calibrazione o normalizzazione.

Una propagazione che assume indipendenza, cioè covarianze fuori diagonale nulle, produce errori statistici aggregati molto piccoli. È un’ipotesi esplicita, non una misura dell’intera incertezza fisica. Nel lavoro i valori e le varianze estratti sono classificati come misurati; la propagazione diagonale è classificata come assunta.

Gli strati senza eventi nel campione MC associato non sono automaticamente strati in cui il rivelatore reale ha resa zero. Restano nella contabilità dell’esposizione. Nel ponte precedente, ossia nell’associazione sintetica fra origini MC e condizioni misurate, 2.224 origini VIS erano prive del supporto necessario: dopo il BDT restavano associate 2.178 delle 4.402 origini selezionate.

### 16.5 Fondo e risposta V/H: perché i dati da soli possono non bastare

Abbiamo ispezionato controlli reali e simulati disponibili. I ricostruiti sperimentali storici usano modelli BDT e soglie diversi da quelli congelati correnti. I campioni di fondo non forniscono ancora una miscela fisica normalizzata, selezionata con la procedura corrente e accompagnata dalle necessarie informazioni angolari.

Un rapporto fra quantità di eventi simulati di due canali non è automaticamente la frazione di fondo nei dati: dipende anche da come quei campioni sono stati generati e normalizzati.

Consideriamo il caso semplificato in cui segnale e fondo abbiano la stessa forma osservabile, salvo l’asimmetria. Se f è la frazione di fondo e β la sua asimmetria, il campione identifica soltanto:

$$
A=(1-f)\Sigma+f\beta.
$$

A è l’ampiezza effettiva osservata. Per esempio, le combinazioni (Σ=0, β=0,6, f=0,2) e (Σ=0,15, β=0, f=0,2) danno entrambe A=0,12. Quei dati non possono distinguere le due spiegazioni.

Questa proprietà si chiama **non identificabilità**: parametri fisici differenti producono la stessa previsione. L’analisi numerica tramite matrice dell’informazione di **Fisher**, che descrive quanto la distribuzione osservata vincola i parametri, trova rango 1 su 3: una sola combinazione indipendente è determinata. Il **rango** conta le direzioni indipendenti distinguibili nel problema.

Una seconda degenerazione riguarda una diversa efficienza V/H. L’**efficienza** è la probabilità di riconoscere e selezionare un evento nelle condizioni considerate. Nel modello ideale con fattori `1 ± ε cos(2φ)`, ε rappresenta una semidifferenza armonica delle efficienze. Al nullo, una variazione di ε può imitare una variazione di Σ. Il problema ha rango 1 su 2.

Più eventi della stessa forma non risolvono queste degenerazioni. Servono controlli esterni o un modello fisico aggiuntivo verificato. Vincoli esterni ipotetici ripristinano il rango nei nostri esempi numerici, ma sono dimostrazioni del meccanismo, non misure ottenute.

### 16.6 Precisioni richieste, non precisioni già raggiunte

Abbiamo quantificato alcuni requisiti ideali per limitare ciascun effetto separatamente a |ΔΣ|≤0,05. Il simbolo Δ indica lo spostamento della quantità stimata.

- Con P=0,7, vicino al nullo e nelle ipotesi del modello ideale, serve un residuo della semidifferenza armonica V/H |δε|≤0,035.
- A |Σ|=0,5, l’incertezza relativa della polarizzazione, considerata da sola, deve essere non maggiore del 10% per rispettare quella tolleranza.
- Ignorando completamente il fondo al nullo, occorre |fβ|≤0,05. Fuori dal nullo conta il termine f(β−Σ).

Questi limiti non sono un budget totale garantito. Più effetti simultanei e correlati vanno trattati congiuntamente. Anche la relazione fra parametri nuisance e Σ cambia quando si includono la risposta del rivelatore e forme di fondo più realistiche.

## 17. Che cosa è operativo e che cosa rimane diagnostico

Per **produzione** intendiamo l’uso ordinario e validato del metodo sui dati scientifici, con risultati destinati all’interpretazione fisica. Una procedura diagnostica è invece implementata per studiarne proprietà e limiti; può essere corretta nel calcolo e non ancora qualificata per produzione.

| Elemento | Stato alla conclusione del lavoro | Significato pratico |
|---|---|---|
| Controllo integrato Σ=0 iniziale | Traguardo accettato | Nessun bias integrato BDT rilevato nel controllo bilanciato di segnale puro |
| Correzioni tecniche di validazione del modello e coerenza della soglia | Già integrate nel lavoro precedente | Proteggono coerenza e riproducibilità dell’esecuzione |
| `--azimuth-policy complementary` | Opzione integrata e dichiarata esplicitamente | Cambia la definizione dell’azimut; non attiva una calibrazione della risposta |
| `pair_sum` | Scelta predefinita mantenuta | Nessuna promozione automatica della variante angolare |
| Calibrazione angolare globale | Diagnostico completato | Recupero integrato dimostrato, qualificazione generale insufficiente |
| Forward folding con conteggi e armoniche | Diagnostico completato | Buona risposta costante; residui differenziali e limiti degli intervalli documentati |
| Verosimiglianza profilata della distribuzione MC | Diagnostico implementato e verificato | Bias e disponibilità numerica passano il test primario; copertura complessiva inconcludente |
| Risposta VIS e controlli fisici completi | Non qualificati | Mancano condizioni applicabili e vincoli compatibili necessari alla misura reale |

### 17.1 Perché non abbiamo reso tutto predefinito

La decisione non dipende dal fatto che il miglioramento sia piccolo: nel test più recente il bias diminuisce nettamente. Dipende da **quale affermazione è sostenuta dai controlli**.

Abbiamo dimostrato un miglioramento statistico su una popolazione empirica dichiarata. Non abbiamo ancora dimostrato equivalenza della copertura in tutte le quattro affermazioni primarie, trasferibilità fra campioni fisici distinti o applicabilità completa ai dati VIS e ai loro fondi.

Cambiare il comportamento predefinito ora trasformerebbe un risultato diagnostico circoscritto in una scelta scientifica generale. Le evidenze disponibili non giustificano ancora quel passaggio.

Stato distinto dei requisiti statistici e fisici (local evidence: `results_test/asymmetry-production-qualification-20261128/plots/05-qualification-matrix.png`)

**Come leggere la matrice:** “non qualificato” non significa necessariamente che un componente sia fisicamente sbagliato. Significa che manca una dimostrazione applicabile dell’idoneità richiesta. Analogamente, “inconcludente” non è sinonimo di successo e non è sempre sinonimo di fallimento dimostrato.

## 18. Organizzazione, verifiche e consegna

Per l’ultima campagna il piano è stato preparato con il modello Astra. L’esecuzione è stata distribuita fra agenti separati: Sol per nucleo statistico e vincoli, Terra per input fisici e ricostruzione locale, un altro Sol per revisione indipendente, Luna per grafici basati sulle metriche salvate. Questi nomi indicano strumenti di lavoro, non criteri scientifici: l’evidenza resta nei test, nei dati conservati e nei controlli riproducibili.

La verifica finale comprende:

- **37 test automatici mirati**, sui contratti del nucleo, sul campionamento, sulla contabilità e sui vincoli;
- **16 controlli attesi esatti**, con massimo errore di recupero circa 4,88×10⁻⁹;
- controlli indipendenti di piccoli problemi di ottimizzazione;
- **6.800 repliche conservate**, senza duplicati o omissioni nell’archivio verificato;
- ricalcolo indipendente di medie, coperture, differenze appaiate e criteri di accettazione;
- verifica numerica e visiva dei cinque grafici della campagna finale;
- confronto delle impronte digitali di **169 file protetti** e **144 sorgenti congelate**, senza modifiche rilevate.

Le impronte usano **SHA-256**, *Secure Hash Algorithm* con risultato a 256 bit: una funzione che riassume il contenuto di un file e permette di rilevarne cambiamenti. Non dimostra che un risultato sia fisicamente corretto; documenta quale contenuto è stato verificato e che gli input protetti non sono stati riscritti.

La campagna statistica ha richiesto circa 188,53 secondi con due processi indipendenti. Sono stati controllati memoria e carichi concorrenti. Il lavoro finale è rimasto locale: nessun nuovo addestramento, nessun nuovo trasporto delle particelle, nessuna modifica delle campagne remote.

Archivi compatti, sorgenti diagnostici, report, grafici e ricevute di verifica sono conservati. Cache e temporanei sono stati rimossi dopo aver controllato che non fossero usati da lavori in corso. Una **cache** è una copia temporanea utilizzata per velocizzare un’elaborazione; non è evidenza scientifica da conservare indiscriminatamente.

### 18.1 Risultato acquisito e questioni ancora aperte

**Acquisito:** il controllo nullo integrato richiesto inizialmente è stato completato e accettato; la perdita non nulla è stata collegata a risposta angolare, migrazioni e trattamento del MC finito; l’ultimo metodo riduce il bias relativo della media a 0,34–0,62% nel test primario empirico.

**Non ancora acquisito:** qualificazione completa degli intervalli, eliminazione dimostrata del residuo 10,88% fra campioni separati, risposta fisica VIS applicabile al periodo e allo stato, indipendenza completa documentata del nuovo campione rispetto al training e vincoli compatibili su fondo, polarizzazione e accettanza V/H.

Per chiudere queste questioni servono nuovi controlli scientifici con input appropriati. Non basta arrotondare le percentuali di copertura, dividere tutte le stime per un fattore globale o generare altre riassegnazioni degli stessi eventi dichiarandole nuove origini.

Il passo pratico successivo va quindi distinto in due filoni: completare la qualificazione statistica con un protocollo dichiarato prima dei nuovi risultati e acquisire o validare gli input fisici mancanti. Il contratto degli input già scritto specifica provenienza, selezione, condizioni, incertezze, correlazioni e sovrapposizioni da documentare.

## 19. Fonti, risultati e documenti da consultare

Questo testo è una spiegazione trasversale dello stato al 28 novembre 2026. Non sostituisce né modifica i risultati storici delle singole campagne. Numeri prodotti con campioni, selezioni o esperimenti diversi restano distinti.

| Documento | Che cosa contiene |
|---|---|
| Chiusura nulla originale (local evidence: `results_test/asymmetry-closure-20261125/rapporto.md`) | Campioni appaiati, Σ=0 prima/dopo BDT, primi controlli a ±0,5 e limiti differenziali |
| Integrazione della politica angolare (local evidence: `results_test/asymmetry-framework-20261125/rapporto.md`) | Propagazione di `complementary`, verifiche dei confini del framework e correzioni tecniche |
| Diagnosi del residuo VIS pη (local evidence: `results_test/asymmetry-residual-20261125/rapporto.md`) | Momento trasverso, energie e direzioni dei fotoni, prima calibrazione della risposta |
| Qualificazione preliminare (local evidence: `results_test/asymmetry-qualification-20261127/rapporto.md`) | Esposizioni, incertezza di calibrazione, migrazioni e inventario fisico |
| Prototipo congiunto angolare e cinematico (local evidence: `results_test/asymmetry-joint-response-20261127/rapporto.md`) | Modello di regressione, risultati sfavorevoli e diagnosi della proiezione radiale |
| Forward folding con risposta fisica (local evidence: `results_test/asymmetry-forward-folding-20261127/rapporto.md`) | Recupero costante, residuo 10,88%, intervalli e confronto fra popolazioni |
| Qualificazione finale del MC finito (local evidence: `results_test/asymmetry-production-qualification-20261128/rapporto.md`) | Confronto a quattro metodi, risultati primari e cinque grafici |
| Protocollo statistico finale (local evidence: `results_test/asymmetry-production-qualification-20261128/protocol.md`) | Ipotesi, scenari, criteri di accettazione e limiti fissati prima dei risultati |
| Nota matematica del nuovo nucleo (local evidence: `results_test/asymmetry-production-qualification-20261128/inference-design.md`) | Soluzione del problema profilato e certificati numerici |
| Revisione indipendente finale (local evidence: `results_test/asymmetry-production-qualification-20261128/independent-review.md`) | Verifica della matematica, dei risultati, dei grafici e dei limiti delle affermazioni |
| Audit degli input fisici (local evidence: `results_test/asymmetry-production-qualification-20261128/physical/report.md`) | Origini locali, due bracci VIS 5k, provenienza e risposta non ancora qualificata |
| Vincoli misurati e identificabilità (local evidence: `results_test/asymmetry-production-qualification-20261128/constraints/report.md`) | Flusso, correlazioni mancanti, fondo, efficienza V/H e precisioni richieste |
| Contratto degli input fisici (local evidence: `results_test/asymmetry-production-qualification-20261128/constraints/input-contract.json`) | Campi e condizioni richiesti per la futura qualificazione |
| [Guida operativa all’estrazione](08-observable-extraction.md) | Comportamento effettivamente disponibile nel framework e convenzioni mantenute |
| [Stato scientifico del progetto](status.md) | Risultati acquisiti e lavoro ancora aperto |

L’ultimo contratto è scritto in **JSON**, *JavaScript Object Notation*: un formato testuale strutturato leggibile anche dai programmi. Il suo ruolo è rendere verificabili i requisiti sugli input, non sostituire la documentazione o il giudizio fisico.
