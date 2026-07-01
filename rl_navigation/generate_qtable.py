"""
Q-Table empirique — PoulBot PPO
Construit depuis data_semi_final.csv : Q(s,a) = récompense moyenne par (état, action)
"""

import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import TwoSlopeNorm

# ── Config ────────────────────────────────────────────────────────────────────
DATA_PATH = '/home/msi/ros2_ws/ppo/data_semi_final.csv'
OUT_DIR   = os.path.expanduser('~/curves_output/ppo_comparison')
OUT_FILE  = os.path.join(OUT_DIR, '10_q_table.png')
os.makedirs(OUT_DIR, exist_ok=True)

BG_DARK  = '#0d1117'
BG_PANEL = '#161b22'
GREEN    = '#00C896'
RED      = '#FF6B6B'
YELLOW   = '#FFD93D'
BLUE     = '#4ECDC4'
DPI      = 150

# ── Load data ─────────────────────────────────────────────────────────────────
df = pd.read_csv(DATA_PATH)

# ── Bins ──────────────────────────────────────────────────────────────────────
# Distance: 9 bins de 0.25 à 0.75 m
dist_edges = [0.24, 0.30, 0.34, 0.38, 0.41, 0.44, 0.47, 0.51, 0.56, 0.75]
dist_labels = [
    '0.24–0.30', '0.30–0.34', '0.34–0.38', '0.38–0.41',
    '0.41–0.44', '0.44–0.47', '0.47–0.51', '0.51–0.56', '0.56–0.75'
]

# Angle: 9 bins couvrant la plage principale
angle_edges = [-44, -15, -8, -3, 0, 3, 6, 9, 14, 25]
angle_labels = [
    '-44→-15°', '-15→-8°', '-8→-3°', '-3→0°',
    '0→3°', '3→6°', '6→9°', '9→14°', '14→25°'
]

n_dist  = len(dist_labels)
n_angle = len(angle_labels)
actions = [0, 1, 2]
action_names = ['Action 0\n(Avancer)', 'Action 1\n(Tourner G)', 'Action 2\n(Tourner D)']

# ── Discretize ────────────────────────────────────────────────────────────────
df['dist_bin']  = pd.cut(df['distance'], bins=dist_edges,
                          labels=range(n_dist), right=False)
df['angle_bin'] = pd.cut(df['angle'],    bins=angle_edges,
                          labels=range(n_angle), right=False)
df = df.dropna(subset=['dist_bin', 'angle_bin'])
df['dist_bin']  = df['dist_bin'].astype(int)
df['angle_bin'] = df['angle_bin'].astype(int)

# ── Build Q-tables ─────────────────────────────────────────────────────────────
# Q[action][dist_bin, angle_bin] = mean reward
Q     = {}   # mean reward
Q_cnt = {}   # sample count
for a in actions:
    Q[a]     = np.full((n_dist, n_angle), np.nan)
    Q_cnt[a] = np.zeros((n_dist, n_angle), dtype=int)

for (d, ang, a), grp in df.groupby(['dist_bin', 'angle_bin', 'action']):
    Q[a][d, ang]     = grp['reward'].mean()
    Q_cnt[a][d, ang] = len(grp)

# Greedy policy: action with highest Q-value per state (ignoring NaN)
Q_stack = np.stack([Q[a] for a in actions], axis=0)   # (3, n_dist, n_angle)
greedy = np.full((n_dist, n_angle), np.nan)
for i in range(n_dist):
    for j in range(n_angle):
        col = Q_stack[:, i, j]
        if not np.all(np.isnan(col)):
            greedy[i, j] = float(np.nanargmax(col))

# Count total samples per state
total_cnt = sum(Q_cnt[a] for a in actions)

# ── Figure ────────────────────────────────────────────────────────────────────
fig = plt.figure(figsize=(20, 14), facecolor=BG_DARK)
fig.suptitle('PoulBot PPO — Q-Table Empirique  |  Q(état, action) = Récompense moyenne observée',
             color='white', fontsize=15, fontweight='bold', y=0.99)

gs = fig.add_gridspec(3, 4, hspace=0.55, wspace=0.4,
                      left=0.07, right=0.97, top=0.93, bottom=0.08)

# ── Colormap centré sur 0 ─────────────────────────────────────────────────────
all_vals = np.concatenate([Q[a].ravel() for a in actions])
all_vals = all_vals[~np.isnan(all_vals)]
vmin, vmax = all_vals.min(), all_vals.max()
norm = TwoSlopeNorm(vmin=vmin, vcenter=0, vmax=vmax)

