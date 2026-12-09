# Appunti su simulazione, BDT, pairing e validazione dell’analisi GRAAL

Appunti tratti dalle chat precedenti «spiegazione codice» 1, 2 e 3.

## 1. Generazione della reazione e simulazione del rivelatore

### 1.1. Compiti del generatore esterno

- Il generatore esterno:
  - sceglie l’energia del fotone;
  - genera la reazione γp → pηπ⁰;
  - genera i decadimenti:
    - η → γγ;
    - π⁰ → γγ.
- Le particelle uscenti da passare alla simulazione sono:
  - un protone;
  - quattro fotoni.
- Il generatore descrive come avviene la reazione γp → pηπ⁰, comprese eventuali:
  - risonanze;
  - distribuzioni angolari;
  - dipendenze dalla polarizzazione.

### 1.2. Compiti di GEANT4 e della digitizzazione

- GEANT4:
  - riceve il protone e i quattro fotoni uscenti;
  - li posiziona al vertice nella targhetta;
  - simula il passaggio nel materiale e nei rivelatori;
  - descrive le interazioni delle particelle nei materiali.
- La digitizzazione aggiunge:
  - risposta elettronica;
  - soglie;
  - risoluzioni;
  - inefficienze.

### 1.3. Architettura storica di GRAAL con GEANT3

- Separare il generatore della reazione dalla simulazione del detector è un approccio storico e comune (nel senso che lo fanno anche in altri esperimenti)
  - Storicamente GRAAL utilizzava questa architettura con GEANT3.
- Nei sorgenti preservati è riportata la catena:
  - generazione della reazione e dei decadimenti;
  - preparazione delle particelle iniziali per GEANT3;
  - trasporto;
  - digitizzazione;
  - ricostruzione.
- Il generatore storico non era sempre basato sul puro spazio delle fasi:
  - comprendeva GENBOD; -> che cos'è??
  - per alcuni canali comprendeva anche:
    - distribuzioni angolari;
    - sezioni d’urto;
    - termini di polarizzazione.
- La somiglianza riguarda quindi l’architettura:
  - non implica necessariamente che il modello fisico storico coincida con quello attuale.

### 1.4. Catena attuale e obiettivo con GEANT4

- La catena indicata negli appunti come attuale è:
  - generatore;
  - smearing semplificato;
  - variabili;
  - BDT.
- L’obiettivo è:
  - generatore;
  - GEANT4;
  - digitizzazione;
  - ricostruzione;
  - variabili;
  - BDT.
- È possibile costruire un’unica applicazione:
  - integrando generazione e simulazione;
  - sostituendo i campioni con smearing semplificato con campioni ricostruiti dopo GEANT4.
- Il BDT si allenerebbe su eventi:
  - generati nello spazio delle fasi;
  - successivamente passati attraverso GEANT4.
- Generazione nello spazio delle fasi e passaggio attraverso GEANT4 sono due passaggi dello stesso campione.
- Questa è la catena usata per preparare campioni simulati destinati al BDT.
- Il percorso può essere più realistico dello smearing:
  - dopo il confronto con i dati;
  - dopo la validazione.
- Non è necessariamente richiesto riscrivere i generatori:
  - lo spazio delle fasi può restare la proposta iniziale.

**Schema: Architettura storica, catena attuale e obiettivo**

```mermaid
flowchart TD
    H(["GRAAL storico"]) -->|usa| H1["Generazione della reazione e dei decadimenti"]
    H1 -->|prepara| H2["Particelle iniziali per GEANT3"]
    H2 -->|seguite da| H3["Trasporto"]
    H3 -->|seguito da| H4["Digitizzazione"]
    H4 -->|seguita da| H5["Ricostruzione"]

    A(["Catena indicata come attuale"]) -->|inizia con| A1["Generatore"]
    A1 -->|seguito da| A2["Smearing semplificato"]
    A2 -->|produce| A3["Variabili"]
    A3 -->|usate dal| A4["BDT"]

    B(["Obiettivo"]) -->|inizia con| B1["Generatore"]
    B1 -->|seguito da| B2["GEANT4"]
    B2 -->|seguito da| B3["Digitizzazione"]
    B3 -->|seguita da| B4["Ricostruzione"]
    B4 -->|produce| B5["Variabili"]
    B5 -->|usate dal| B6["BDT"]
```

