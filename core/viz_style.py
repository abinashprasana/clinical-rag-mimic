import matplotlib.pyplot as plt
import seaborn as sns

BG = '#FBFBF6'
SURFACE = '#FBFBF6'
SURFACE_ALT = '#E8EEEF'
BORDER = '#A7C0CA'
GRID = '#D3E0E4'
TEXT = '#17212B'
MUTED = '#465761'
ACCENT = '#1E4A5C'
ACCENT_LIGHT = '#C99A45'
ACCENT_DARK = '#112C38'
SUCCESS = '#1E4A5C'
WARNING = '#C99A45'
DANGER = '#B3261E'

# The colours of the site (static/css/base.css).
PALETTE = [ACCENT, '#5F8696', '#A7C0CA', '#8A5A17', '#465761']

def apply_style():
    sns.set_theme(style='darkgrid', palette=PALETTE, font='DejaVu Sans')
    plt.rcParams.update({
        'figure.dpi': 100,
        'savefig.dpi': 150,
        'figure.facecolor': BG,
        'savefig.facecolor': BG,
        'axes.facecolor': SURFACE,
        'axes.edgecolor': BORDER,
        'axes.labelcolor': MUTED,
        'axes.titlecolor': TEXT,
        'axes.titlesize': 13,
        'axes.titleweight': 600,
        'axes.titlepad': 16,
        'axes.labelsize': 10,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'font.size': 10,
        'text.color': TEXT,
        'xtick.color': MUTED,
        'ytick.color': MUTED,
        'grid.color': GRID,
        'grid.alpha': 0.7,
        'grid.linewidth': 0.7,
        'legend.facecolor': SURFACE_ALT,
        'legend.edgecolor': BORDER,
        'legend.labelcolor': TEXT,
        'legend.frameon': True,
        'legend.framealpha': 1,
    })

def save(path):
    plt.tight_layout()
    plt.savefig(path, bbox_inches='tight', facecolor=BG, edgecolor='none')
    plt.close()