def draw_qtable(ax, mat, cnt, title, cmap='RdYlGn', use_norm=True, is_policy=False):
    ax.set_facecolor(BG_PANEL)
    kw = dict(cmap=cmap, aspect='auto', interpolation='nearest')
    if use_norm:
        im = ax.imshow(mat, norm=norm, **kw)
    else:
        im = ax.imshow(mat, **kw)

    # Annotate cells
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = mat[i, j]
            if np.isnan(val):
                ax.text(j, i, '—', ha='center', va='center',
                        color='#555', fontsize=6)
                continue
            if is_policy:
                sym = ['→', '↰', '↱'][int(val)]
                c_sym = [GREEN, BLUE, YELLOW][int(val)]
                n = cnt[i, j]
                ax.text(j, i, sym,   ha='center', va='center',
                        color=c_sym, fontsize=14, fontweight='bold')
                ax.text(j, i + 0.38, f'n={n}', ha='center', va='center',
                        color='#888', fontsize=5)
            else:
                n = cnt[i, j]
                col = 'white' if abs(val) > 0.5 else '#cccccc'
                ax.text(j, i, f'{val:.2f}',
                        ha='center', va='center', color=col,
                        fontsize=7, fontweight='bold' if n > 20 else 'normal')
                ax.text(j, i + 0.38, f'n={n}',
                        ha='center', va='center', color='#777', fontsize=5)

    ax.set_xticks(range(n_angle))
    ax.set_xticklabels(angle_labels, rotation=40, ha='right',
                       color='#aaaaaa', fontsize=6)
    ax.set_yticks(range(n_dist))
    ax.set_yticklabels(dist_labels, color='#aaaaaa', fontsize=7)
    ax.set_xlabel('Angle (rad → degrés approx.)', color='#888', fontsize=7)
    ax.set_ylabel('Distance capteur (m)', color='#888', fontsize=7)
    ax.set_title(title, color='white', fontsize=9, fontweight='bold', pad=6)
    for spine in ax.spines.values():
        spine.set_edgecolor('#333')
    return im

# ── Q(s, a) pour chaque action ─────────────────────────────────────────────────
im_ref = None
for col, a in enumerate(actions):
    ax = fig.add_subplot(gs[0, col])
    im = draw_qtable(ax, Q[a], Q_cnt[a], f'{action_names[a]}  —  Q(s, a=={a})')
    if im_ref is None:
        im_ref = im

# Colorbar Q-values
cax = fig.add_subplot(gs[0, 3])
cax.set_facecolor(BG_DARK)
cbar = fig.colorbar(im_ref, ax=cax, fraction=0.8, pad=0.05)
cbar.ax.yaxis.set_tick_params(color='white', labelcolor='white', labelsize=8)
cbar.set_label('Q(s,a) = Récompense moyenne', color='white', fontsize=9)
cbar.ax.set_facecolor(BG_DARK)
cax.axis('off')

# ── Greedy policy ──────────────────────────────────────────────────────────────
ax_pol = fig.add_subplot(gs[1, :2])
policy_cmap = matplotlib.colors.ListedColormap([GREEN, BLUE, YELLOW])
draw_qtable(ax_pol, greedy, total_cnt,
            'Politique Greedy — argmax_a Q(s,a)  [→ avancer  ↰ gauche  ↱ droite]',
            cmap=policy_cmap, use_norm=False, is_policy=True)

# Legend for policy
patches_p = [
    mpatches.Patch(color=GREEN,  label='Action 0 → Avancer'),
    mpatches.Patch(color=BLUE,   label='Action 1 ↰ Tourner gauche'),
    mpatches.Patch(color=YELLOW, label='Action 2 ↱ Tourner droite'),
]
ax_pol.legend(handles=patches_p, loc='lower right', facecolor=BG_DARK,
              edgecolor='#333', labelcolor='white', fontsize=8)

# ── Value function V(s) = max_a Q(s,a) ────────────────────────────────────────
ax_val = fig.add_subplot(gs[1, 2:])
V = np.full((n_dist, n_angle), np.nan)
for i in range(n_dist):
    for j in range(n_angle):
        col = Q_stack[:, i, j]
        if not np.all(np.isnan(col)):
            V[i, j] = float(np.nanmax(col[~np.isnan(col)]))
draw_qtable(ax_val, V, total_cnt,
            'Fonction Valeur  V(s) = max_a Q(s,a)',
            cmap='RdYlGn', use_norm=True)

# ── Fréquence de visite ─────────────────────────────────────────────────────────
ax_cnt = fig.add_subplot(gs[2, :2])
ax_cnt.set_facecolor(BG_PANEL)
total_log = np.log1p(total_cnt).astype(float)
im_cnt = ax_cnt.imshow(total_log, cmap='Blues', aspect='auto', interpolation='nearest')
for i in range(n_dist):
    for j in range(n_angle):
        n = total_cnt[i, j]
        col = 'white' if n > 30 else ('#aaa' if n > 5 else '#555')
        ax_cnt.text(j, i, str(n), ha='center', va='center', color=col, fontsize=7)
