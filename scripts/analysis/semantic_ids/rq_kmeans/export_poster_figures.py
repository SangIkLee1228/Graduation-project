"""Reproduce the poster's C1 keyword plot or vectorize the preserved t-SNE image."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib as mpl
import analyze_level_semantics_twkim as analysis

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OUTPUT = ROOT / "experiments/codex_gen_poster_figures"
DEFAULT_TSNE = ROOT / "reports/semantic_ids/rq_kmeans/fig_b_tsne_levels.png"


def describe_input(path):
    return {
        "path": str(path.resolve()),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def export_keywords(args, output):
    rows = analysis.load_data(args.semantic_ids, args.profiles)
    title = "Fig C. Top TF-IDF Keywords per L1 (C1) Cluster"
    for suffix in ("svg", "pdf", "png"):
        analysis._keyword_figure(
            rows, "c1", f"fig_c_keywords_l1.{suffix}", title, output_dir=output,
        )
    return {
        "method": "TF-IDF recomputed from profiles grouped by C1",
        "inputs": [describe_input(args.semantic_ids), describe_input(args.profiles)],
        "hotel_count": len(rows),
        "settings": {
            "max_features": 300,
            "token_pattern": "[a-zA-Z]{4,}",
            "ngram_range": [1, 1],
            "top_terms_per_cluster": 6,
            "stopwords": sorted(analysis.STOPWORDS),
            "ranking": "numpy.argsort(scores)[::-1][:6] (legacy plot behavior)",
        },
    }


def trace_tsne(args, output):
    try:
        import vtracer
    except ImportError as exc:
        raise RuntimeError(
            "Install the tracing dependency with uv run --with vtracer==1.0.0 "
            "python scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py "
            "tsne-trace"
        ) from exc

    settings = {
        "filter_speckle": 2,
        "color_precision": 7,
        "layer_difference": 8,
        "length_threshold": 3,
        "path_precision": 2,
    }
    destination = output / "fig_b_tsne_levels_outlined.svg"
    vtracer.convert_file(str(args.tsne_png), str(destination), vtracer.Config(**settings))
    return {
        "method": "Outline tracing of the preserved raster t-SNE plot",
        "inputs": [describe_input(args.tsne_png)],
        "settings": settings,
        "scope": (
            "Original point placement and labels are traced from the PNG. "
            "Embeddings and t-SNE coordinates are not recomputed. "
            "Contour approximations can affect marker and glyph boundaries."
        ),
    }


def validate_svg(path):
    tags = [element.tag.rsplit("}", 1)[-1] for element in ET.parse(path).iter()]
    if "image" in tags or "path" not in tags:
        raise RuntimeError(f"Expected vector paths without embedded raster images: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure", choices=("keywords", "tsne-trace"))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--semantic-ids", type=Path, default=analysis.SIDS_PATH)
    parser.add_argument("--profiles", type=Path, default=analysis.PROFILES_PATH)
    parser.add_argument("--tsne-png", type=Path, default=DEFAULT_TSNE)
    args = parser.parse_args()

    output = args.output_dir.resolve()
    names = (
        [f"fig_c_keywords_l1.{suffix}" for suffix in ("svg", "pdf", "png")]
        if args.figure == "keywords" else ["fig_b_tsne_levels_outlined.svg"]
    )
    manifest = output / f"{args.figure}_run.json"
    required_inputs = (
        [args.semantic_ids, args.profiles]
        if args.figure == "keywords" else [args.tsne_png]
    )
    missing = [str(path) for path in required_inputs if not path.is_file()]
    if missing:
        parser.error("Missing inputs: " + ", ".join(missing))
    existing = [str(path) for path in [manifest, *(output / name for name in names)] if path.exists()]
    if existing:
        parser.error("Outputs already exist. Choose a new --output-dir: " + ", ".join(existing))

    output.mkdir(parents=True, exist_ok=True)
    # Preserve text appearance when the SVG is opened on a machine with different fonts.
    mpl.rcParams["svg.fonttype"] = "path"
    mpl.rcParams["pdf.fonttype"] = 42
    report = export_keywords(args, output) if args.figure == "keywords" else trace_tsne(args, output)
    for name in names:
        path = output / name
        if path.suffix == ".svg":
            validate_svg(path)
    packages = ["numpy", "scikit-learn", "matplotlib", "seaborn"]
    if args.figure == "tsne-trace":
        packages.append("vtracer")
    report["python"] = sys.version
    report["versions"] = {package: importlib.metadata.version(package) for package in packages}
    report["outputs"] = [describe_input(output / name) for name in names]
    manifest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {args.figure} to {output}")


if __name__ == "__main__":
    main()