## 2. Preparazione dei campioni e validazione del generatore

### 2.1. Percorso dei campioni destinati al BDT

- Il percorso da raggiungere comprende:
  - generazione del segnale e dei fondi;
  - GEANT4 con risposta calibrata del detector;
  - ricostruzione;
  - produzione di variabili confrontabili con quelle dei dati reali;
  - training del BDT;
  - validazione indipendente;
  - valutazione dell’efficienza dopo il taglio BDT.
- Il BDT deve usare osservabili ricostruite.
- Le informazioni «vere» servono per:
  - etichette;
  - controlli.

**Schema: Generazione, GEANT4 e preparazione dei campioni BDT**

```mermaid
flowchart TD
    A(["Generatore esterno"]) -->|sceglie| B["Energia del fotone"]
    B -->|usata per generare| C["Reazione γp → pηπ⁰"]
    C -->|segue il decadimento| D["η → γγ e π⁰ → γγ"]
    D -->|produce| E["Protone e quattro fotoni uscenti"]
    E -->|fornisce le particelle a| F(["GEANT4"])
    F -->|posiziona| G["Particelle al vertice nella targhetta"]
    G -->|seguite dal trasporto| H["Passaggio nei materiali e nei rivelatori"]
    H -->|seguito da| I["Digitizzazione: elettronica, soglie, risoluzioni e inefficienze"]
    I -->|seguita da| J["Ricostruzione"]
    J -->|produce| K["Osservabili confrontabili con i dati"]
    K -->|usate nel| L(["Training BDT"])
    L -->|seguito da| M["Validazione indipendente"]
    M -->|comprende| N(["Efficienza e bias dopo il taglio BDT"])

    A -->|fornisce informazioni vere per| O["Etichette e controlli"]
```

### 2.2. Significato della validazione del generatore

- «Validare il generatore» significa:
  - verificare che sia adatto alla misura da effettuare;
  - quantificare quanto le sue approssimazioni modifichino:
    - l’efficienza;
    - il risultato finale.

### 2.3. Livelli di verifica

- **Correttezza del generatore**
  - Verificare:
    - conservazione dell’energia e dell’impulso;
    - masse;
    - soglie;
    - decadimenti;
    - pesi;
    - correttezza del campionamento.
  - Negli appunti è indicata la presenza nel repository di [test dedicati, riga 11](/Users/tonyf/Work/GRAAL/GRAAL_Analysis/03_mc_simulation/tests/test_generator_truth.py:11).

- **Modello della reazione**
  - Confrontare con misure pubblicate corrette per accettanza o con modelli dichiarati:
    - distribuzioni energetiche;
    - distribuzioni angolari;
    - masse dei sottosistemi.
  - Per ηπ⁰, includere anche:
    - massa pπ⁰;
    - massa pη;
    - relative correlazioni.

- **Risposta del detector**
  - Dopo GEANT4, digitizzazione e ricostruzione, confrontare con dati di controllo:
    - risoluzioni;
    - molteplicità;
    - energie;
    - angoli;
    - PID;
    - soglie.

- **BDT e misura finale**
  - Effettuare test su eventi indipendenti.
  - Controllare:
    - efficienza dopo il taglio BDT;
    - distorsioni nelle masse;
    - possibile bias sulle osservabili fisiche.

### 2.4. Livello corretto del confronto con i dati

- Gli eventi generati prima del detector non vanno confrontati direttamente con i dati misurati.
- I confronti possibili sono:
  - eventi generati con distribuzioni sperimentali già corrette;
  - simulazione ricostruita con dati allo stesso livello.
- Nel confronto tra simulazione ricostruita e dati occorre tenere conto dei fondi.

**Schema: Livelli di validazione e confronti ammissibili**

