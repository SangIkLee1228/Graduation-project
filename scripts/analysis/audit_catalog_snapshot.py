"""Audit saved catalog inputs without training, network access or artifact writes.

Run from the repository root with python -m scripts.analysis.audit_catalog_snapshot.
Both prefix partitions are measured in the saved sentence-T5 profile space.
"""
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path

import numpy as np
import torch

from scripts.semantic_ids.rqvae import rqvae


def read_json(path):
    return json.loads(path.read_bytes())


def prefix_stats(codes, similarity, left, right):
    result = []
    for depth in (1, 2, 3):
        prefixes = codes[:, :depth]
        _, labels, sizes = np.unique(prefixes, axis=0, return_inverse=True, return_counts=True)
        same = labels[left] == labels[right]
        result.append(dict(depth=depth, groups=len(sizes), singletons=int(sum(sizes == 1)),
                           largest=int(max(sizes)), pairs=int(same.sum()),
                           mean_cosine=float(similarity[same].mean()) if same.any() else None,
                           other_pairs_mean=float(similarity[~same].mean()) if (~same).any() else None))
    return result


def main():
    samples_path = Path('data/processed/hotel_sampled_reviews.json')
    profiles_path = samples_path.with_name('hotel_profiles.json')
    km_path = rqvae.ARTIFACTS_DIR.parent / 'rq_kmeans/hotel_semantic_ids_twkim.json'
    samples = read_json(samples_path)
    rows = read_json(rqvae.IDS_PATH)
    urls = [row['hotel_url'] for row in rows]
    assert [row['index'] for row in rows] == list(range(len(rows)))
    assert len(set(urls)) == len(rows)
    assert set(urls) == samples.keys() == read_json(profiles_path).keys()
    years = Counter()
    affected = 0
    for data in samples.values():
        dates = [date.fromisoformat(review['date'][:10]) for review in data['sampled_reviews']]
        years.update(d.year for d in dates)
        affected += any(d.year > 2017 for d in dates)

    emb = np.load(rqvae.EMB_PATH).astype(np.float32)
    assert emb.shape == (len(rows), rqvae.INPUT_DIM)
    norm = np.linalg.norm(emb, axis=1, keepdims=True)
    assert np.isfinite(emb).all() and (norm > 0).all()
    unit = emb / norm
    left, right = np.triu_indices(len(rows), k=1)
    cosine = (unit @ unit.T)[left, right]
    model = rqvae.RQVAE(rqvae.INPUT_DIM, rqvae.HIDDEN_DIMS, rqvae.LATENT_DIM,
                         rqvae.NUM_CODEBOOKS, rqvae.CODEBOOK_SIZE)
    model.load_state_dict(torch.load(rqvae.CKPT_PATH, weights_only=True, map_location='cpu'))
    model.eval()
    with torch.inference_mode():
        _, predicted, _ = model(torch.from_numpy((emb - emb.mean(0)) / (emb.std(0) + 1e-8)))
    counts = Counter()
    recovered = []
    for triple in predicted.tolist():
        key = tuple(triple)
        recovered.append(triple + [counts[key]])
        counts[key] += 1

    report = dict(hotels=len(rows), sampled_years=dict(sorted(years.items())),
                  hotels_after_2017=affected, all_pairs_mean_cosine=float(cosine.mean()))
    for label, path in [('rqvae', rqvae.OUTPUT_PATH), ('rq_kmeans', km_path)]:
        data = read_json(path)
        assert set(urls) == data.keys()
        codes = np.array([data[url]['semantic_id'] for url in urls])
        report[label] = dict(unique_full=len(np.unique(codes, axis=0)),
                             prefix=prefix_stats(codes, cosine, left, right))
        if label == 'rqvae':
            report[label]['checkpoint_full_matches'] = int((codes == recovered).all(axis=1).sum())
    paths = [samples_path, profiles_path, km_path, rqvae.IDS_PATH, rqvae.EMB_PATH,
             rqvae.OUTPUT_PATH, rqvae.CKPT_PATH]
    report['input_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