ax_cnt.set_xticks(range(n_angle))
ax_cnt.set_xticklabels(angle_labels, rotation=40, ha='right', color='#aaaaaa', fontsize=6)
ax_cnt.set_yticks(range(n_dist))
ax_cnt.set_yticklabels(dist_labels, color='#aaaaaa', fontsize=7)
ax_cnt.set_title('Fréquence de visite des états  (nombre d\'échantillons)',
                 color='white', fontsize=9, fontweight='bold', pad=6)
ax_cnt.set_xlabel('Angle', color='#888', fontsize=7)
ax_cnt.set_ylabel('Distance', color='#888', fontsize=7)
for spine in ax_cnt.spines.values():
    spine.set_edgecolor('#333')
cbar2 = fig.colorbar(im_cnt, ax=ax_cnt, fraction=0.03)
cbar2.ax.yaxis.set_tick_params(color='white', labelcolor='white', labelsize=7)
cbar2.set_label('log(1+n)', color='white', fontsize=7)

# ── Stats par action ───────────────────────────────────────────────────────────
ax_st = fig.add_subplot(gs[2, 2:])
ax_st.set_facecolor(BG_PANEL)
ax_st.axis('off')

lines = [
    ('RÉSUMÉ Q-TABLE', None, 'header'),
    ('', None, 'spacer'),
    ('États total (dist × angle) :', f'{n_dist} × {n_angle} = {n_dist*n_angle}', 'stat'),
    ('Échantillons total :', f'{len(df):,}', 'stat'),
    ('', None, 'spacer'),
    ('Action 0 (Avancer)   — n :', f'{df[df["action"]==0].shape[0]:,}  ({100*df[df["action"]==0].shape[0]/len(df):.1f}%)', 'a0'),
    ('  Q moyen :', f'{np.nanmean(Q[0]):.4f}', 'a0'),
    ('  Q max   :', f'{np.nanmax(Q[0]):.4f}', 'a0'),
    ('', None, 'spacer'),
    ('Action 1 (Tourner G) — n :', f'{df[df["action"]==1].shape[0]:,}  ({100*df[df["action"]==1].shape[0]/len(df):.1f}%)', 'a1'),
    ('  Q moyen :', f'{np.nanmean(Q[1]):.4f}', 'a1'),
    ('  Q max   :', f'{np.nanmax(Q[1]):.4f}', 'a1'),
    ('', None, 'spacer'),
    ('Action 2 (Tourner D) — n :', f'{df[df["action"]==2].shape[0]:,}  ({100*df[df["action"]==2].shape[0]/len(df):.1f}%)', 'a2'),
    ('  Q moyen :', f'{np.nanmean(Q[2]):.4f}', 'a2'),
    ('  Q max   :', f'{np.nanmax(Q[2]):.4f}', 'a2'),
    ('', None, 'spacer'),
    ('Politique dominante :', 'Action 0 dans la zone cible', 'stat'),
    ('État optimal :', '0.41–0.44m  |  angle ≈ 0°', 'stat'),
]

color_map = {'header': YELLOW, 'a0': GREEN, 'a1': BLUE, 'a2': YELLOW, 'stat': 'white', 'spacer': 'white'}
y = 0.97
for label, val, typ in lines:
    if typ == 'spacer':
        y -= 0.04
        continue
    c = color_map[typ]
    ax_st.text(0.02, y, label, transform=ax_st.transAxes, color=c,
               fontsize=8, va='top',
               fontweight='bold' if typ == 'header' else 'normal',
               fontfamily='monospace')
    if val:
        ax_st.text(0.60, y, val, transform=ax_st.transAxes, color='white',
                   fontsize=8, va='top', fontfamily='monospace')
    y -= 0.055

for spine in ax_st.spines.values():
    spine.set_edgecolor('#333')

# ── Watermark zone cible ───────────────────────────────────────────────────────
for ax in [fig.axes[0], fig.axes[1], fig.axes[2]]:
    try:
        # Highlight target distance rows (0.41-0.44m → bins 4 and 5)
        for row in [4, 5]:
            ax.axhline(row - 0.5, color=GREEN, lw=0.8, ls='--', alpha=0.4)
            ax.axhline(row + 0.5, color=GREEN, lw=0.8, ls='--', alpha=0.4)
    except:
        pass

fig.savefig(OUT_FILE, dpi=DPI, facecolor=BG_DARK, bbox_inches='tight')
plt.close(fig)
print(f"Saved: {OUT_FILE}")
print(f"Size: {os.path.getsize(OUT_FILE)/1024:.1f} KB")
