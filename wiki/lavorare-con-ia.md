# Riprendere il lavoro con l’IA

Apri la radice del repository e indica all’assistente il problema da risolvere. Le [istruzioni del progetto](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/AGENTS.md) valgono per tutto il checkout. Parti dallo [stato scientifico](status.md) per capire quali verifiche mancano. La [mappa dei moduli](architecture.md) indica dove leggere codice, configurazione e test.

## Quali appunti aprire

| Domanda | Punto di partenza |
| --- | --- |
| Da dove arrivano simulazione, BDT e pairing? | [Appunti originali](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/reference/analysis-notes.md) per le motivazioni storiche. Verifica le scelte correnti in [Stage 04](04-bdt-training.md) e [Stage 2](stage2-pairing.md). |
| Perché le stime di Σ restano condizionate? | [Studio del 14 dicembre](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/reference/research/2026-12-14-sistematiche.md) su UV 1998 e VIS 1999. Il [piano delle sistematiche](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/plans/2026-12-10-asymmetry-systematics.md) descrive i criteri da verificare. |
| Quale classificatore usano le figure? Come viene contato il run 1508? | [Note del 21 dicembre](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/reference/research/2026-12-21-metodo.md). La v0.7 usa il candidato UV e il VIS di riferimento per le figure 4 e 6–8 e le due tabelle. Per le asimmetrie basta lo score Stage 1 dopo la preselezione. Stage 2 assegna i fotoni. Ogni coppia del run 1508 conta una volta, a esposizioni fisse. La produzione è invariata. Prima di una nuova produzione occorre chiarire l’identità dei file 1508 e 1509 e verificare le esposizioni. |
| Quali dati servono? | [Inventario e provenienza](data-and-artifacts.md). Un clone non include gli archivi grezzi, i modelli in `results/_cache/` o le campagne in `results_test/`. Le impronte negli appunti permettono di riconoscere i rapporti locali. |

## Prima verifica da un clone

Per controllare la documentazione bastano Python ≥ 3.10 e pytest ≥ 8.1.1. Dalla radice, con un nome di campagna nuovo, esegui questi due controlli senza avviare l’analisi.

```bash
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$PWD/results_test"
run=$(mktemp -d "$PWD/results_test/wiki-check.XXXXXX") || exit 1
export TMPDIR="$run/tmp" MPLCONFIGDIR="$run/mpl"
mkdir -p "$TMPDIR" "$MPLCONFIGDIR"
python -B -m pytest -q tests/test_wiki.py::test_all_documentation_links_resolve \
  tests/test_wiki.py::test_sidebar_lists_every_public_page_once \
  --basetemp="$run/pytest-tmp" -o cache_dir="$run/pytest-cache"
```

Per i test applicativi segui [installazione](getting-started.md) e [manutenzione](maintenance.md). Registra esito e limiti, poi rimuovi i temporanei della prova. Se manca un input, identifica manifest e provenienza prima di proporre un nuovo calcolo.

## Esempio di richiesta

> Leggi AGENTS.md e wiki/status.md. Segui un run esposto con zero candidati dalla ricostruzione all’estrazione. Confronta il risultato aggregato per periodo con l’estrazione diretta e il bootstrap. Indica file, funzioni e test che documentano la differenza. Limita la verifica ai test locali e segnala eventuali input mancanti.

Alla consegna annota commit di partenza, campione e periodo, comando eseguito, test saltati e questione ancora aperta. Aggiorna la pagina dello stage per i cambi di comportamento e lo stato scientifico per le decisioni. Mantieni separati controlli software, diagnostica e qualificazione fisica.
