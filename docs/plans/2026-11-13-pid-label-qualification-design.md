# Qualificazione delle etichette PID prima del primo BDT

13 novembre 2026 — **protocollo e split approvati dall'utente** (Europe/Rome).
Risposta esatta: «Approvo protocollo e split». L'approvazione estende il percorso h70→ML→h80 al protocollo di qualificazione qui descritto.
Il lavoro tecnico della seconda fase è autorizzato nel suo ambito scientifico; le diagnostiche bounded precedenti restano evidenza esplorativa.

## Obiettivo e punto di partenza

Costruire controlli dati indipendenti dai segnali PID del candidato e qualificare errore di assegnazione, contaminazione e dominio prima di allenare il primo BDT.
Il risultato utile può essere anche l'assenza di etichette sufficientemente supportate in un dominio: i casi ambigui non vanno forzati.
Il [dossier corrente](../../results_test/pid_label_feasibility_20261113/label_readiness.md) riassume formule, conteggi e limiti;
la [revisione scientifica](../../results_test/pid_label_feasibility_20261113/scientific_review.md) ne valuta l'interpretazione.

Le due passate dati riguardano gli stessi 8192 eventi distinti (4096/run), non 16384 eventi indipendenti.
Il controllo π0p contiene 143 compatibilità evento/combinazione a ≤10° nelle bande esplorative dichiarate, 95 centrali e 48 forward.
ηp contiene 12 eventi e 13 combinazioni; nπ soltanto due match centrali e nessuno forward.
Tre direzioni cariche danno 636 eventi, 403 soluzioni con momenti positivi;
una griglia illustrativa produce 86 compatibilità e 172 ruoli pionici (114 centrali/58 forward), senza etichette validate.
I 29 eventi senza i flag osservati non sono un sottoinsieme dimostrato più puro.

## Approcci e scelta approvata

| Approccio | Utilità | Limite e collocazione approvata |
| --- | --- | --- |
| γγ(π0/η)p sui dati | Riferimento protonico centrale/forward da informazione neutra | Coppie, fondo e risposta neutra da qualificare; percorso principale protoni |
| γp→pππ da tre direzioni | Ruoli p e π in entrambi i rivelatori senza segnali PID carichi | Identità, risoluzione e wrong assignment da qualificare; percorso principale per entrambe le specie |
| nπ da neutron hypothesis | Controllo alternativo della copertura | Supporto forward assente nelle finestre, ipotesi TOF/neutrone non certificata; secondario |
| MC con contributori | Debug e verifica truth attraverso i componenti | PDG dell'evento insufficiente, link misti e BGO truth mancante nel compact; supporto separato |

Questa priorità fa parte del protocollo approvato; non equivale a etichette già qualificate.
Un futuro piccolo pilot MC può usare l'esistente `--storage full` per conservare step BGO track/parent/PDG;
non è avviato qui e richiede runtime/input dichiarati, join offline e verifica delle miscele.
Non modifica snapshot protetti o sorgenti per ottenere retroattivamente truth dal compact.

## Protocollo di qualificazione

### 1. Identità prima delle ipotesi fisiche

Verificare nei file misurati cardinalità e domini completi BGO/barrel/cilindro e PC/OW/RW;
distinguere riga barrel grezza e barra fisica, verificare uso singolo dei riferimenti e collisioni fra candidati/ipotesi.
Il check corrente dei limiti superiori riguarda soltanto il cilindro: BGO/barrel restano aperti.
Itipo13 ha legittimamente cilindro zero e angoli BGO; Itipo14 dispone degli angoli delle camere cilindriche.
Non applicare automaticamente un taglio di qualità sull'assenza del cilindro.
Riferimenti condivisi e vicinanza geometrica vanno segnalati, senza fusioni automatiche o certificazione di unicità fisica.
Collegare, quando documentabile, la versione/build storica agli h70 effettivi; non assumere equivalenza dal solo sorgente presente.
Fonte: [contratto storico](../../results_test/pid_label_feasibility_20261113/identity_contract.md).

### 2. Conservazione e ipotesi esplicite

Usare P0=(Eγ+mp,0,0,Eγ), masse e unità documentate senza riscrivere convenzioni storiche.
Per γγ: Qp=P0−qγ1−qγ2; mantenere tutte le coppie e confrontare la direzione prevista con i candidati carichi.
Per tre direzioni: A=[n1 n2 n3], A·p=(0,0,Eγ), poi ra=Σi√(pi²+mi(a)²)−Eγ−mp per ciascuna delle tre assegnazioni protoniche.
Conservare tutte le tre ipotesi, segni dei momenti, fallimenti, residui firmati, alternative e gap.
Tre momenti positivi sono un requisito dell'ipotesi fisica, non prova del canale esclusivo.
Energia, dE/dx e TOF **del candidato carico da etichettare** non entrano nell'assegnazione.
La procedura γγ usa energia neutra; il controllo nπ usa TOF dell'altro oggetto neutro ipotizzato, con relativo modello da qualificare.

### 3. Risoluzione, fondo ed errore delle etichette

