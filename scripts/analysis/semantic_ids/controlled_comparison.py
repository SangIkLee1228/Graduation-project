"""Matched-input quantizer comparison. Outputs are isolated and never overwritten."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import time

import numpy as np
import sklearn
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits
import torch
from torch.utils.data import DataLoader, TensorDataset

from scripts.semantic_ids.rqvae.rqvae import RQVAE


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def cosine_matrix(x):
    norm = np.linalg.norm(x, axis=1, keepdims=True)
    if not np.isfinite(x).all() or (norm == 0).any():
        raise ValueError('Nonfinite or zero vector')
    return (x / norm) @ (x / norm).T


def neighbors(similarity, queries, k):
    values = similarity[queries].copy()
    values[np.arange(len(queries)), queries] = -np.inf
    # Stable index ordering resolves exact ties without consulting relevance.
    return np.argsort(-values, axis=1, kind='stable')[:, :k]


def group_similarity(unit, labels):
    _, group, sizes = np.unique(labels, return_inverse=True, return_counts=True)
    sums = np.zeros((len(sizes), unit.shape[1]), dtype=np.float64)
    np.add.at(sums, group, unit)
    numerator = float(np.square(sums).sum() - np.square(unit).sum())
    denominator = int(np.sum(sizes * (sizes - 1)))
    return numerator / denominator if denominator else None


def prefix_diagnostics(embeddings, codes, permutations):
    unit = embeddings.astype(np.float64)
    unit /= np.linalg.norm(unit, axis=1, keepdims=True)
    rows = []
    for depth in (1, 2, 3):
        _, labels, sizes = np.unique(codes[:, :depth], axis=0, return_inverse=True, return_counts=True)
        observed = group_similarity(unit, labels)
        null = [group_similarity(unit, labels[p]) for p in permutations] if observed is not None else []
        rows.append(dict(depth=depth, groups=len(sizes), singleton_groups=int(sum(sizes == 1)),
                         hotels_with_peer=int(sizes[sizes > 1].sum()), largest_group=int(max(sizes)),
                         pairs=int(sum(sizes * (sizes - 1)) // 2), cosine=observed,
                         shuffled_mean=float(np.mean(null)) if null else None,
                         shuffled_95_interval=np.quantile(null, [.025, .975]).tolist() if null else None,
                         delta=observed - float(np.mean(null)) if null else None,
                         permutation_p=(1 + sum(v >= observed for v in null)) / (len(null) + 1) if null else None))
    return rows


def encode_kmeans(x, centers):
    residual = x.copy()
    codes = []
    for center in centers:
        distance = (residual ** 2).sum(1, keepdims=True) - 2 * residual @ center.T + (center ** 2).sum(1)
        code = distance.argmin(1)
        residual -= center[code]
        codes.append(code)
    return np.stack(codes, axis=1), x - residual


def reconstruction_metrics(original, reconstructed, queries, reference):
    projected = neighbors(cosine_matrix(reconstructed), queries, 10)
    overlap = np.array([len(set(a) & set(b)) / 10 for a, b in zip(reference, projected)])
    a, b = original[queries], reconstructed[queries]
    cosine_loss = 1 - np.sum(a * b, axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return dict(mse=float(np.mean((a - b) ** 2)), cosine_loss=float(cosine_loss.mean()),
                neighbor_overlap10=float(overlap.mean()))


def fit_run(method, k, seed, x, train, directory, epochs):
    start = time.perf_counter()
    directory.mkdir()
    if method == 'kmeans':
        residual = x[train].copy()
        centers = []
        for _ in range(3):
            km = KMeans(n_clusters=k, random_state=seed, n_init=10).fit(residual)
            centers.append(km.cluster_centers_)
            residual -= km.cluster_centers_[km.labels_]
        np.savez(directory / 'model.npz', centers=np.stack(centers))
        codes, recon = encode_kmeans(x, np.stack(centers))
        with np.load(directory / 'model.npz') as bundle:
            restored_codes, restored_recon = encode_kmeans(x, bundle['centers'])
    else:
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = RQVAE(x.shape[1], [512, 256, 128], 32, 3, k)
        optimizer = torch.optim.Adam(model.parameters(), lr=.001)
        loader = DataLoader(TensorDataset(torch.from_numpy(x[train])), batch_size=64, shuffle=True)
        log = []
        for epoch in range(1, epochs + 1):
            model.train()
            total = 0
            for (batch,) in loader:
                optimizer.zero_grad()
                reconstruction, _, quantization_loss = model(batch)
                loss = torch.nn.functional.mse_loss(reconstruction, batch) + quantization_loss
                loss.backward()
                optimizer.step()
                total += loss.item() * len(batch)
            if epoch == 1 or epoch % 25 == 0:
                log.append(dict(epoch=epoch, loss=total / len(train)))
                print(f'{method} K={k} seed={seed} epoch={epoch} loss={total / len(train):.5f}', flush=True)
        write_json(directory / 'training.json', log)
        model.eval()
        with torch.inference_mode():
            reconstruction, predicted, _ = model(torch.from_numpy(x))
        codes, recon = predicted.numpy(), reconstruction.numpy()
        torch.save(dict(state_dict=model.state_dict(), input_dim=x.shape[1], hidden_dims=[512, 256, 128],
                        latent_dim=32, depth=3, codebook_size=k), directory / 'model.pt')
        bundle = torch.load(directory / 'model.pt', weights_only=True, map_location='cpu')
        restored = RQVAE(bundle['input_dim'], bundle['hidden_dims'], bundle['latent_dim'], bundle['depth'], bundle['codebook_size'])
        restored.load_state_dict(bundle['state_dict'])
        restored.eval()
        with torch.inference_mode():
            restored_recon, restored_codes, _ = restored(torch.from_numpy(x))
        restored_codes, restored_recon = restored_codes.numpy(), restored_recon.numpy()
    assert np.array_equal(codes, restored_codes)
    assert np.array_equal(recon, restored_recon)
    return codes, recon, time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--epochs', type=int, default=200)
    parser.add_argument('--seeds', type=int, nargs='+', default=[42, 43, 44])
    parser.add_argument('--permutations', type=int, default=200)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    source = Path('artifacts/semantic_ids/rqvae/hotel_embeddings.npy')
    mapping = source.with_name('hotel_embedding_ids.json')
    raw = np.load(source).astype(np.float32)
    rows = json.loads(mapping.read_bytes())
    assert len(rows) == len(raw) and [r['index'] for r in rows] == list(range(len(raw)))
    assert len({r['hotel_url'] for r in rows}) == len(rows)
    split = np.random.default_rng(20261202).permutation(len(raw))
    train, test = np.sort(split[:int(.8 * len(raw))]), np.sort(split[int(.8 * len(raw)):])
    mean, std = raw[train].mean(0), raw[train].std(0) + 1e-8
    x = (raw - mean) / std
    np.savez(args.output / 'preprocessing.npz', mean=mean, std=std, train=train, test=test)
    write_json(args.output / 'mapping.json', rows)
    config = dict(created_utc=datetime.now(timezone.utc).isoformat(), seeds=args.seeds, epochs=args.epochs,
                  permutation_seed=777, permutations=args.permutations, train=len(train), test=len(test),
                  codebook_sizes=[16, 256], depth=3, split_seed=20261202, normalization='train per-feature z-score',
                  hidden_dims=[512, 256, 128], latent_dim=32, batch_size=64, lr=.001, beta=.25,
                  kmeans_n_init=10, threads=4, platform=platform.platform(), numpy=np.__version__,
                  torch=torch.__version__, sklearn=sklearn.__version__,
                  sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [source, mapping, Path(__file__), Path('scripts/semantic_ids/rqvae/rqvae.py')]})
    write_json(args.output / 'config.json', config)
    permutations = [np.random.default_rng(777 + i).permutation(len(raw)) for i in range(args.permutations)]
    indices = np.arange(len(raw))
    similarity = cosine_matrix(raw)
    reference = neighbors(similarity, indices, 10)
    results = []
    with threadpool_limits(limits=4):
        for k in (16, 256):
            for seed in args.seeds:
                for method in ('kmeans', 'rqvae'):
                    directory = args.output / f'{method}-k{k}-seed{seed}'
                    codes, reconstructed, seconds = fit_run(method, k, seed, x, train, directory, args.epochs)
                    decoded = reconstructed * std + mean
                    np.savez(directory / 'outputs.npz', codes=codes, reconstructed=decoded)
                    result = dict(method=method, k=k, seed=seed, seconds=seconds,
                                  reload_exact=True, used_codes=[len(np.unique(codes[:, i])) for i in range(3)],
                                  unique_triples=len(np.unique(codes, axis=0)),
                                  all=reconstruction_metrics(raw, decoded, indices, reference),
                                  heldout=reconstruction_metrics(raw, decoded, test, reference[test]),
                                  train=reconstruction_metrics(raw, decoded, train, reference[train]),
                                  prefix=prefix_diagnostics(raw, codes, permutations))
                    write_json(directory / 'metrics.json', result)
                    results.append(result)
                    write_json(args.output / 'results.json', results)
                    print(json.dumps({key: result[key] for key in ['method', 'k', 'seed', 'seconds', 'heldout']}), flush=True)


if __name__ == '__main__':
    main()
