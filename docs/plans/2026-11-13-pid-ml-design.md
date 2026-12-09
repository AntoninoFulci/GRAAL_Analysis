# Design del confronto PID storico / ML

Data: 13 novembre 2026. Stato: Primo blocco approvato dall’utente il 13 novembre 2026; protocollo di training ancora da definire.
Questo documento non autorizza training, campagne scientifiche, merge o pubblicazione.
Il primo blocco approvabile è l'interfaccia PID intercambiabile h70 -> h80:
storico equivalente e percorso ML predisposto e verificabile con scorer deterministico.
Non richiede un modello fisico pronto; controlli, training e scelta avanzata seguono l'inventario.

## Intento e scelte approvate

Confrontare l'identificazione delle particelle mediante i tagli storici con una PID ML
applicata ai segnali aggregati raw h70, prima della selezione PID.
Il primo ambito comprende candidati carichi centrali e forward, con decisioni protone/pione.
La PID dei neutri è esclusa da questo studio.

Il flusso diretto scelto dall'utente è:

```text
stesso h70 -> PID storica -> h80 storico -> catena esistente -> plot e osservabili
          -> PID ML      -> h80 ML      -> stessa catena   -> plot e osservabili
```

La PID ML sostituisce la decisione dei contorni; non sostituisce ricostruzione,
pairing, BDT cinematico o estrazione delle osservabili.
L'utente valuterà i risultati e deciderà l'eventuale adozione.
Non è previsto un gate automatico di adozione basato su una metrica.
I controlli di correttezza software servono a rendere interpretabile il confronto.

## Alternative considerate

- **Flusso diretto h70 -> h80:** scelto dall'utente, mantenendo la catena a valle comune.
- **Archivio offline di candidati:** considerato ma non scelto; non è un requisito architetturale.
- **Input post-PID o h85:** inadeguato a confrontare candidati già eliminati dalla PID storica.
  Non consente di misurare correttamente recuperi e perdite rispetto allo stesso input.

## Confine attuale verificato

`01_pre_analysis/PreAnalysis.C` legge h70 e decide la PID durante la costruzione di h80.
I candidati centrali carichi hanno `Itipo_track` 13/14; i contorni dati usano
`Eclusc_track` e `Dedx_track`, con precedenza protone.
Nel forward la decisione usa TOF, perdita di energia e associazione detector.
Le politiche storiche MC sono distinte dai contorni dati dipendenti dalla run.
Le esclusioni detector per periodo, compreso il forward inutilizzabile, restano applicate.

Un candidato centrale fuori dai contorni non viene conservato nelle liste PID fisiche.
Il payload diagnostico h80 esistente non costituisce una tabella completa dei segnali pre-PID.
La ricostruzione richiede poi esattamente un protone: partire da quel livello sarebbe tardivo.
Lo schema h70 dichiara misure aggregate, tempi, angoli, tipi e associazioni;
la loro presenza non dimostra qualità e completezza su tutte le run.

## Proposta tecnica di integrazione

Le indicazioni di questa sezione sono proposte implementative, non ulteriori scelte dell'utente.
Introdurre al confine PID di `PreAnalysis` una selezione esplicita tra policy storica e ML.
Conservare il percorso storico e i default attuali, compresa la risoluzione automatica dati/MC.
Riutilizzare il medesimo codice di costruzione delle particelle h80 dopo la decisione PID.
Non duplicare formule cinematiche, gestione delle associazioni o selezioni dei neutri.

`scripts/run_preanalysis.py` è il punto naturale per dichiarare modalità, modello e configurazione,
validare gli input e propagare manifest/provenienza verso il macro C++.
Il modello riceve i segnali raw del candidato e produce score e una decisione protone/pione.
Formato del bundle, runtime d'inferenza e adattatore concreto restano da scegliere dopo l'inventario.
Non si assume già disponibile una libreria o un formato di esportazione adeguato.
Non usare come feature indipendente un impulso derivato assumendo già l'identità di protone.

Mantenere h80 compatibile con i consumatori esistenti senza riscrivere ricostruzione o Fortran.
Preservare qualità degli input, validità cinematica e semantica delle esclusioni detector.
L'eventuale gestione di ambiguità e sovrapposizioni richiede una decisione esplicita e documentata.
La regola ML va fissata sui controlli prima dell'uso scientifico; non è approvata la perdita degli ambigui.
Il contratto resta protone/pione e il ramo storico conserva la propria regola di classificazione.
Uno score non diventa automaticamente peso fisico o accettanza.

## Identità, output e provenienza

Produrre rami storico e ML in destinazioni disgiunte, senza sovrascrivere prodotti esistenti.
Per lo studio diagnostico usare un root esplicito `results_test/<campagna>/`.
Le identità degli input devono essere verificabili mediante file, hash ed entry originale;
l'identità candidata deve includere detector e posizione nell'ordine originale o equivalente verificato.
Non si impone qui un nuovo schema persistente arbitrario: il contratto sarà definito al confine effettivo.
Conservare denominatori, eventi senza tagger e motivi di esclusione per una cutflow confrontabile.

