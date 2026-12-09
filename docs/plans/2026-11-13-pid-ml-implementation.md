# PID ML boundary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking. Metodo delegato già autorizzato; nessuna nuova conferma del piano richiesta.

**Goal:** rendere intercambiabile la decisione PID h70 -> h80, preservando lo storico e verificando il percorso ML senza inventare un modello scientifico.

**Architecture:** callback C++ in-memory sui segnali del candidato nel punto attuale di classificazione.
Le due decisioni alimentano gli stessi costruttori h80; CLI e manifest dichiarano la modalità.
Un callback deterministico vive solo nei test; nessun runtime ML o archivio candidati nuovo.

**Tech Stack:** C++/ROOT e Python/pytest già usati dal repository; nessuna dipendenza nuova.

**Spec:** `docs/plans/2026-11-13-pid-ml-design.md`.

## Global Constraints

- Conservare default `auto`, policy storiche dati/MC e tagli/esclusioni per periodo.
- Primo ambito: carichi centrali e forward; neutri e deuteroni restano nel percorso esistente.
- Non cambiare Fortran, cinematica, 26 feature BDT, pairing o convenzioni delle osservabili.
- Provenienza downstream schema 2 / `pairing_missing_mass`; nessuna riscrittura di risultati storici.
- Nessun training, installazione, campagna scientifica, merge, push o commit in questo blocco.
- L'integratore crea `feat/pid-ml-routing` in place preservando la base dirty; niente worktree/commit.
- Nessuna ricostruzione/sostituzione della coorte assente `data_test/sample/`.
- Test/output/cache solo sotto root assoluto `results_test/pid_ml_initial_20261113/`.

## Review Focus

1. Centrale fuori dai contorni: callback vede il candidato prima del taglio, senza alterare neutri.
2. Forward escluso per periodo o associazione non valida: comportamento storico preservato.
3. ML senza adattatore valido: errore prima della creazione/pubblicazione dell'output.
4. Misura assente prevista dal contratto: distinta da ramo ROOT assente/incompatibile.
5. Duplicati tra file: identità file/entry/detector/indice resta distinguibile.

## Mappa dei file e confini

- Nuovo `01_pre_analysis/PidBoundary.h`: piccoli tipi e validazione dell'adattatore in-memory.
- `01_pre_analysis/PreAnalysis.h`, `PreAnalysis.C`: parametri aggiuntivi con default, routing e provenienza.
- `scripts/run_preanalysis.py`: riconoscimento esplicito ML e rifiuto della richiesta non supportata.
- Nuovo `tests/test_pid_boundary.py`: contratto callback e fixture sintetica h70 -> h80.
- `tests/test_parallel_preanalysis.py`: validazione CLI/run e provenienza, riusando fixture esistenti.
- `scripts/audit_raw_tracks.py`, `tests/test_raw_track_metadata.py`: inventario bounded esteso ai segnali PID.
- `wiki/01-pre-analysis.md`, se esistente: documentare confine e limiti; altrimenti aggiornare la guida
  preanalisi effettivamente presente, senza creare una seconda guida o README.

### Task 1: seam C++ e prova h70 -> h80

**Files:** creare `PidBoundary.h` e `tests/test_pid_boundary.py`; modificare `PreAnalysis.h`/`.C`.
**Ownership:** Task 1 implementa interamente `ValidateAdapter` e la serializzazione C++ della
provenienza ML secondo il contratto descritto sotto; Task 2 li riusa senza ridefinirli.

**Interfaces:** namespace `graal::pid`, con le seguenti firme minime:

```cpp
enum class Detector { Central, Forward };
struct Candidate {
  Detector detector;
  std::string source_file;
  long long source_entry;
  int run, index, type_or_association;
  float energy, dedx, tof, theta, phi;
};
struct Decision {
  bool proton, pion;
  double proton_score, pion_score;
};
struct Adapter {
  std::function<Decision(const Candidate&)> classify;
  nlohmann::json provenance;
};
void ValidateAdapter(const Adapter& adapter);
```

`energy` è `Eclusc_track` centrale; `dedx` è `Dedx_track` o `De_trf`;
`tof` è `T_bar_track` centrale o `Tof_trf`; angoli raw in gradi.
Segnali non applicabili sono NaN esplicitamente dichiarati nel contratto, mai zeri fittizi.
`index` è posizione originale nel detector; nessun impulso con ipotesi protonica come input.
Gli score sono diagnostici, non pesi; il callback restituisce già le decisioni calibrate quando disponibili.
Non introdurre registri globali, caricamento plugin o un modello di default.