```mermaid
flowchart TD
    V(["Validazione del generatore e della catena"]) -->|comprende| G["Correttezza del generatore"]
    V -->|comprende| R["Modello della reazione"]
    V -->|comprende| D["Risposta del detector"]
    V -->|comprende| B["BDT e misura finale"]

    G -->|verifica| G1["Energia, impulso, masse, soglie, decadimenti, pesi e campionamento"]
    R -->|confronta| R1["Distribuzioni energetiche, angolari e masse dei sottosistemi"]
    R1 -->|con| R2["Misure corrette per accettanza o modelli dichiarati"]
    D -->|confronta dopo ricostruzione| D1["Risoluzioni, molteplicità, energie, angoli, PID e soglie"]
    D1 -->|con| D2["Dati di controllo"]
    B -->|verifica su eventi indipendenti| B1["Efficienza dopo il taglio, distorsioni nelle masse e bias"]

    T(["Eventi prima del detector"]) -->|confrontabili con| T1["Distribuzioni sperimentali già corrette"]
    S(["Simulazione ricostruita"]) -->|confrontabile allo stesso livello con| S1["Dati misurati, tenendo conto dei fondi"]
```

### 2.5. Percorso concreto proposto per GRAAL

- Verificare il generatore.
- Passare attraverso GEANT4 e una risposta del detector verificata sui dati.
- Applicare ricostruzione e variabili comuni ai dati.
- Eseguire training e scelta della soglia su campioni dedicati.
- Eseguire un test finale indipendente.
- Valutare:
  - efficienza dopo la selezione BDT;
  - bias dopo la selezione BDT.

## 3. Esempi sperimentali di uso dei BDT

Gli esempi seguenti sono indicati negli appunti come verificati.

### 3.1. LHCb: analisi Λb → J/ψK⁻p

- Il segnale è generato uniformemente nello spazio delle fasi.
- La simulazione del detector usa GEANT4.
- Il BDT è allenato usando:
  - segnale simulato;
  - fondo preso dalle sideband dei dati, cioè dalle regioni laterali al picco.
- È un esempio di:
  - generazione;
  - simulazione completa;
  - classificatore.
- Riferimento indicato:
  - articolo, sezione «Analysis and results».
- **[NON CHIARO]** Mancano titolo completo, autori, anno e collegamento bibliografico dell’articolo.

### 3.2. CALICE/SDHCAL: identificazione di particelle

- Lo studio confronta:
  - training con campioni GEANT4;
  - training misto simulazione/dati.
- Verifica sui dati del fascio di test:
  - variabili;
  - risposta del BDT.
- È un esempio di PID:
  - il problema è diverso da quello dell’analisi GRAAL;
  - mostra il ruolo dei controlli sperimentali.
- Riferimento indicato:
  - articolo, §3.2.
- **[NON CHIARO]** Mancano titolo completo, autori, anno e collegamento bibliografico dell’articolo.

## 4. Ruoli dei BDT e ricostruzione del pairing

### 4.1. Stage-1: classificazione dell’evento

- Stage-1 era un BDT binario.
- Il suo compito era classificare l’intero evento come:
  - segnale;
  - fondo.
- La domanda a cui risponde è:
  - «L’evento assomiglia a segnale oppure a fondo?».

### 4.2. Stage-2 storico: scelta del pairing

- Stage-2 era un BDT multiclasse.
- Il suo compito era scegliere quale delle tre divisioni dei quattro fotoni corrispondesse al pairing corretto.
- La domanda a cui rispondeva è:
  - «Quale delle tre divisioni dei quattro fotoni corrisponde ai mesoni corretti?».
- Occorre distinguere:
  - tre divisioni dei quattro fotoni in coppie;
  - due attribuzioni η/π⁰ per ciascuna divisione;
  - sei assegnazioni complessive.
- Il vecchio Stage-2 riduceva il problema a tre classi:
  - ordinando le coppie per massa.
- Questa scelta va riesaminata.

### 4.3. Informazioni utilizzate dal BDT

- Il BDT combina 26 variabili.
- Può imparare anche relazioni non lineari tra le variabili.
- Due eventi con identico χ² possono ricevere score diversi perché differiscono, per esempio:
  - nelle energie dei fotoni;
  - nella cinematica del protone;
  - negli angoli.
- Il vantaggio potenziale consiste nello sfruttare:
  - informazioni che un singolo taglio sul χ² non distingue;
  - correlazioni tra le variabili.
- **[NON CHIARO]** Gli appunti non elencano le 26 variabili e non specificano qui a quale configurazione del BDT si riferiscano.

### 4.4. Metodi di pairing utilizzati in finali vicini

- **GRAAL, ηπ⁰**
  - Confronta sei configurazioni.
  - Sceglie quella con le masse delle coppie più vicine a η e π⁰.
  - Riferimento:
    - Ajaka et al., 2008.

