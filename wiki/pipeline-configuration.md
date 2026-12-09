# Configurazione della pipeline

## Come è organizzata la cartella config

I file che modifichi per lanciare un’analisi restano subito visibili:

```text
config/
├── pipeline.yaml
├── pipeline_phase_space.yaml
├── pipeline_trima_bdt_geant4_20261125.yaml
├── pipeline_trima_uv_vis_ajaka.yaml
└── support/
    ├── common_inputs.json
    ├── run_manifest.csv
    └── run_quality_exclusions.json
```

Nei **YAML** scegli stage, percorsi, energia, tagli e risorse. Le opzioni facoltative restano commentate, così puoi riattivarle senza cercarle altrove.

I file in **support/** servono ancora: `run_manifest.csv` descrive i run e le loro classificazioni; `run_quality_exclusions.json` conserva le esclusioni già stabilite e le relative prove; `common_inputs.json` indica quali file usare e ne verifica l’integrità tramite SHA256. Non sono copie delle impostazioni di lancio e non vanno eliminati quando cambi il YAML.

La vecchia cartella `energy/` è stata rimossa: scegli le griglie in `profiles.uv.energy_edges_gev` e `profiles.vis.energy_edges_gev`. Le griglie nominali, divise in due e UV a bassa energia sono conservate nel YAML principale, come valori attivi o esempi commentati. La CLI `--energy-config` resta disponibile per leggere un JSON fornito esplicitamente dall’utente.

Il file di conteggi `inclusive_counts_local_1998uv_1999vis.json` è in `data_test/reference/`: contiene dati diagnostici già calcolati, non opzioni di lancio. Rimane versionato e non diventa un input di produzione. [Spostamenti e hash](data-and-artifacts#configuration-layout-migration-29-october-2026) documentano la conservazione dei contenuti. Se hai copie personali di configurazioni con percorsi espliciti verso i vecchi JSON o CSV, aggiornale a `config/support/`. Le firme della cache includono percorsi e codice: dopo questo aggiornamento la pipeline può dover rigenerare alcuni prodotti riutilizzabili; i risultati delle campagne precedenti non vengono modificati.

## Pipeline configurabile per stage

Il [file completo commentato](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/config/pipeline.yaml) usa `schema_version: 1` e rende esplicita l'attivazione di ogni stage. Il default parte dagli h80 inclusivi già disponibili, esegue entrambi i profili e riusa i bundle Geant4 congelati: preanalisi, Monte Carlo, training BDT e studio flussi restano spenti. [Il preset SpazioFasi](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/config/pipeline_phase_space.yaml) cambia i due bundle e la destinazione, mantenendo gli stessi tagli e domini di analisi. Prima di lanciarlo scegliere una nuova destinazione e verificare gli input:

```bash
python scripts/run_pipeline.py config/pipeline.yaml --check
python scripts/run_pipeline.py config/pipeline.yaml --output-dir results/nuova-campagna
# Stessa interfaccia per gli entrypoint installati:
python -m graal_workflow config/pipeline.yaml --repo-root /percorso/checkout --check
graal-workflow config/pipeline.yaml --repo-root /percorso/checkout --check
```

`--check` valida configurazione, dipendenze, compatibilità e destinazioni e mostra il piano senza job, conferma interattiva o creazione della campagna. Gli errori restano bloccanti e restituiscono un codice diverso da zero. Controlla solo gli input e i runtime richiesti dagli stage attivi; un prodotto ancora da generare viene validato al confine prima del suo consumatore. L'esecuzione normale richiede la conferma dopo il riepilogo.

### ON/OFF, force e dipendenze

Usare booleani YAML `true` e `false`. **ON non accende altri stage** e OFF non cerca automaticamente prodotti nelle campagne precedenti. Ogni dipendenza arriva da un produttore ON oppure da un percorso esplicito in `inputs` con produttore OFF. Dichiarare entrambe le fonti è un errore. Un profilo OFF esclude i suoi stage; il confronto ON richiede entrambi i profili attivi.

La griglia `enabled`/`force` vale per `selection`, `monte_carlo` e `bdt`; gli altri stage non accettano `force`:

| `enabled` | `force` | Comportamento |
| --- | --- | --- |
| `false` | `false` | Stage spento; gli eventuali prodotti esterni necessari vanno dichiarati in `inputs`. |
| `true` | `false` | Stage attivo; riuso di cache compatibile se consentito, altrimenti esecuzione. |
| `true` | `true` | Rigenerazione della cache gestita dello stage. |
| `false` | `true` | Errore: una forzatura richiede stage e profilo attivi. |

| Stage ON | Dipendenze effettive |
| --- | --- |
| `preanalysis` | Raw h70 e tagli detector per periodo; scrive nuovi h80. |
| `selection` | h80 del profilo. |
| `monte_carlo` | Generatori e configurazione energetica/canali; non richiede selected. |
| `bdt` | Selected h85 e MC dei canali richiesti. |
| `reconstruction` | Selected e bundle BDT certificato; produce χ² e BDT+χ². |
| `calibration` | h80 inclusivi, flusso grezzo, catalogo e policy autenticati. |
| `flux_study` | Flusso grezzo, calibrazione/QA, catalogo ed eventuali metadati. |
| `extraction` | Entrambi i ricostruiti, flusso calibrato e contabilità inclusiva run/stato. |
| `plots` | Entrambi i ricostruiti compatibili; nessuna estrazione richiesta. |
| `comparison` | Estratti UV/VIS compatibili e riferimento pubblicato. |

Il confronto UV/VIS richiede definizioni compatibili: stesso `best_binning`, stesso `phi_bins` quando il binning non è adattivo, stesso `candle_enabled` e, quando il candle è attivo, stessa geometria (`candle_gaussian`) e semiampiezza della finestra. Le risoluzioni gaussiane sono stimate separatamente per UV/VIS. Si possono eseguire estrazioni UV e VIS con binning φ differenti, spegnendo `comparison`; per combinarle occorrono estrazioni con definizioni compatibili. I validatori dei prodotti controllano inoltre le convenzioni registrate.

Gli h85 selezionati non sostituiscono gli h80 inclusivi nella calibrazione e non permettono di dedurre l'esposizione dalle sole rese. Gli input esterni sono di sola lettura: force, pubblicazione e cleanup non li sovrascrivono. Un input dichiarato ma non consumato viene segnalato; la mancanza o incompatibilità di un input necessario ferma il piano.

### Sezioni, opzioni e valori predefiniti

Tutti gli stage devono avere una sezione. Per gli stage comuni serve `enabled` direttamente; per ogni profilo attivo serve `enabled` direttamente o ereditato da `common`. Anche `profiles.uv.enabled` e `profiles.vis.enabled` sono espliciti. Non usare `null` per spegnere uno stage o per indicare un percorso assente: omettere i campi facoltativi.

| Sezione | Campi e significato |
| --- | --- |
| `campaign` | `mode`: `production` (default) o `test_data`; `repo_root`: checkout; `output_dir`: campagna, default `results/production` o `results_test/test_data`; `compare_to`: campagna precedente facoltativa per il confronto di configurazione. |
| `execution` | `cpus`: budget totale ≥1, default CPU disponibili; `seed: 42` per MC/feature; `color: auto` (`auto`, `always`, `never`); `check_only: false`, equivalente a `--check`. |
| `profiles.uv`, `profiles.vis` | `enabled` obbligatorio; `energy_edges_gev`: bordi crescenti compatibili con il profilo. Default UV `[1.10, 1.20, 1.30, 1.40, 1.50]`, VIS `[0.9313, 1.10]` GeV. Un'unica griglia alimenta i consumatori del profilo. |
| `inputs` | Percorsi dei prodotti esterni elencati nella tabella seguente; obbligatori solo quando consumati con il produttore OFF. |
| `stages` | Switch e opzioni dei dieci stage elencati sotto. |

| Campo in `inputs` | Tipo di prodotto esterno |
| --- | --- |
| `raw_dir` | Directory raw h70 per preanalisi ON. |
| `preanalysis_dir` | Directory h80 inclusivi quando preanalisi OFF. |
| `selected.uv`, `selected.vis` | Directory h85 quando selezione del profilo OFF. |
| `mc.uv`, `mc.vis` | Directory MC quando generazione OFF e training ON. |
| `bdt.uv`, `bdt.vis` | Directory del bundle BDT compatibile, con modello, soglia e provenienza, quando training OFF e ricostruzione ON; non la directory superiore delle feature. Il default usa `results/_cache/bdt_models/geant4/<profilo>`, l'alternativa `phase_space/<profilo>`. |
| `calibration.root`, `calibration.qa` | Coppia flusso calibrato ROOT e QA quando calibrazione OFF. |
| `reconstruction.uv.chi2`, `.uv.bdt`, `.vis.chi2`, `.vis.bdt` | ROOT ricostruiti quando ricostruzione OFF ed estrazione o diagnostica ON. |
| `extraction.uv`, `extraction.vis` | ROOT di estrazione quando estrazione OFF e confronto ON. |

Gli stage `selection`, `monte_carlo`, `bdt`, `reconstruction`, `extraction` e `plots` accettano `common`, `uv` e `vis`. Gli altri quattro hanno le opzioni direttamente nella propria sezione.

| Stage | Opzioni oltre a `enabled` e default |
| --- | --- |
| `preanalysis` | `output_dir`: nuova directory h80, separata dai raw e dal campione immutabile; `cuts_dir`: tagli per periodo facoltativi, altrimenti quelli del proprietario. |
| `selection` | `force: false`; `pattern`: `pre_analisi_*uv*.root` o `pre_analisi_*vis*.root`; `require_current_preanalysis: false`, controllo dei marker tagger/raw aggiornati. |
| `monte_carlo` | `force: false`; `events_per_channel`: 1.000.000 in produzione, 100.000 in test_data se omesso; `channels`: canali nominali del profilo con soglia accessibile, oppure lista esplicita validata. `eta_pi0` è richiesto per MC/training attivi. |
| `bdt` | `force: false`; `hyperparams`: JSON facoltativo, altrimenti bundle versionato; `validation_fraction: 0.2` (tra 0 e 1); `training_seed: 42`; `feature_diagnostics: false`. |
| `reconstruction` | `pairing_method: stage2` usa Stage 2 per UV e VIS (`auto` è un alias); `chi2` seleziona il pairing delle masse dopo Stage 1. `include_chi2_comparison: false` omette il ramo χ² senza gate; `true` lo aggiunge per confronti. `stage2_model_dir`: bundle esplicito facoltativo. `chi2_cut: 10.0`, limite superiore del χ² fisico; `missing_mass_window_gev: 0.06`, **semiampiezza** in GeV. Provenienza schema 2 / `pairing_missing_mass`. |
| `calibration` | `common_inputs`: manifest autenticato, default `config/support/common_inputs.json`; `min_events_per_strip: 1`, minimo di eventi per accettare una strip; `max_mad_gev: 0.005`, massima deviazione assoluta mediana delle energie; `monotonic_tolerance_gev: 0.002`, tolleranza di monotonia energetica tra strip (anche zero); `samples_per_run_strip: 256`, massimo campioni energetici conservati per run/strip. Flusso, catalogo e policy mantengono i loro contratti. |
| `flux_study` | `mode: audit` oppure `study`; `metadata`: JSON facoltativo. OFF si esprime con `enabled: false`; nessuna adozione automatica del flusso recuperato. |
| `extraction` | `estimator: both`, scelta dello stimatore di asimmetria (`ratio`, `likelihood`, `both`); `phi_bins: 12`, bin azimutali uniformi con centro a 0° e gestione periodica (`8`, `12`, `16`); `best_binning: true`, per default sceglie ogni punto ratio dai fit 8/12/16 prevalendo sul binning fisso; `mass_bins: 10`, bin delle masse di coppia pη, pπ⁰, ηπ⁰; `by_period: true`, estrazioni per periodi esatti del catalogo e campione unito; `workers: 1`, processi per fit/repliche indipendenti (≤ `execution.cpus`); `bootstrap_replicas: 0`, numero di ricampionamenti, zero disabilita; `bootstrap_seed: 1208`, seed dei ricampionamenti; `candle_enabled: true`, confronto full/core/code; `candle_gaussian: true`, ellisse al 50% della gaussiana 2D, senza pareggiare i conteggi; `candle_mass_half_width_gev: 0.05`, **semiampiezza** della finestra di fit sulle masse raw η/π⁰; `candle_comparison_replicas: 0`, diagnostica appaiata opzionale (≥2, richiede `by_period: true`), contorno fissato; `candle_balance_seed: 20261024`, solo per rettangolo legacy (`candle_gaussian: false`). |
| `plots` | `mass: true`, masse η/π⁰ e correlazioni; `quality_controls: true`, controlli cinematici e fit gaussiano diagnostico η; `dalitz: false`, masse di coppia e residui dell’identità di Dalitz. Sono diagnostiche dei ricostruiti. I grafici propri dell'estrazione rimangono parte di `extraction`. |
| `comparison` | `published_reference`: CSV facoltativo, default `08_observable_extraction/references/ajaka2008_figure4_digitized.csv`; composizione/confronto UV/VIS separato dalla diagnostica. |

Le quantità numeriche devono avere il tipo richiesto; conteggi e budget sono positivi, bootstrap può essere zero, `execution.seed` è un intero in `[1, 2**32)`; `training_seed`, `bootstrap_seed` e `candle_balance_seed` ammettono anche zero, quindi `[0, 2**32)`. La correzione di bin finito resta propria dell'estimatore ratio; nessun override modifica implicitamente le convenzioni scientifiche. Grid search, sideband, signal-MC, priors, tuning dei singoli istogrammi e diagnostica GEANT4 restano nelle CLI specialistiche. Stage 09 rimane ritirato.

### Ereditarietà, CLI e percorsi

La precedenza è **default < common < profilo < flag CLI espliciti < `--set`**. Gli override di profilo cambiano solo i campi dichiarati; le liste sostituiscono la lista intera. Per esempio:

```yaml
monte_carlo:
  common: {enabled: true, force: false, events_per_channel: 1000000}
  uv: {force: true}
  vis: {events_per_channel: 200000}
```

Questo frammento va dentro `stages`: UV rigenera un milione di eventi per canale, VIS permette il riuso compatibile di 200.000. I flag generali applicabili ai profili modificano entrambi; `--set` può poi cambiare una singola foglia:

```bash
python scripts/run_pipeline.py config/pipeline.yaml --cpus 8 --no-best-binning --phi-bins 12 \
  --set stages.extraction.vis.phi_bins=16 \
  --set stages.comparison.enabled=false \
  --set stages.selection.uv.force=true --check
```

Restano disponibili `--mode`, `--repo-root`, `--output-dir`, `--cpus`, `--seed`, `--color`, `--preanalysis-dir`, `--require-current-preanalysis`, `--force-selected`, `--force-mc`, `--force-bdt`, `--phi-bins`, `--best-binning`, `--extraction-workers`, `--energy-config`, `--flux-study` e `--flux-study-metadata`. I booleani hanno anche la forma negativa, per esempio `--no-force-mc` e `--no-best-binning`. `--energy-config` resta un JSON UV/VIS; `--flux-study off` spegne lo studio. Le nuove foglie si impostano con `--set chiave.puntata=valore`; `--set` richiede YAML strutturato. Chiavi sconosciute/duplicate, tipi errati, oggetti interi al posto di foglie e override ripetuti sulla stessa chiave sono errori.

I percorsi YAML sono relativi alla directory del file; quelli dei flag e di `--set` sono relativi alla directory corrente. `~` viene espanso; variabili d'ambiente, include e tag eseguibili non vengono interpretati. Spostando un YAML bisogna aggiornare i suoi percorsi relativi. La CLI senza YAML usa il default strutturato Geant4; `--mode test_data` seleziona il campione ridotto mantenendo gli stessi bundle congelati. Per richiedere esplicitamente la sequenza storica con MC e training, usare `--legacy-phase-space-training --mode production|test_data` senza YAML. Il vecchio YAML piatto senza `schema_version` mantiene il contratto legacy esplicito; non mescolare chiavi piatte e strutturate.

### Cache, confronti e protezione degli output

In produzione, selection/MC/BDT riusano `results/_cache/` solo entro dieci giorni e con firme e prodotti validi. In `test_data` gli stage ON rigenerano questi prodotti sotto `artifacts/` della campagna. La calibrazione conserva la propria cache ROOT+QA legata al contenuto, senza TTL. Un prodotto esterno con produttore OFF non viene rigenerato per anzianità: deve comunque superare i controlli necessari al consumatore. Se si rigenera un upstream, la decisione di cache downstream viene rivalutata dopo la sua validazione.

Esistono limiti espliciti dei metadati storici. Per h80/selected, un profilo accertato errato (metadati incorporati o classificazione manuale del catalogo) è un errore; classificazione assente, automatica o non disponibile produce un avviso di profilo non certificabile, senza dedurlo dal nome del file. Per estrazioni esterne, il contratto verifica profilo, binning energetico/φ/masse, estimatore, correzione di bin finito e parametri candle registrati. Non certifica `by_period`, `bootstrap_replicas`, `bootstrap_seed` e `candle_comparison_replicas`: il riuso è consentito con avvisi per questi campi, oppure si rigenera extraction per ottenere il comportamento richiesto. I risultati storici non vengono riscritti per colmare tali informazioni.

Una campagna contiene `root/`, `plots/` e `metadata/`. Nel percorso strutturato i PDF di ricostruzione sono in `plots/<profilo>/reconstruction/` e il relativo `istogrammi.root` in `root/<profilo>/reconstruction/`; i PDF di estrazione restano in `plots/<profilo>/`, quelli di confronto in `plots/common/`. La CLI legacy mantiene il proprio layout. La produzione richiede una destinazione assente o vuota: un cambio YAML non autorizza la sovrascrittura. `test_data` conserva la sostituzione protetta con ripristino in caso di errore. In `metadata/` vengono registrati `source_configuration.yaml` (testo sorgente), `effective_configuration.json` (valori effettivi), `configuration_overrides.json`, `stage_plan.json`, `stage_warnings.json` e `stage_artifacts.json` (identità di input, sorgenti e output, esiti di esecuzione).

Per confrontare una nuova configurazione con una precedente campagna usare:

```bash
python scripts/run_pipeline.py config/pipeline.yaml \
  --set campaign.compare_to=results/campagna-precedente \
  --output-dir results/campagna-nuova --check
```

`compare_to` legge `metadata/effective_configuration.json` della campagna indicata e mostra chiavi e valori diversi. Un riferimento assente o illeggibile è un errore; non viene cercata automaticamente l'ultima analisi e non vengono aggiunti metadati artificiali ai risultati storici. Senza `compare_to`, il controllo riguarda input/cache effettivamente riutilizzati. Le differenze di configurazione integrano i validatori scientifici: non rendono compatibile un prodotto che non lo è. Gli avvisi distinguono, per esempio, un cambio di `phi_bins` che richiede nuova estrazione da un cambio di finestra missing mass che richiede ricostruiti coerenti.

### Esempi di partenza

**Da raw:** nel file completo impostare `stages.preanalysis.enabled: true`, indicare `inputs.raw_dir` e una nuova `stages.preanalysis.output_dir`, rimuovere `inputs.preanalysis_dir`; lasciare esplicitamente ON i consumatori desiderati. La preanalisi non viene attivata dalla sola presenza dei raw.

**Da selected:** con l'esempio completo spegnere selection e fornire gli h85; MC e training restano spenti e vengono riusati i bundle Geant4 dichiarati. Gli h80 inclusivi dell'esempio restano necessari alla calibrazione ON:

```bash
python scripts/run_pipeline.py config/pipeline.yaml \
  --set stages.selection.common.enabled=false \
  --set inputs.selected.uv=data/external/selected/uv \
  --set inputs.selected.vis=data/external/selected/vis \
  --output-dir results/da-selected --check
```

Per usare altri BDT esistenti, sostituire `inputs.bdt.<profilo>` mantenendo training OFF. Per addestrare esplicitamente da MC esistente, attivare training, rimuovere i riferimenti `inputs.bdt` del profilo e compilare `inputs.mc.<profilo>` con generazione OFF. Con calibrazione OFF occorre la coppia certificata ROOT+QA; gli selected non diventano una sorgente di esposizione.

**Sola estrazione UV:** salvare il seguente YAML nella radice del checkout, adattando i percorsi ai prodotti certificati disponibili. Non richiede training, MC o grafici di ricostruzione; resta obbligatoria la contabilità inclusiva prevista dal contratto di estrazione.

```yaml
schema_version: 1
campaign: {mode: production, repo_root: ., output_dir: results/sola-estrazione}
execution: {cpus: 2}
inputs:
  reconstruction:
    uv:
      chi2: data/external/uv/reco_eta_pi0_chi2.root
      bdt: data/external/uv/reco_eta_pi0_bdt.root
  calibration:
    root: data/external/flux_calibrated.root
    qa: data/external/flux_calibrated.qa.json
profiles:
  uv: {enabled: true}
  vis: {enabled: false}
stages:
  preanalysis: {enabled: false}
  selection: {common: {enabled: false}}
  monte_carlo: {common: {enabled: false}}
  bdt: {common: {enabled: false}}
  reconstruction: {common: {enabled: false}}
  calibration: {enabled: false}
  flux_study: {enabled: false}
  extraction: {common: {enabled: true, best_binning: false, phi_bins: 16, workers: 2}}
  plots: {common: {enabled: false}}
  comparison: {enabled: false}
```

```bash
python scripts/run_pipeline.py sola-estrazione.yaml --check
python scripts/run_pipeline.py sola-estrazione.yaml
```

Per la **sola diagnostica** degli stessi ricostruiti impostare extraction OFF e plots ON; non occorre calibrazione se nessun consumatore la usa. L'interfaccia autonoma equivalente è:

```bash
python scripts/plot_campaign.py --reconstruction-only --profile uv \
  --chi2 data/external/uv/reco_eta_pi0_chi2.root \
  --bdt data/external/uv/reco_eta_pi0_bdt.root \
  --output-dir results_test/diagnostica-uv \
  --mass --quality-controls --no-dalitz
```

I tre interruttori accettano anche `--no-mass`, `--no-quality-controls` e `--dalitz`. Per il **solo confronto** attivare entrambi i profili, lasciare extraction OFF, indicare `inputs.extraction.uv` e `.vis` e attivare `comparison`. Tutti gli altri stage restano esplicitamente OFF. La diagnostica non avvia implicitamente il confronto.

### Preset trima: UV nei bin Ajaka e confronto UV/VIS nella fascia bassa

Il [preset dedicato](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/config/pipeline_trima_uv_vis_ajaka.yaml) esegue una sola campagna di produzione da `data/02_pre_analyzed`, con queste griglie:

| Profilo | Intervalli di energia [GeV] |
|---|---|
| UV | 0,930–1,100; 1,100–1,200; 1,200–1,300; 1,300–1,400; 1,400–1,500 |
| VIS | 0,930–1,100 |

I quattro intervalli UV sopra 1,100 GeV coincidono con quelli di Ajaka Figure 4. Il primo intervallo UV e quello VIS hanno gli stessi bordi per consentire il confronto diretto. Il riferimento digitalizzato disponibile **non contiene punti Ajaka tra 0,930 e 1,100 GeV**: il pannello lo indica esplicitamente, senza spostare punti da energie diverse. Il bordo inferiore riguarda l'energia misurata; la generazione rispetta comunque la soglia fisica ηπ⁰, circa 0,931311 GeV.

Selezione, MC, BDT, ricostruzione, calibrazione, estrazione, plot e confronto sono ON. Preanalisi raw e studio flussi sono OFF. Tagli, candle e statistica di un milione di eventi MC per canale restano invariati. Ogni profilo sceglie automaticamente i canali fisicamente accessibili nel proprio dominio energetico.

Dal checkout aggiornato su trima, nell'ambiente Python/ROOT del progetto:

```bash
python scripts/run_pipeline.py config/pipeline_trima_uv_vis_ajaka.yaml --check
python scripts/run_pipeline.py config/pipeline_trima_uv_vis_ajaka.yaml
```

Il YAML imposta `execution.cpus: 40` e `stages.extraction.common.workers: 40`. Il parallelismo effettivo dipende dalle attività disponibili; alcune diagnostiche sono seriali. Tutte le opzioni facoltative restano commentate con spiegazione ed esempi; gli switch obbligatori restano espliciti.

Lo stage `comparison` usa le stesse estrazioni per produrre in `plots/common/`:

- `asymmetry_uv_ajaka.pdf`: UV nei cinque intervalli, con Ajaka nei quattro intervalli pubblicati.
- `asymmetry_comparison.pdf`: stessa figura con VIS sovrapposto a UV nel pannello 0,930–1,100 GeV; UV nero, VIS blu, Ajaka rosso. Errori asimmetrici, bande sistematiche, simboli del binning φ e indicazione dei fit fallback sono conservati. Intervalli diversi restano su righe separate: il confronto non esegue un nuovo binning.
- Le diagnostiche degli stimatori, dei fit e del candle già previste.

Le due figure di asimmetria usano il campione `raw_bdt` e lo stimatore `ratio`; con `estimator: both` il confronto ratio/likelihood resta nella diagnostica dedicata. Non si ripetono MC, training o estrazione per ottenere la seconda figura.

Output in `results/trima_uv_vis_ajaka`, che deve essere assente o vuota. Questo preset sostituisce il precedente `pipeline_trima_uv_093_110.yaml`; i risultati preesistenti restano nella loro cartella. Per una nuova variante scegliere un altro `--output-dir`; `campaign.compare_to` permette di segnalare differenze rispetto a una campagna precedente. `force: false` consente il riuso compatibile; il dominio energetico cambiato invalida MC/BDT incompatibili nella cache gestita `results/_cache`.

I percorsi usano i link dati del checkout su trima: eseguire `--check` sul server prima del lancio. La verifica locale copre configurazione, piano e composizione dei grafici con dati sintetici; non costituisce un'esecuzione scientifica o una verifica dei dati sul server.
