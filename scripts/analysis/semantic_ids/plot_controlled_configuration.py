"""Render the controlled experiment configuration as an outlined SVG table."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists. Choose a new --output path.')
    config = json.loads((args.run / 'config.json').read_text())
    regular = FontProperties(family='DejaVu Sans')
    bold = FontProperties(family='DejaVu Sans', weight='bold')
    matplotlib.rcParams['svg.fonttype'] = 'path'
    matplotlib.rcParams['svg.hashsalt'] = 'talk-to-book-controlled-table'
    fig = plt.figure(figsize=(22, 7), dpi=100, facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 2200), ylim=(700, 0))
    ax.axis('off')


    def text(x, y, label, size=22, weight=False):
        ax.text(x, y, label, ha='center', va='center', fontsize=size,
                fontproperties=bold if weight else regular, color='black', linespacing=1.25)


    text(1100, 65, 'Controlled comparison of Semantic ID construction', size=28, weight=True)
    for y in (130, 230, 370, 510):
        ax.plot([25, 2175], [y, y], color='black', linewidth=1.2, solid_capstyle='butt')
    for top, bottom in ((145, 215), (245, 355), (385, 495)):
        for x in (360, 1280, 1660):
            ax.plot([x, x], [top, bottom], color='black', linewidth=1.1, solid_capstyle='butt')
    centers = [192.5, 820, 1470, 1917.5]
    for x, label in zip(centers, ['Method', 'Representation', 'Residual stages', 'Entries per codebook']):
        text(x, 180, label, size=21, weight=True)
    for y, values in [(300, ['K-means RQ', 'Sentence-T5 embeddings\n768 dimensions', '3', '16 and 256']),
                      (440, ['RQ-VAE', 'Sentence-T5 embeddings, 768 dimensions\nLearned 32-dimensional latent space', '3', '16 and 256'])]:
        for col, (x, label) in enumerate(zip(centers, values)):
            text(x, y, label, size=21 if col == 1 else 23)
    text(1100, 565, 'Both use the same input embeddings, training-set normalization, and hotel split.', size=21)
    text(1100, 630, f"{config['train']:,} training hotels / {config['test']:,} held-out hotels / {len(config['seeds'])} random seeds", size=22)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, format='svg',
                metadata={'Date': None, 'Title': 'Controlled comparison of Semantic ID construction',
                          'Description': 'Matched Sentence-T5 inputs and code capacities. Split and seed counts come from config.json. Text is outlined.'})
    plt.close(fig)


if __name__ == '__main__':
    main()