- **A2/MAMI, πη**
  - Minimizza il χ² sulle combinazioni.
  - Usa incertezze sulle masse calcolate evento per evento.
  - Riferimento:
    - Käser et al., §4, Eq. 8.

- **CBELSA/TAPS, π⁰η**
  - Usa:
    - ricostruzione combinatoria;
    - fit cinematici vincolati.
  - Risolve le ambiguità attraverso la probabilità del fit.
  - Riferimento:
    - Gutz et al., §5.2.

- Nei casi direttamente confrontabili, i riferimenti tradizionali sono:
  - compatibilità delle masse;
  - fit cinematici.
- Un fit cinematico completo usa:
  - conservazione dell’energia e dell’impulso;
  - incertezze sperimentali.
- È più articolato del χ² sulle due masse usato nell’analisi descritta negli appunti.
- **[NON CHIARO]** Mancano i riferimenti bibliografici completi dei lavori citati.

### 4.5. Proposta di confronto per il pairing

- Il BDT è una scelta valida per il pairing.
- Non è stato dimostrato che sia la scelta migliore.
- Come primo confronto ML semplice, negli appunti è proposto:
  - un BDT che assegni un punteggio a ciascuna combinazione.
- Il metodo migliore deve essere stabilito dal benchmark.

**Schema: Ruoli dei BDT e struttura del pairing**

```mermaid
flowchart TD
    B(["BDT nell'analisi"]) -->|classificazione dell'evento| S1(["Stage-1 binario"])
    B -->|ricostruzione del pairing| S2(["Stage-2 storico multiclasse"])

    S1 -->|risponde alla domanda| Q1["Evento simile a segnale o fondo?"]
    S2 -->|risponde alla domanda| Q2["Quale delle tre divisioni corrisponde ai mesoni corretti?"]

    P(["Quattro fotoni"]) -->|ammettono| D["Tre divisioni in coppie"]
    D -->|ciascuna con| A["Due attribuzioni η/π⁰"]
    A -->|danno in totale| T["Sei assegnazioni"]
    T -->|ridotte ordinando le coppie per massa| C["Tre classi nello Stage-2 storico"]
    C -->|richiedono| R["Riesame della scelta"]

    M(["Proposta di confronto ML"]) -->|assegna| SC["Punteggio BDT a ciascuna combinazione"]
    SC -->|da valutare tramite| BM(["Benchmark del pairing"])
```

### 4.6. Errori residui di pairing

- Misurare gli errori di pairing significa:
  - usare il segnale MC, per il quale sono noti i genitori dei fotoni;
  - contare quante volte vengono scelte coppie sbagliate.
- Gli errori residui erano stati misurati nello studio storico.
- Il vecchio confronto **97,51% contro 98,33%** rispondeva a questa domanda sul campione di allora.
- **[NON CHIARO]** Gli appunti non specificano:
  - quale metodo corrisponda a ciascuna percentuale;
  - la definizione esatta della metrica;
  - il campione e le selezioni usati.
- La nuova verifica richiesta è:
  - quanto pairing sbagliato rimane dopo Stage-1 e le selezioni attuali;
  - usando una risposta del rivelatore più realistica.
- Negli appunti è riportato che questa misura aggiornata non è stata trovata nei report consultati.
- **[NON CHIARO]** I report consultati non sono identificati.

## 5. Confronto controllato tra metodi di selezione e pairing

### 5.1. Varianti da confrontare

- **Tradizionale**
  - Selezione segnale/fondo:
    - criteri fisici;
    - tagli convenzionali.
  - Pairing:
    - χ².

- **Ibrida attuale**
  - Selezione segnale/fondo:
    - criteri comuni;
    - Stage-1 BDT.
  - Pairing:
    - χ².

- **Due BDT**
  - Selezione segnale/fondo:
    - criteri comuni;
    - Stage-1 BDT.
  - Pairing:
    - Stage-2 BDT.

### 5.2. Impostazione dell’esperimento controllato

- Il confronto è proposto come esperimento controllato per l’articolo.
- Deve usare:
  - gli stessi campioni indipendenti;
  - criteri comuni dichiarati.
- Deve confrontare:
  - efficienza;
  - fondo residuo;
  - pairing corretto;
  - bias sull’osservabile.
