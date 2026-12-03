"""Aggregate and plot an isolated controlled_comparison run, with load verification."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import torch
from threadpoolctl import threadpool_limits

from scripts.analysis.semantic_ids.controlled_comparison import (
    encode_kmeans, prefix_diagnostics, write_json,
)
from scripts.semantic_ids.rqvae.rqvae import RQVAE

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output-dir', type=Path, help='Write verification and summary outputs here')
    args = parser.parse_args()
    root = args.run
    destination = root if args.output_dir is None else args.output_dir
    destination.mkdir(parents=True, exist_ok=True)
    results = json.loads((root / 'results.json').read_bytes())
    config = json.loads((root / 'config.json').read_bytes())
    assert len(results) == 2 * 2 * len(config['seeds'])
    repository = Path(__file__).resolve().parents[3]
    for saved_path, digest in config['sha256'].items():
        path = Path(saved_path)
        # Historical configs stored an absolute path to this repository's training script.
        if path.name == 'controlled_comparison.py':
            path = Path(__file__).with_name(path.name)
        elif not path.is_absolute():
            path = repository / path
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Input or training-code hash mismatch: {path}')
    with np.load(root / 'preprocessing.npz') as p:
        mean, std, train, test = [p[key] for key in ['mean', 'std', 'train', 'test']]
    assert len(set(train) & set(test)) == 0
    assert len(set(train) | set(test)) == len(train) + len(test)
    raw = np.load(repository / 'artifacts/semantic_ids/rqvae/hotel_embeddings.npy').astype(np.float32)
    x = (raw - mean) / std
    torch.set_num_threads(4)
    heldout_prefix = []
    with threadpool_limits(limits=4):
        for row in results:
            directory = root / f"{row['method']}-k{row['k']}-seed{row['seed']}"
            with np.load(directory / 'outputs.npz') as saved:
                codes, recon = saved['codes'], saved['reconstructed']
            if row['method'] == 'kmeans':
                with np.load(directory / 'model.npz') as model:
                    predicted, projected = encode_kmeans(x, model['centers'])
            else:
                b = torch.load(directory / 'model.pt', weights_only=True, map_location='cpu')
                model = RQVAE(b['input_dim'], b['hidden_dims'], b['latent_dim'], b['depth'], b['codebook_size'])
                model.load_state_dict(b['state_dict'])
                model.eval()
                with torch.inference_mode():
                    projected, predicted, _ = model(torch.from_numpy(x))
                predicted, projected = predicted.numpy(), projected.numpy()
            assert np.array_equal(predicted, codes)
            assert np.array_equal(projected * std + mean, recon)
            permutations = [np.random.default_rng(777 + i).permutation(len(test)) for i in range(config['permutations'])]
            heldout_prefix.append(dict(method=row['method'], k=row['k'], seed=row['seed'],
                                       prefix=prefix_diagnostics(raw[test], codes[test], permutations)))
    write_json(destination / 'heldout_prefix.json', heldout_prefix)
    summary = []
    for k in (16, 256):
        for method in ('kmeans', 'rqvae'):
            rows = [r for r in results if r['k'] == k and r['method'] == method]
            output = dict(k=k, method=method)
            for metric in ('neighbor_overlap10', 'mse', 'cosine_loss'):
                values = [r['heldout'][metric] for r in rows]
                output[metric + '_mean'] = float(np.mean(values))
                output[metric + '_sd'] = float(np.std(values, ddof=1)) if len(values) > 1 else None
            output['train_seconds_mean'] = float(np.mean([r['seconds'] for r in rows]))
            output['unique_triples'] = [r['unique_triples'] for r in rows]
            summary.append(output)
    write_json(destination / 'summary.json', summary)
    with (destination / 'summary.csv').open('w') as f:
        writer = csv.DictWriter(f, fieldnames=summary[0].keys())
        writer.writeheader()
        writer.writerows(summary)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3), layout='constrained')
    colors = ['#2563a6', '#cf6b30']
    labels = {'kmeans': 'K-means RQ', 'rqvae': 'RQ-VAE'}
    for j, k in enumerate((16, 256)):
        for i, method in enumerate(('kmeans', 'rqvae')):
            row = next(r for r in summary if r['k'] == k and r['method'] == method)
            pos = j + (i - .5) * .3
            axes[0].bar(pos, 100 * row['neighbor_overlap10_mean'], .28, color=colors[i],
                        yerr=100 * row['neighbor_overlap10_sd'] if row['neighbor_overlap10_sd'] is not None else None, capsize=4, label=labels[method] if j == 0 else None)
            for r in results:
                if r['k'] == k and r['method'] == method:
                    axes[0].plot(pos, 100 * r['heldout']['neighbor_overlap10'], 'o', color='#172b3a', ms=3)
            subset = [r for r in heldout_prefix if r['method'] == method and r['k'] == k]
            prefix_deltas = []
            for depth in range(3):
                values = [r['prefix'][depth]['delta'] for r in subset
                          if r['prefix'][depth]['delta'] is not None]
                prefix_deltas.append(float(np.mean(values)) if values else np.nan)
            axes[1].plot([1, 2, 3], prefix_deltas,
                             marker='o', color=colors[i], linestyle='-' if k == 16 else '--', label=f'{labels[method]}, K={k}')
    axes[0].set(xticks=[0, 1], xticklabels=['K = 16', 'K = 256'], ylabel='Top-10 neighbor overlap (%)',
                title=f"Held-out hotels (n = {config['test']})", ylim=(0, 45))
    axes[0].legend(frameon=False)
    axes[1].set(xticks=[1, 2, 3], xlabel='Shared prefix length', ylabel='Cosine similarity above shuffled IDs',
                title=f"Held-out prefix similarity (n = {config['test']})")
    axes[1].legend(frameon=False, fontsize=8, loc='upper left')
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle(f"Matched Sentence-T5 inputs and code capacity | {len(config['seeds'])} seeds", fontsize=12)
    for extension in ('png', 'svg', 'pdf'):
        fig.savefig(destination / f'comparison.{extension}', dpi=220, bbox_inches='tight')
    plt.close(fig)
    print(json.dumps(summary, indent=2))
    print('All saved bundles reproduced codes and reconstructions exactly.')


if __name__ == '__main__':
    main()