Aggiungere in coda a `Loop` e alla funzione `PreAnalysis` due parametri opzionali
`const graal::pid::Adapter* central_ml = nullptr, const graal::pid::Adapter* forward_ml = nullptr`.
Le stringhe policy ammettono `ml`; solo una policy `ml` usa il corrispondente adattatore.
Un adattatore fornito con policy storica è errore per evitare configurazioni ignorate.
Validare prima di aprire h80, mantenendo tutte le chiamate esistenti compatibili.

- [x] Scrivere `test_adapter_validation`: callback vuoto/metadati incompleti falliscono;
  callback valido solo nei test restituisce una decisione nota, senza dipendenze ML.
- [x] Scrivere `test_same_decisions_preserve_h80` con fixture h70 sintetica piccola e schema completo
  derivato dalle dichiarazioni `PreAnalysis.h`, non da campioni scientifici da ricreare.
  Includere protoni/pioni centrali e forward, neutri, fuori-contorno, evento senza tagger,
  due file con la stessa entry e un periodo forward escluso.
  Il callback di test replica decisioni storiche: confrontare tutti i valori h80 e identità,
  escludendo soltanto i record di provenienza che devono dichiarare la diversa modalità.
- [x] Scrivere `test_ml_receives_pre_pid_candidates`: callback recupera un fuori-contorno;
  verifica identità e segnali originali, variazione limitata alle liste PID interessate.
- [x] Eseguire i nuovi test e osservare il fallimento prima di implementare il seam.
- [x] Inserire routing soltanto dove oggi vengono calcolati `is_proton`/`is_pion`;
  riutilizzare i costruttori esistenti e conservare precedenze storiche nel ramo storico.
  Il ramo ML applica i booleani restituiti senza copiare implicitamente precedenze dai contorni.
- [x] Validare schema dei segnali consumati prima di `GetEntry`, con tipi/count corretti;
  non introdurre nuovi obblighi di schema nel percorso storico oltre quelli esistenti.
  Misure NaN ammesse dal contratto restano visibili al callback; ramo mancante non è missingness.
- [x] Eseguire nuovi test e oracoli legacy bounded: risultati attesi PASS o skip esplicitamente motivato.

Task 1 completato e approvato in review indipendente: `results_test/pid_ml_initial_20261113/task-1-report.md` e `task-1-review.md`; nessun finding azionabile. Evidenza dei test riportata nei log conservati, con limiti ambientali documentati.

### Task 2: configurazione esplicita e provenienza fino alla ricostruzione

**Files:** `run_preanalysis.py`, `tests/test_parallel_preanalysis.py`, `test_pid_boundary.py`;
modificare `05_reconstruction/tests/test_no_fit_provenance.py` solo per aggiungere il caso ML.
**Ownership:** Task 2 modifica CLI/fingerprint e verifica il trasporto downstream;
validazione dell'adattatore e serializzazione C++ appartengono interamente al Task 1.

**Interfaces:** `run(..., forward_pid_policy='auto', central_pid_policy='auto')` conserva firma;
CLI aggiunge `ml` alle choices ma la risoluzione rifiuta ML con messaggio
`ML PID requires a valid model adapter; no CLI adapter is configured`.
In questo blocco non esiste un adattatore di produzione caricabile dalla CLI.
Il seam in-memory è realmente esercitato dai test ROOT, non soltanto dichiarato.

`ValidateAdapter` richiede provenienza JSON con `name='ml'`, modello/versione/hash SHA-256,
runtime/config, elenco feature ordinato con unità/trasformazioni/missingness, soglie/regola,
dominio e identità controlli/split; gli ultimi possono dichiarare esplicitamente `test_only` nei test.
Non imporre che identità scientifiche non ancora disponibili siano inventate.
Conservare i metadati sotto `central_pid_policy` / `forward_pid_policy`, già letti da `input_pid_policies`.
Includere `PidBoundary.h` nel fingerprint delle sorgenti in `run_preanalysis.py`.

- [x] Aggiungere test parametrico richiesta ML centrale/forward: errore esplicito prima di
  conversione, directory staging o pubblicazione; CLI non suggerisce un modello fittizio.