- **[NON CHIARO]** Gli appunti non elencano i criteri comuni né i tagli convenzionali da usare nel confronto.

### 5.3. Confronto a parità di segnale conservato

- Il confronto a parità di segnale conservato va incluso nello studio.
- Sugli stessi eventi di test indipendenti, per ciascun metodo, la domanda è:
  - «Conservando, per esempio, il 90% del segnale, quanto fondo passa?».
- Il confronto va ripetuto:
  - a diverse efficienze;
  - per canale di fondo;
  - per energia;
  - per topologia.
- Questo permette di distinguere:
  - un classificatore migliore;
  - una selezione semplicemente più severa.

**Schema: Confronto controllato dei metodi**

```mermaid
flowchart TD
    C(["Confronto controllato"]) -->|usa| I["Stessi campioni indipendenti e criteri comuni dichiarati"]

    I -->|valuta| T(["Tradizionale"])
    I -->|valuta| H(["Ibrida attuale"])
    I -->|valuta| B(["Due BDT"])

    T -->|selezione| T1["Criteri fisici e tagli convenzionali"]
    T1 -->|pairing| T2["χ²"]

    H -->|selezione| H1["Criteri comuni e Stage-1 BDT"]
    H1 -->|pairing| H2["χ²"]

    B -->|selezione| B1["Criteri comuni e Stage-1 BDT"]
    B1 -->|pairing| B2["Stage-2 BDT"]

    T2 -->|misurato con| M["Efficienza, fondo residuo, pairing corretto e bias"]
    H2 -->|misurato con| M
    B2 -->|misurato con| M

    M -->|include| E["Fondo accettato a parità di segnale conservato"]
    E -->|ripetuto per| R["Diverse efficienze, canali di fondo, energie e topologie"]
```

### 5.4. Risultato osservato e dimostrazione ancora richiesta

- È riportato come osservato:
  - «Il BDT produce un campione con forme più favorevoli».
- Richiede un confronto quantitativo dedicato:
  - «A parità di segnale conservato, elimina più fondo del metodo tradizionale».
- **[NON CHIARO]** Gli appunti non identificano le distribuzioni o i criteri con cui le forme sono state giudicate «più favorevoli».

## 6. Bilanciamento del training e soglia operativa

### 6.1. Distinzione tra prior e soglia

- Il bilanciamento può incidere:
  - non è ancora noto quanto incida nel caso dell’analisi descritta.
- Occorre distinguere:
  - **prior di training**:
    - quanto peso dare complessivamente a segnale e fondo;
  - **soglia operativa**:
    - quanto essere selettivi dopo l’addestramento.

### 6.2. Valore di riferimento 0,5

- Il valore 0,5 è indicato come:
  - un punto di partenza ragionevole;
  - non un ottimo dimostrato.
- Cambiarlo può modificare l’addestramento.
- Inoltre dipendono dalla miscela valutata:
  - precisione;
  - F1;
  - soglia.
- **[NON CHIARO]** Il contesto collega 0,5 al bilanciamento, ma non ne definisce formalmente il significato: frazione di segnale, peso normalizzato o altro parametro.

### 6.3. Criterio di scelta della soglia nel codice descritto

- Nel codice indicato negli appunti come attuale:
  - la soglia massimizza F1 pesato sulla validazione.
- Questo non equivale necessariamente a:
  - minimizzare l’incertezza sull’asimmetria.
- **[NON CHIARO]** Non sono indicati:
  - la versione del codice;
  - la definizione dei pesi;
  - il campione di validazione.

### 6.4. Studio proposto

- Mantenere 0,5 come riferimento.
- Confrontare alcuni bilanciamenti alternativi sulla validazione.
- Per la scelta finale considerare:
  - fondo residuo;
  - segnale conservato;
  - bias dell’osservabile;
  - incertezza dell’osservabile.
- Il campione di test finale deve restare escluso da queste scelte.

**Schema: Bilanciamento, soglia e separazione del test finale**

```mermaid
flowchart TD
    P(["Scelta del bilanciamento"]) -->|distingue| PR["Prior di training: peso complessivo di segnale e fondo"]
    P -->|distingue| SO["Soglia operativa: selettività dopo il training"]

    PR -->|proposta di studio| V["Confronto sulla validazione: riferimento 0,5 e alternative"]
    V -->|valuta| M["Fondo residuo, segnale conservato, bias e incertezza"]
    SO -->|nel codice descritto| F["Massimizzazione di F1 pesato sulla validazione"]
    F -->|non garantisce| U["Minima incertezza sull'asimmetria"]

    M -->|orienta| S(["Scelta finale"])
    T(["Campione di test finale"]) -->|resta escluso da| S
```