La provenienza ML deve dichiarare almeno modello/versione/hash, runtime e configurazione,
nomi/ordine/unità/trasformazioni delle feature, trattamento delle assenze, soglie e regola di decisione,
dominio previsto, controlli usati e identità degli split e degli input.
Distinguere score, eventuale calibrazione e decisione finale.
Questa configurazione è separata dai 26 input del BDT cinematico, il cui contratto resta invariato.
Propagare la policy PID attraverso h80 e ricostruzione, conservando schema 2 e `pairing_missing_mass`.
Preservare bundle, provenienza e risultati storici senza riscriverli per adeguarli al nuovo studio.

## Prima fase: infrastruttura e inventario

Prima di un training scientificamente valido occorre definire il protocollo delle etichette.
Controlli cinematici indipendenti, loro contaminazione e copertura non sono ancora validati.
Le etichette ottenute solo dai contorni misurerebbero principalmente emulazione della PID storica.
Truth matching MC e applicabilità della risposta simulata richiedono verifica; MC non è verità dati automatica.

Inventariare segnali, unità, assenze, associazioni, numerosità e copertura per detector/run/periodo.
Run1321 e run1324 sono candidate per fattibilità; non bastano a definire uno split scientifico.
Run1324 non è dichiarata test blind: eventuale uso precedente va ricostruito.
La coorte `data_test/sample/` risulta assente nel contesto attuale:
non ricostruirla né sostituirla con full h80 o altri campioni.
Risorse, numerosità utilizzabili, costi e tempi non sono ancora noti.

## Modelli e protocollo scientifico da definire

Usare una nuova BDT PID come baseline supervisionata, distinta dal BDT cinematico della catena.
Selezionare un candidato foundation tabulare dopo avere valutato dati, riproducibilità e dipendenze.
T-JEPA rimane un secondo studio separato, con confronto della stessa rete senza pretraining.
Non sommare tecnologie prima di avere una baseline e un problema misurato.

Separare train, tuning, calibrazione e test per run/evento, evitando candidati correlati tra split.
Anche il pretraining non supervisionato deve escludere il test finale nella valutazione induttiva.
Un eventuale protocollo transduttivo richiede dichiarazione e confronto separati.
Congelare soglie e configurazione sui controlli prima di osservare i risultati finali.
Confrontare a contaminazione/efficienza comparabili dove misurabili, dichiarando copertura e incertezze.
Non scegliere soglie perché producono una Sigma vicina a un valore atteso.

## Confronto a valle e invarianti

Mantenere identiche configurazioni di ricostruzione, pairing, BDT cinematico e selezioni a valle.
A parità di input h70, identità/specie dei candidati e pairing, i due rami devono
produrre gli stessi quadrivettori e le stesse masse.
Cambiare candidato può invece cambiare pairing e masse: distinguere questo effetto da errori software.
Separare eventi comuni, recuperati dal ML e persi rispetto allo storico, con denominatori espliciti.
Esaminare masse, fondi, Dalitz, angoli, stati di polarizzazione e asimmetrie/Sigma.
Riportare dipendenze da energia, periodo e detector, evitando conclusioni dalla sola ROC globale.
Usare esposizioni, accettanza, binning e convenzioni ratio/likelihood coerenti tra i due rami.
Per differenze correlate, prevedere bootstrap appaiato per run con limiti e assunzioni dichiarati.
Non forzare uguaglianza degli azimut tra stati polarizzati né cancellare differenze fisiche di periodo.

## Verifiche necessarie prima del confronto scientifico

- Equivalenza del percorso storico dopo l'introduzione dell'interfaccia PID.
- Scorer deterministico esclusivamente di test per routing, schema h80 e identità evento/candidato:
  non è un modello per uso scientifico né un fallback della modalità ML.
- Richiesta ML senza modello valido o con schema/input richiesto assente o incompatibile:
  fallimento esplicito, senza fallback silenzioso.
- Misure detector mancanti previste dal contratto del modello: gestione della missingness documentata,
  distinta da un errore di schema e senza abort generico.
- Integrazione downstream e propagazione della provenienza schema 2 / `pairing_missing_mass`.
- Smoke limitato entro perimetro di implementazione approvato, con configurazione, input e limiti dichiarati.

Le verifiche sintetiche provano il cablaggio software, non identificazione fisica o superiorità del ML.
Conservare log necessari e rimuovere artefatti riproducibili esaurita la loro funzione.

## Rischi, decisioni aperte e milestone

Shift MC/dati e tra periodi, controlli contaminati, selezione indotta dalla PID e assenze non casuali
possono introdurre bias. La discrepanza centrale già documentata non autorizza correzioni empiriche.
Nessuna promessa di performance, precisione finale, originalità o pubblicabilità segue da questo design.

Restano aperti: protocollo etichette, specie effettivamente distinguibili, feature utilizzabili,
domini e split, modello/runtime, calibrazione, soglie, ambiguità e risorse.
Milestone 1: inventario e contratto minimo d'interfaccia, con limiti delle etichette espliciti.
Milestone 2: nuovo branch, implementazione del routing e verifiche software con scorer deterministico.
Milestone 3: protocollo scientifico definito e successiva valutazione dei modelli autorizzata.
Milestone 4: h80 appaiati, catena comune, confronto fisico e decisione dell'utente sull'adozione.
Il lavoro futuro deve preservare modifiche concorrenti; nessun merge o push è autorizzato.
