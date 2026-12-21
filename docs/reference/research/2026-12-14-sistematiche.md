# Appunti sulle sistematiche del 14 dicembre 2026

**Campione locale UV 1998 e VIS 1999.** Questo estratto riunisce i controlli sul nominale e gli approfondimenti successivi. Le tre proiezioni condividono eventi. Per il confronto su tutti i periodi disponibili vedi gli [appunti sull’articolo](2026-12-21-metodo.md).

Il [piano del 10 dicembre](../../plans/2026-12-10-asymmetry-systematics.md) definisce come obiettivo la media di Σ nel bin vero, ponderata con la popolazione fisica non polarizzata. La modulazione dei candidati dipende anche da fondo, migrazioni e accettanza. **Nessuna delle 150 celle ha un’incertezza fisica totale qualificata.**

## Cosa è stato misurato

| Passaggio | UV 1998 | VIS 1999 |
|---|---:|---:|
| Righe h85 verificate | 394.544 | 278.515 |
| Ricostruite con gli stessi 19 rami | 10.715 | 1.947 |
| Eventi nominali ammessi dopo qualità ed esposizione | 10.160 | 1.863 |
| Run con flusso polarizzato, incluse quelle a resa nulla | 172 | 106 |
| Run esposte a resa nulla | 7 | 7 |
| Celle previste per ciascuno stimatore | 120 | 30 |
| Likelihood stimabili sul nominale | 80 | 14 |
| Likelihood stimabili in tutte le 2.048 repliche | 76 | 12 |
| Ratio stimabili in tutte le repliche | 74 | 12 |
| Likelihood con bin vero possibile e repliche complete | **69** | **10** |

Il numero di celle dipende da due filtri che si sovrappongono. Fra le 94 stime, 13 sono fuori dal dominio cinematico vero alla stessa energia. Delle altre 81, due UV scendono sotto 20 eventi in almeno una replica. Per pπ⁰ (0,1) sono disponibili 2.047 stime su 2.048 e per pη (2,8) 1.576. Gli indici partono da zero. Le 13 celle escluse dalla media fisica restano utili per studiare migrazioni e fondo.

### P0 · Nominale riprodotto

L’audit delle origini riconcilia 697 conteggi run/stato. Il confronto a 12 bin azimutali riproduce esattamente i 300 esiti storici C5/C10 A, compresi quelli senza stima. Il nuovo registro ripete la scelta 8/12/16 per il ratio. Le 94 likelihood restano identiche. Il flusso è quello misurato, senza recupero opzionale. Le run UV 1442 e 1505 mancano di POL1. La 1509 non compare nell’archivio locale e non viene contata fra le run con esposizione a resa nulla.

Il legame dimostrato parte da h85. Il PID precedente è `legacy_unspecified`. Il tracciamento per indice è specifico di questi replay, senza nuovi rami nei ROOT storici. Restano da qualificare la provenienza a monte e l’indipendenza fra archivi.

### P1 · Statistica condivisa

La matrice UV ha rango 150 e quella VIS 24. Comprendono le tre proiezioni, la likelihood e il ratio, con pesi Poisson comuni. La correlazione mediana fra i due stimatori vale 0,860 UV e 0,896 VIS sui punti comuni completi. L’incertezza numerica mediana sulle deviazioni standard, stimata con otto gruppi di repliche, è 1,56% e 1,42%. I 200 ricampionamenti per run costituiscono un confronto separato. Non sono sommati alla matrice per evento.

Nella run 1508 due righe UV selezionate hanno lo stesso contenuto h85. Conservando entrambe e confrontando un unico peso con due pesi indipendenti, lo spostamento massimo della deviazione standard è 0,000115 in unità di Σ. Il supporto resta uguale. La coincidenza non prova identità fisica.

Il limite per il bias residuo vale **bⱼ = min(0,05, 0,25 × s_event,j)**. Le mediane sono 0,0198 UV e 0,0148 VIS. È un requisito futuro, senza valore di errore totale o prova del bias raggiunto. Le celle con risposta ignota rimangono esplicitamente prive di certificazione fisica.

## Perché Σ fisica resta aperta

**P2 · Polarizzazione e accettanza.** I controlli di calibrazione riscontrano identità numerica sui 556 profili POL usati. Manca una ricevuta QA col digest dell’intero ROOT canonico. Un aumento uniforme del 3% porterebbe P oltre 1 in 1.060 dei 2.226 strati VIS. Nessun troncamento né assegnazione automatica del 3% come incertezza. I fattori D1 descrivono soltanto il percorso energia → P a eventi fissi. I limiti superiori condizionati per quella componente nelle celle cinematicamente ammesse sono 4,062 × 10⁻⁵ UV e 8,338 × 10⁻⁶ VIS.

A parità di risposta e con frazione f costante, i dati misurano la combinazione (1−f)Σ + fβ. Lasciando libera anche la scala di P, il Jacobiano di questi quattro parametri ha rango uno nello scenario verificato. Aggiungendo una differenza V/H proporzionale a cos(2φ) il rango sale a due. Con P fissata, profilando solo quella differenza, sopravvive in mediana lo 0,0275% UV e lo 0,0103% VIS dell’informazione locale sull’ampiezza. La griglia firmata quantifica sensibilità, senza introdurre vincoli sperimentali.

**P3 · Fondo.** La selezione ampia contiene 20.335 eventi UV e 4.615 VIS ammessi. Le bande laterali più distanti includono 552 e 230 eventi, senza intersezioni con il nominale. Su 79 celle con bⱼ, solo 49 UV e 7 VIS hanno entrambe le polarizzazioni in queste bande. Resta da dimostrare il trasferimento sotto il picco. Se f può avvicinarsi a uno e il fondo è indistinguibile, l’intero intervallo fisico di Σ resta compatibile nel modello semplificato.