## 7. Asimmetrie, accordo con Ajaka e affidabilità della misura

### 7.1. Significato dell’accordo con il riferimento

- L’accordo con Ajaka è un’evidenza positiva che il metodo sta funzionando.
- Il passo mancante è dimostrare quanto il metodo possa essere sbagliato:
  - anche quando restituisce risultati compatibili con il riferimento.
- Risultati compatibili possono contenere:
  - un piccolo errore sistematico;
  - nascosto dentro le barre d’errore.

### 7.2. Efficienza nelle asimmetrie e nelle sezioni d’urto

- Per le asimmetrie, un’efficienza comune alle due polarizzazioni può cancellarsi nel rapporto.
- È quindi possibile ottenere una buona Σ:
  - senza conoscere perfettamente l’efficienza assoluta.
- L’efficienza assoluta diventa indispensabile:
  - per le sezioni d’urto.

### 7.3. Esempio inventato: compatibilità e bias

- L’esempio seguente è inventato:
  - Ajaka: Σ = 0,40 ± 0,10;
  - analisi descritta negli appunti: Σ = 0,44 ± 0,10.
- I risultati sono compatibili.
- Il confronto, però, non distingue tra:
  - un metodo che restituisce il valore corretto con una normale fluttuazione statistica;
  - una selezione o un BDT che sposta sistematicamente Σ di +0,05.
- Entrambi i casi possono produrre:
  - un grafico apparentemente in accordo con Ajaka.

### 7.4. Prova con valore iniziale noto

- Per distinguere i due casi:
  - generare eventi con Σ = 0,40;
  - applicare l’intera analisi;
  - ripetere su campioni indipendenti.
- Se mediamente si recupera:
  - **0,40**:
    - non viene rilevato uno spostamento, entro la precisione del controllo;
  - **0,45**:
    - l’analisi introduce un bias di circa +0,05;
    - il bias va capito e trattato.
- Questo non significa che i risultati ottenuti siano sbagliati.
- L’accordo osservato è incoraggiante.
- Per dichiarare l’affidabilità occorre anche stabilire:
  - «Quanto potrebbe spostare il risultato il nostro metodo?»;
  - «Questo effetto è incluso nell’incertezza riportata?».

## 8. Verifiche ancora necessarie

### 8.1. Chiusura dell’intera analisi

- Generare asimmetrie note:
  - includendo Σ = 0.
- Attraversare l’intera catena:
  - risposta del rivelatore;
  - ricostruzione;
  - selezione;
  - BDT.
- Verificare:
  - recupero del valore iniziale;
  - affidabilità degli errori.
- Esistono già test dell’estimatore.
- Manca la dimostrazione fisica completa.
- **[NON CHIARO]** Gli appunti non identificano i test dell’estimatore né il loro ambito di copertura.

**Schema: Chiusura dell’analisi e ricerca del bias**

```mermaid
flowchart TD
    A(["Asimmetria iniziale nota"]) -->|include il controllo| Z["Σ = 0"]
    A -->|assegnata agli| G["Eventi generati"]
    G -->|attraversano| R["Risposta del rivelatore"]
    R -->|seguita da| C["Ricostruzione"]
    C -->|seguita da| S["Selezione e BDT"]
    S -->|producono| M["Asimmetria misurata"]
    M -->|confrontata con il valore iniziale su campioni indipendenti| V(["Verifica di chiusura"])
    V -->|controlla| B["Bias"]
    V -->|controlla| E["Affidabilità degli errori"]

    X(["Esempio inventato: Σ iniziale = 0,40"]) -->|recupero medio| X1["0,40: nessuno spostamento rilevato entro la precisione del controllo"]
    X -->|recupero medio| X2["0,45: bias di circa +0,05 da capire e trattare"]
```

### 8.2. Stabilità della selezione sui dati

- Variare:
  - soglia BDT;
  - selezioni di massa.
- Confrontare:
  - periodi;
  - UV/VIS;
  - core/tails;
  - due estimatori.
