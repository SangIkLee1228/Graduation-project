"""Static-catalog English preference retrieval pilot. Run with python -m scripts.evaluation.query_pilot."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from datetime import datetime, timezone
import importlib.metadata
import math
from pathlib import Path
from statistics import mean

from server.app.catalog import Candidate, Catalog, SemanticIDRanker, tokens

QUERIES = {
    "cleanliness": "I want a spotless hotel with clean rooms.",
    "service": "I'd like a hotel with friendly staff and excellent service.",
    "value": "I'm looking for good value for money on a budget.",
    "rooms": "I want a hotel with comfortable, high quality rooms.",
    "location": "A convenient location is my main priority.",
    "sleep quality": "I'd like a quiet hotel where I can get a good night's sleep.",
}


def digest(text):
    return hashlib.sha256(text.encode()).digest()


def review_evidence(raw, samples):
    excluded = {digest(r['text'] or '') for v in samples.values() for r in v['sampled_reviews']}
    popular = Counter()
    counts, sums = defaultdict(Counter), defaultdict(Counter)
    audit = Counter()
    with raw.open(encoding='utf-8') as source:
        for line in source:
            line = line.strip().rstrip(',')
            if line in ('[', ']', ''):
                continue
            r = json.loads(line)
            audit['raw'] += 1
            if digest(r['text'] or '') in excluded:
                audit['profile_text_excluded'] += 1
                continue
            author = r.get('author')
            if not author or author in ('null', '/undefined'):
                audit['unknown_author'] += 1
                continue
            url = r['hotel_url']
            if digest(author)[0] % 2 == 0:
                popular[url] += 1
                audit['popularity_rows'] += 1
                continue
            audit['label_pool_rows'] += 1
            for facet, score in (r.get('property_dict') or {}).items():
                if facet in QUERIES and 1 <= score <= 5:
                    counts[url][facet] += 1
                    sums[url][facet] += score
    return popular, counts, sums, audit


def train_trie(catalog, ids):
    # Each legal prefix learns its multinomial word counts from catalog documents.
    counts = defaultdict(Counter)
    leaves = {}
    for hid in ids:
        path = catalog.hotels[hid].sid
        leaves[path] = hid
        for depth in range(5):
            counts[path[:depth]].update(catalog.documents[hid])
    return dict(counts), leaves


def decode(counts, leaves, words):
    # Exact traversal: normalize conditional probabilities only among legal children.
    children = defaultdict(list)
    for prefix in counts:
        if prefix:
            children[prefix[:-1]].append(prefix)
    root = counts[()]
    background = {w: root[w] / root.total() for w in sorted(words) if root[w]}
    results = []

    def visit(prefix, logprob):
        if prefix in leaves:  # fixed four-token SID, then deterministic EOS
            results.append((leaves[prefix], logprob))
            return
        scores = []
        for child in children[prefix]:
            freq = counts[child]
            size = freq.total() + 50
            scores.append(sum(math.log((freq[w] + 50 * prob) / size) for w, prob in background.items()))
        peak = max(scores)
        normalizer = peak + math.log(sum(math.exp(s - peak) for s in scores))
        for child, score in zip(children[prefix], scores):
            visit(child, logprob + score - normalizer)

    visit((), 0)
    assert math.isclose(sum(math.exp(s) for _, s in results), 1)
    return [hid for hid, _ in sorted(results, key=lambda pair: (-pair[1], pair[0]))]


def metrics(order, relevant):
    if not relevant or not relevant <= set(order) or len(order) != len(set(order)):
        raise ValueError("Undefined relevance, missing target, or duplicate candidate")
    discounts = [1 / math.log2(i + 2) for i in range(10)]
    result = {'ndcg10': sum(d for h, d in zip(order, discounts) if h in relevant)
              / sum(discounts[:len(relevant)])}
    for k in (5, 10, 20):
        result[f'recall{k}'] = len(set(order[:k]) & relevant) / len(relevant)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('raw', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    samples_path = Path('data/processed/hotel_sampled_reviews.json')
    catalog_path = Path('frontend/public/data/hotels.json')
    samples = json.loads(samples_path.read_bytes())
    catalog = Catalog.load(catalog_path)
    pop, n, sums, audit = review_evidence(args.raw, samples)
    hotels = catalog.hotels
    ids = sorted(h for h, row in hotels.items() if all(n[row.url][f] >= 10 for f in QUERIES))
    if not ids:
        raise ValueError('No hotels satisfy the minimum evidence requirement for all six facets')
    counts, leaves = train_trie(catalog, ids)
    model_path = args.output / 'trie_model.json'
    model_path.write_text(json.dumps({'schema': 1, 'smoothing': 50, 'counts': [[p, c] for p,c in counts.items()],
                                      'leaves': list(leaves.items())}))
    model = json.loads(model_path.read_bytes())
    assert model['schema'] == 1 and model['smoothing'] == 50
    counts = {tuple(p): Counter(c) for p, c in model['counts']}
    leaves = {tuple(p): h for p, h in model['leaves']}
    details = {}
    for facet, query in QUERIES.items():
        words = set(tokens(query))
        relevant = {h for h in ids if sums[hotels[h].url][facet] >= 4.5 * n[hotels[h].url][facet]}
        bm = sorted((Candidate(h, hotels[h].sid, catalog.bm25(h, words), {}) for h in ids),
                    key=lambda c: (-c.score, c.hotel_id))
        ranks = {'MostPopular': sorted(ids, key=lambda h: (-pop[hotels[h].url], h)),
                 'BM25': [c.hotel_id for c in bm],
                 'BM25+SID': [c.hotel_id for c in SemanticIDRanker().rank(bm[:40]) + bm[40:]],
                 'TrieNB': decode(counts, leaves, words)}
        assert all(set(rank) == set(ids) for rank in ranks.values())
        details[facet] = dict(query=query, relevant=sorted(relevant), ranks=ranks,
                              metrics={k: metrics(rank, relevant) for k, rank in ranks.items()})
    summary = {k: {m: mean(d['metrics'][k][m] for d in details.values()) for m in scores}
               for k, scores in details[facet]['metrics'].items()}
    report = dict(candidates=ids, review_counts=audit, details=details, macro=summary)
    inputs = [args.raw, samples_path, catalog_path, Path(__file__), Path('server/app/catalog.py')]
    hashes = {}
    for path in inputs:
        with path.open('rb') as source:
            hashes[str(path)] = hashlib.file_digest(source, 'sha256').hexdigest()
    report['config'] = {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'queries': QUERIES,
        'minimum_facet_reviews': 10,
        'relevance_threshold': 4.5,
        'sid_rerank_candidates': 40,
        'trie_smoothing': 50,
        'label_source': 'Review subrating proxy labels on a fixed catalog',
        'input_sha256': hashes,
        'versions': {name: importlib.metadata.version(name) for name in ['pydantic', 'fastapi']},
    }
    (args.output / 'evaluation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(len(ids), json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