- [x] Aggiungere test adattatore mancante diretto C++: nessun output creato e nessun fallback storico.
- [x] Aggiungere test metadati ML persistiti in h80 e trasportati da `input_pid_policies`;
  verificare il riuso downstream senza cambiare schema 2 o `pairing_missing_mass`.
- [x] Eseguire i test nuovi in stato rosso; implementare CLI/fingerprint riusando validazione
  e serializzazione C++ del Task 1.
- [x] Rilanciare i nuovi test e le regressioni esistenti di risoluzione indipendente centrale/forward,
  input misti, sorgenti cambiate e protezione della destinazione.

Task 2 completato e approvato: `task-2-report.md` e `task-2-review.md` nella campagna. RED osservato sui cinque casi launcher/fingerprint; il trasporto metadati protegge comportamento già presente e non richiedeva una fase RED di funzionalità assente. Review PASS senza finding azionabili.

### Task 3: inventario utile, documentazione e verifica finale bounded

**Files:** `scripts/audit_raw_tracks.py`, `tests/test_raw_track_metadata.py`, guida wiki attiva.

**Interfaces:** estendere `audit(path: Path, entries: int=10000, *, sha256: bool=False) -> dict`
con keyword `pid_signals: bool=False`; CLI `--pid-signals` opt-in.
Preservare output attuale quando falso. Quando vero, aggiungere sezione `pid_signals` per h70
con schema/presenza dei segnali del Candidate, conteggi finiti/non-finiti, count-length mismatch,
copertura per run e tipo/associazione nel solo intervallo campionato.
Non trattare zeri come assenze senza una convenzione validata e non classificare specie vere.
Non scrivere candidati persistenti: soltanto aggregati JSON bounded.

- [x] Scrivere fixture sintetiche per inventario: rami mancanti, NaN previsto, array/count incompatibili,
  due run; un ramo richiesto assente è errore al confine ML, una misura nonfinita ammessa dal modello
  viene segnalata/gestita secondo contratto. L'inventario distingue e conta le due condizioni.
- [x] Eseguire i test in stato rosso, estendere lo strumento senza cambiare i consumatori esistenti.
- [x] Eseguire inventario opt-in con `--pid-signals --entries 256` sui file run1321/1324 disponibili,
  con output nuovo sotto `results_test/pid_ml_initial_20261113/`; se un file manca, riportarlo senza sostituirlo.
  Documentare esempio e limiti: non sono test blind,
  non esiste protocollo etichette validato; nessun training scientifico è sbloccato dal seam.
- [x] Eseguire la selezione seguente, rivedere diff e whitespace; conservare log necessari.
  Nessuna intera suite, nessun job scientifico e nessuna dipendenza dalla coorte assente.

Task 3 completato dopo correzione P2 round 1: indice negativo diagnosticato invalido, convenzione storica zero preservata. `task-3-fix-1-review.md` approva spec e qualità senza finding residui; regressione RED e 19 casi raw-metadata GREEN conservati. Review finale dell’intero cambiamento ancora pendente.

## Comandi baseline e verifica consigliati

Da eseguire dall'integratore nel branch di lavoro, non durante la scrittura del piano.
Preparare directory `tmp`, `mpl`, `logs` sotto il root campagna; usare interprete già disponibile.

```sh
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/results_test/pid_ml_initial_20261113/tmp"
export MPLCONFIGDIR="$PWD/results_test/pid_ml_initial_20261113/mpl"
python -m pytest tests/test_parallel_preanalysis.py tests/test_raw_track_metadata.py tests/test_legacy_forward_pid.py tests/test_legacy_central_pid.py -k 'not recorded and not raw_h70_round_trip and not raw_parallel_equivalence' --basetemp="$TMPDIR/pytest-baseline" -o cache_dir="$TMPDIR/pytest-cache"
python -m pytest tests/test_pid_boundary.py 05_reconstruction/tests/test_no_fit_provenance.py --basetemp="$TMPDIR/pytest-boundary" -o cache_dir="$TMPDIR/pytest-cache"
git diff --check
```

Preflight: ROOT 6.40.04 in `/Users/tonyf/Software/root-6.40.04/bin`, Python 3.14.6, pytest 9.0.3 e clang 21 disponibili.
Non installare dipendenze; conservare lo snapshot baseline e riferire eventuali problemi di ambiente.
Auto-review: tre task coprono il primo blocco; training, confronti fisici e scelta runtime sono
esplicitamente successivi. Nessun modello scientifico viene simulato dal callback dei test.