- Quantificare gli spostamenti:
  - considerando che i campioni condividono eventi.
- **[NON CHIARO]** Non sono definiti negli appunti:
  - periodi da confrontare;
  - categorie UV/VIS;
  - categorie core/tails;
  - identità dei due estimatori;
  - intervalli di variazione di soglie e selezioni.

### 8.3. Fondo residuo e sistematiche

- Stimare:
  - contaminazione residua;
  - asimmetria del fondo.
- Propagare, con le correlazioni, le incertezze su:
  - polarizzazione;
  - flussi relativi;
  - selezione;
  - modello;
  - binning.
- Una buona ROC non completa questo lavoro.

### 8.4. Qualificazione della risposta GEANT4

- Confrontare con controlli sperimentali:
  - PID;
  - risoluzioni;
  - molteplicità.
- Risolvere i domini di risposta attualmente non disponibili:
  - prima di interpretarli come perdite fisiche.
- **[NON CHIARO]** Gli appunti non specificano quali domini di risposta siano attualmente non disponibili.

## 9. Domande aperte e contesto mancante

### 9.1. Riferimenti, versioni e materiali citati

- **[NON CHIARO]** A quali date e versioni del codice si riferiscono:
  - la catena definita «attuale»;
  - l’uso dello smearing;
  - la variante ibrida;
  - la scelta della soglia tramite F1 pesato?
- **[NON CHIARO]** Quali sono i riferimenti bibliografici completi degli studi:
  - LHCb su Λb → J/ψK⁻p;
  - CALICE/SDHCAL sulla PID;
  - Ajaka et al., 2008;
  - Käser et al.;
  - Gutz et al.?
- **[NON CHIARO]** Quali report sono stati consultati per cercare la misura aggiornata degli errori di pairing?
- **[NON CHIARO]** Quali test dell’estimatore sono già presenti e quali aspetti coprono?

### 9.2. Configurazione dei BDT e del pairing

- **[NON CHIARO]** Quali sono le 26 variabili citate e a quale configurazione del BDT si riferiscono?
- **[NON CHIARO]** Quali metodi corrispondono al confronto storico 97,51% contro 98,33%?
  - Qual è la metrica esatta?
  - Quali campioni e selezioni furono usati?
- Quanto pairing sbagliato rimane:
  - dopo Stage-1;
  - dopo le selezioni attuali;
  - con una risposta del rivelatore più realistica?
- Come va riesaminata la riduzione:
  - da sei assegnazioni;
  - a tre classi mediante ordinamento per massa?
- Quale metodo di pairing risulta migliore nel benchmark?

### 9.3. Bilanciamento, soglia e confronto dei metodi

- **[NON CHIARO]** Che cosa rappresenta esattamente il valore 0,5?
- **[NON CHIARO]** Come sono definiti i pesi di F1 e il campione di validazione?
- Quanto incide il bilanciamento nel caso dell’analisi descritta?
- Quale scelta di bilanciamento e soglia offre il risultato migliore considerando:
  - segnale conservato;
  - fondo residuo;
  - bias;
  - incertezza dell’osservabile?
- **[NON CHIARO]** Quali criteri comuni e tagli convenzionali devono essere usati nel confronto?
- **[NON CHIARO]** Quali distribuzioni sono state giudicate «più favorevoli» dopo il BDT e secondo quali criteri?
- A parità di segnale conservato, quanto fondo elimina ciascun metodo:
  - per canale;
  - per energia;
  - per topologia?

### 9.4. Risposta del rivelatore e affidabilità della misura

- **[NON CHIARO]** Quali domini della risposta GEANT4 non sono attualmente disponibili?
- **[NON CHIARO]** Quali periodi, categorie UV/VIS, categorie core/tails e due estimatori devono essere confrontati?
- **[NON CHIARO]** Quali intervalli di variazione devono essere usati per:
  - soglia BDT;
  - selezioni di massa?
- L’intera analisi recupera asimmetrie note, inclusa Σ = 0?
- Gli errori riportati hanno l’affidabilità richiesta nella prova di chiusura?
- Quali sono:
  - la contaminazione residua;
  - l’asimmetria del fondo?
- Quanto può spostare il risultato il metodo di analisi?
- Questo possibile spostamento è incluso nell’incertezza riportata?