**P4 · Risposta.** Il controllo Monte Carlo conserva tutte le 5.000 origini UV e 1.000 VIS. Entrambe usano la risposta UV1321. In pη VIS, 41 dei 220 selezionati migrano nei primi due bin di massa, vietati come bin veri. Questa osservazione spiega come si possano ottenere candidati fuori dal dominio vero. Non identifica la loro origine nei dati.

| Controlli cumulativi di disponibilità | UV | VIS |
|---|---:|---:|
| bⱼ definito | 69 | 10 |
| Anche banda laterale con V e H | 49 | 7 |
| Anche almeno un’origine simulata ricostruita nella stessa cella | 48 | 6 |
| Anche tutti i 12 intervalli di φ vero popolati fra i selezionati | 22 | 3 |

Questa tabella descrive la disponibilità degli input. **Non seleziona 25 punti per la pubblicazione.** Lo stress sull’endpoint ideale individua 204 origini UV e 15 VIS oltre il limite Compton ideale, di cui 27 e 3 selezionate. In UV pπ⁰ (3,8) e VIS pη (0,4) l’intera diagonale simulata dipende dalla coda. Separandola solo nella diagnostica, l’ultima riga diventa 21 UV e 3 VIS. Il limite ideale non sostituisce la misura dello spettro. Nessun taglio aggiunto.

Il test angolare definisce φ* nel centro di massa, con z lungo la coppia, x sulla proiezione del fascio, y = z × x e primo membro della coppia come riferimento. Il termine Iˢ = 0,5 sin φ* si cancella con il suo riflesso a livello vero. Con Iᶜ = 0,5, P = 0,7 ed esposizioni uguali, la massima variazione assoluta integrata in ricostruzione è 0,0291 per pπ⁰ VIS, con deviazione standard MC appaiata 0,0166. È un’iniezione di prova in un campione di sviluppo. Non determina Iˢ nei dati.

## P5 · Due finestre da verificare

Nei 315 confronti appaiati fra tagli con bⱼ e supporto completo, due intervalli descrittivi fra i percentili 2,5 e 97,5 cadono interamente fuori da ±bⱼ. Il controllo è esplorativo, con 200 repliche, molteplici confronti e scelta dei due casi dopo l’ispezione. Nessun cambio del nominale.

| Coppia e intervalli in GeV | Finestra MM | Eventi | ΔΣ rispetto a ±60 MeV | Percentili appaiati | bⱼ |
|---|---|---:|---:|---|---:|
| UV pπ⁰, E 1,40–1,50, m 1,28–1,32 | ±70 MeV | 353 → 391 | −0,0644 | [−0,1067, −0,0236] | 0,0208 |
| VIS ηπ⁰, E 0,9313–1,10, m 0,72–0,76 | ±50 MeV | 654 → 580 | +0,0557 | [+0,0197, +0,0995] | 0,0143 |

Le righe che cambiano selezione provengono da 35 e 53 run. Ripristinando a turno la selezione nominale per una singola run, a esposizione invariata, lo spostamento rimane fra −0,0696 e −0,0582 UV e fra +0,0451 e +0,0604 VIS. Il controllo non distingue fondo, risposta e cambio di popolazione.

## Cosa cambia dopo i controlli congiunti

Nessuna delle due variazioni della finestra supera la banda esplorativa simultanea sui 315 confronti. In VIS soltanto 6 dei 654 candidati hanno energia e massa della coppia compatibili con il lato alto a +50 MeV. La cinematica può quindi produrre uno sbilanciamento. Mantenere i tagli nominali.

Per le 79 celle con un limite di bias, lo studio ha confrontato 729 configurazioni strumentali. Nella seconda colonna ogni cella sceglie il proprio estremo. Nella terza tutte le celle condividono configurazione e segno della modulazione del fondo. I numeri contano le celle oltre il limite. Le percentuali rappresentano ipotesi di stress.

| Fondo massimo ipotizzato | Estremi per cella oltre b | Estremo comune oltre b |
| --- | --- | --- |
| 0% | 2 | 1 |
| 1% | 45 | 36 |
| 3% | 76 | 73 |
| 5% | 79 | 79 |

La prova condizionata su tre celle supera i criteri di bias e copertura in 19 scenari su 33. Undici falliscono e tre restano inconcludenti. Un fondo o un’asimmetria di accettanza indistinguibile dal segnale può ridurre la copertura nominale del 95% al 15,14%. Prima di combinare periodi occorrono vincoli indipendenti sul fondo e sull’accettanza V/H, una risposta per periodo e una prova prospettica su campioni indipendenti.

## Fonti locali

Le impronte SHA-256 identificano gli originali usati per questi appunti. I percorsi sono relativi a `results_test/` e richiedono gli archivi locali.

| Originale | SHA-256 |
| --- | --- |
| `asymmetry_systematics_20261214/report.md` | `229be96c495ad7ff5f92720dd6a8e80fd38f2b51fd62206292bba86e25e770d9` |
| `asymmetry_final_20261214/report.md` | `2506ba77950e76177a92dd8c69b9ed48631c86c07387d83791d439c7ced3985b` |
| `asymmetry_budget_20261214/report.md` | `bf3a17c2234876f6feb63fdccf784dcc80e51d9e82c9d869ffaa12d7ceb8e14e` |