Costruire modelli angolari distinti per provenienza della direzione (tipo13/BGO, tipo14/camere, forward) e periodo.
Usare controlli γγ e MC validato dove applicabile, qualificando anche tagger/risposta neutra;
cond(A)<10⁶ evita quasi-singolarità numeriche ma non misura risoluzione fisica.
Propagare le incertezze attraverso solve, segni, assegnazione e passaggio delle soglie.
Studiare congiuntamente residui delle tre ipotesi, best=min|r| e gap: minimizzazione e selezione sul gap scolpiscono il fondo.
Confrontare modelli dichiarati di fondo/combinatorica e risoluzione su dati di sviluppo/validazione interna ai ruoli ammessi;
verificare closure e sensibilità a modelli alternativi, attività fotonica aggiuntiva e assegnazioni di massa errate.
Le bande laterali arbitrarie non forniscono da sole purezza o sottrazione del fondo.
Quantificare contaminazione, wrong assignment e incertezze per dominio; se non identificabili, dichiararne il limite e non produrre etichette affidabili per quel dominio.
Le soglie finali si definiscono sui controlli di sviluppo, poi si congelano prima dei ruoli successivi.
Nessun gate numerico di purezza è inventato qui; non ottimizzare su Sigma downstream o sull'aspetto dei picchi finali.

### 4. Prodotto di qualificazione e primo confronto futuro

Produrre solo dove supportate etichette e loro provenienza: identità file/hash, run, evento/entry, detector, slot originale,
ipotesi/alternative, versione del protocollo, dominio e incertezza; ambigui e unmatched restano tali.
Il dataset diagnostico e i flag di compatibilità non sono truth; il PDG MC del primario non etichetta automaticamente ogni candidato.
Prima baseline BDT prevista senza θ/φ, perché usati direttamente nelle etichette;
energia, dE/dx e TOF grezzi possono essere feature solo dove disponibili e con calibrazione qualificata.
Omettere gli angoli non rimuove bias, correlazioni cinematiche/strumentali o limiti di supporto.
Proporre modelli/domini separati centrale/forward se gli input differiscono, senza decidere ora architetture avanzate o runtime.
Training scientifico, confronto completo di fisica e adozione automatica sono fuori da questa fase; l'adozione resta successiva ai confronti A/B mostrati all'utente.

## Input, split approvato e isolamento del test

Le run1321/1324 sono già viste e disponibili: restano dati di sviluppo.
Dopo attivazione VPN, stat remoto ha verificato 1325/1326/1328/1329: rispettivamente 314539713, 198799949, 251098507, 347861032 byte.
Il totale è 1112299201 byte; hash remoti generati e acquisizione sequenziale in corso al momento della stesura.
Non si afferma acquisizione locale completata; nessuna distribuzione/etichetta dei nuovi input è stata ispezionata in questa ricognizione.
L'acquisizione dei byte e la verifica degli hash non costituiscono osservazione delle distribuzioni del holdout.

| Ruolo approvato | Run | Stato/limite |
| --- | --- | --- |
| Training/sviluppo | 1321 | Già osservata; non blind |
| Tuning | 1324 | Già osservata; non blind |
| Calibrazione | 1325,1326 | Nuovi input, da riservare prima di leggere feature/etichette |
| Test | 1328,1329 | Nuovi input, da riservare prima di leggere feature/etichette e pretraining |

Questo split è approvato; il manifest non è ancora congelato. Prima di leggere feature/etichette nuove, formalizzare manifest ruoli/identità e policy di accesso.
Nessun evento, candidato dello stesso evento, run o copia correlata attraversa gli split; escludere il test anche dal pretraining induttivo.
1322 resta esclusa da analisi/training/recovery. Auditare l'uso PID precedente di ogni run;
l'uso per condizioni target/fascio non implica automaticamente inidoneità a holdout PID.
Lo split approvato assegna le quattro nuove run per ordine cronologico, senza consultarne le distribuzioni: due per calibrazione e due per test.
Due run per ruolo limitano comunque robustezza e inferenza/bootstrap fra run; il solo periodo P/1998UV non dimostra generalizzazione o copertura VIS/altri periodi.
Tutte le quattro nuove run hanno così un ruolo pianificato; ruoli disgiunti e più run non garantiscono sufficienza scientifica.

## Milestone, requisiti e rischi

| Milestone | Evidenza richiesta prima di procedere |
| --- | --- |
| M1 — input e identità | Acquisizione autenticata, manifest dello split approvato formalizzato e congelato, domini e collisioni verificati |
| M2 — controlli qualificati | Modelli di risoluzione/fondo, propagazione, closure e sensibilità; copertura e limiti documentati |
| M3 — protocollo congelabile | Specie/ambigui, soglie e incertezze motivate, provenienza e split verificabili |
| M4 — primo BDT successivo | Disegno/implementazione dedicati dopo M3; nessun uso prematuro del test |

Servono riferimenti completi, calibrazioni/risoluzioni qualificate e modelli di fondo: non si presume che manchino dal progetto, ma non sono ancora qualificati per queste etichette.
Rischi principali: associazioni spurie, contaminazione non identificabile, selection sculpting, dominio ristretto e leakage da storia d'uso o copie degli input.
Anti-obiettivi: imitare i cut storici come truth, forzare etichette/charge sign, scegliere la griglia più bella, addestrare prima della qualifica o usare il test per riparare il protocollo.

Input autenticati e originali restano preservati senza overwrite; nessuna riscrittura di output storici, Fortran o snapshot GEANT4.
Nuovi prodotti diagnostici usano un root esplicito `results_test/<campagna>/`, con log/provenienza necessari e rimozione dei temporanei al termine.
Figure future dovranno essere collegate al dossier e distinguere ipotesi, fondo, incertezze e dominio; nessuna figura viene inventata in questo design.
Questioni per il builder: reperire provenienza build e calibrazioni applicabili; definire rappresentazione verificabile delle alternative e modelli identificabili entro i dati di sviluppo.
Nessun commit, cambio branch, codice o nuovo raw read è richiesto dalla sola manutenzione di questo design.
