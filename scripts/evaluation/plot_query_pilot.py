"""Generate the poster panel from an evaluation JSON file."""
import json
import argparse
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evaluation', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = json.loads(args.evaluation.read_bytes())
    methods = list(report['macro'])
    rows = ['Macro average', *report['details']]
    values = [[report['macro'][m]['ndcg10'] for m in methods]]
    values.extend([d['metrics'][m]['ndcg10'] for m in methods] for d in report['details'].values())
    fig, ax = plt.subplots(figsize=(6.4, 4), layout='constrained')
    ax.imshow(values, cmap='Blues', vmin=0, vmax=1, aspect='auto')
    ax.set_xticks(range(len(methods)), [{'MostPopular': 'Popularity', 'BM25+SID': 'BM25 + SID', 'TrieNB': 'Trie NB'}.get(method, method) for method in methods])
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(rows)), [s.capitalize() for s in rows])
    ax.tick_params(length=0, pad=6)
    for (i, j), value in np.ndenumerate(values):
        ax.text(j, i, f'{value:.3f}', ha='center', va='center', color='white' if value > .56 else '#13243a')
    ax.set_title('Preference retrieval on six proxy-labeled queries', loc='left', pad=16)
    ax.set_xlabel(f"NDCG@10   |   {len(report['candidates']):,} London hotels   |   One English query per facet", labelpad=10)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, bbox_inches='tight', dpi=220)
    plt.close(fig)


if __name__ == '__main__':
    main()
