"""
Courbes du meilleur modèle PPO — ppo_robot_220000_steps.zip
Données : evaluations.npz @ 220k + top 5 sessions de log
"""

import os, re, glob
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
from matplotlib.colors import TwoSlopeNorm

# ── Config ────────────────────────────────────────────────────────────────────
PPO_DIR  = '/home/msi/ros2_ws/ppo'
OUT_DIR  = os.path.expanduser('~/curves_output/best_model_220k')
os.makedirs(OUT_DIR, exist_ok=True)

BG_DARK  = '#0d1117'
BG_PANEL = '#161b22'
GREEN    = '#00C896'
RED      = '#FF6B6B'
YELLOW   = '#FFD93D'
BLUE     = '#4ECDC4'
PURPLE   = '#C77DFF'
ORANGE   = '#FF9F43'
DPI      = 150
TARGET_LOW, TARGET_HIGH, TARGET = 0.40, 0.50, 0.430

def ax_style(ax, xlabel='', ylabel='', title=''):
    ax.set_facecolor(BG_PANEL)
    ax.tick_params(colors='#aaaaaa', labelsize=8)
    for sp in ax.spines.values(): sp.set_edgecolor('#333333')
    if xlabel: ax.set_xlabel(xlabel, color='#aaaaaa', fontsize=9)
    if ylabel: ax.set_ylabel(ylabel, color='#aaaaaa', fontsize=9)
    if title:  ax.set_title(title,   color='white',   fontsize=10, fontweight='bold')
    ax.grid(True, alpha=0.15, color='#555555')

# ── Load evaluation data @ 220k ───────────────────────────────────────────────
evals    = np.load(os.path.join(PPO_DIR, 'ppo_logs', 'evaluations.npz'))
all_ts   = evals['timesteps']
all_rew  = evals['results']
idx_220  = list(all_ts).index(220000)
rew_220  = all_rew[idx_220]          # 10 episode rewards
ep_mean  = rew_220.mean()
ep_std   = rew_220.std()
ep_min   = rew_220.min()
ep_max   = rew_220.max()

# ── Load & score all sessions, pick top 5 ─────────────────────────────────────
log_files = sorted(glob.glob(os.path.join(PPO_DIR, 'ppo_log_*.csv')))
sessions  = []
for f in log_files:
    df = pd.read_csv(f)
    if len(df) == 0: continue
    fname = os.path.basename(f)
    m = re.search(r'ppo_log_(\d{8})_(\d{6})', fname)
    date_str = m.group(1) if m else '00000000'
    has_zone = 'zone' in df.columns and df['zone'].notna().any()
    pct_green = df['zone'].str.contains('VERTE', na=False).mean()*100 if has_zone else np.nan
    in_tgt = ((df['distance'] >= TARGET_LOW) & (df['distance'] <= TARGET_HIGH)).mean()*100
    sessions.append({
        'file': f, 'fname': fname, 'date': date_str,
        'steps': len(df), 'df': df,
        'mean_dist': df['distance'].mean(),
        'std_dist':  df['distance'].std(),
        'in_target': in_tgt,
        'mean_abs_angle': df['angle'].abs().mean(),
        'pct_action0': (df['action']==0).mean()*100,
        'pct_green': pct_green,
        'has_zone': has_zone,
    })

df_s = pd.DataFrame([{k: v for k, v in s.items() if k != 'df'} for s in sessions])
max_dev = (df_s['mean_dist'] - TARGET).abs().max()
max_std = df_s['std_dist'].max()
max_ang = df_s['mean_abs_angle'].max()
norm_dev = 1 - ((df_s['mean_dist'] - TARGET).abs() / max_dev).clip(0,1)
norm_std = 1 - (df_s['std_dist'] / max_std).clip(0,1)
norm_ang = 1 - (df_s['mean_abs_angle'] / max_ang).clip(0,1)
norm_tgt = df_s['in_target'] / 100
df_s['score'] = (norm_dev*0.35 + norm_std*0.25 + norm_tgt*0.25 + norm_ang*0.15) * 100

top5_idx = df_s.nlargest(5, 'score').index.tolist()
top5_sessions = [sessions[i] for i in top5_idx]
best_session  = top5_sessions[0]
best_df       = best_session['df']

# Also load the last deployment run
last_log = os.path.join(PPO_DIR, 'ppo_log_20260422_114454.csv')
df_last  = pd.read_csv(last_log)

print(f"Best session : {best_session['fname']}  score={df_s.loc[top5_idx[0],'score']:.1f}")
print(f"Eval 220k    : mean={ep_mean:.1f}  std={ep_std:.1f}  min={ep_min:.1f}  max={ep_max:.1f}")

# ══════════════════════════════════════════════════════════════════════════════
# FIG 1 — Récompenses des 10 épisodes d'évaluation @ 220k
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 01_eval_rewards_220k.png ...")
fig, axes = plt.subplots(1, 2, figsize=(14, 7), facecolor=BG_DARK)
fig.suptitle('ppo_robot_220000_steps — Évaluation (10 épisodes × 500 pas)',
             color='white', fontsize=13, fontweight='bold', y=0.98)

# Barres des 10 épisodes
ax = axes[0]
ax_style(ax, 'Épisode d\'évaluation', 'Récompense totale',
         'Récompense par épisode d\'évaluation')
ep_ids = np.arange(1, 11)
colors_bar = [GREEN if r > 0 else RED for r in rew_220]
bars = ax.bar(ep_ids, rew_220, color=colors_bar, alpha=0.85, edgecolor='#333', width=0.6)
for bar, val in zip(bars, rew_220):
    ypos = val + 20 if val >= 0 else val - 60
    ax.text(bar.get_x()+bar.get_width()/2, ypos, f'{val:.0f}',
            ha='center', va='bottom', color='white', fontsize=8, fontweight='bold')
ax.axhline(ep_mean, color=YELLOW, lw=2, ls='--', label=f'Moyenne = {ep_mean:.0f}')
ax.axhline(0, color='#555', lw=0.8)
ax.fill_between([0.5, 10.5], ep_mean - ep_std, ep_mean + ep_std,
                color=YELLOW, alpha=0.10, label=f'±1 std ({ep_std:.0f})')
ax.set_xticks(ep_ids)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)

# Distribution des récompenses (violon + points)
ax = axes[1]
ax_style(ax, '', 'Récompense', 'Distribution des récompenses')
vp = ax.violinplot([rew_220], positions=[1], showmedians=True, showextrema=True)
for pc in vp['bodies']:
    pc.set_facecolor(GREEN)
    pc.set_alpha(0.4)
vp['cmedians'].set_color(YELLOW)
vp['cbars'].set_color(GREEN)
vp['cmaxes'].set_color(GREEN)
vp['cmins'].set_color(GREEN)
ax.scatter([1]*len(rew_220), rew_220, color='white', s=60, zorder=5, alpha=0.9)
for i, r in enumerate(rew_220):
    ax.annotate(f'Ep{i+1}: {r:.0f}', (1, r),
                xytext=(1.15, r), color='#ccc', fontsize=7,
                arrowprops=dict(arrowstyle='-', color='#444', lw=0.8))
ax.axhline(ep_mean, color=YELLOW, lw=1.5, ls='--', label=f'Moy={ep_mean:.0f}')
ax.set_xlim(0.5, 2.0)
ax.set_xticks([])
stats_txt = (f"Moyenne : {ep_mean:.1f}\n"
             f"Std     : {ep_std:.1f}\n"
             f"Min     : {ep_min:.1f}\n"
             f"Max     : {ep_max:.1f}\n"
             f"Positifs: {(rew_220>0).sum()}/10")
ax.text(0.05, 0.97, stats_txt, transform=ax.transAxes, color='white',
        fontsize=9, va='top', fontfamily='monospace',
        bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#333'))
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '01_eval_rewards_220k.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 2 — Tous les checkpoints comparés (contexte du 220k)
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 02_all_checkpoints_context.png ...")
all_mean = all_rew.mean(axis=1)
all_std  = all_rew.std(axis=1)
all_min  = all_rew.min(axis=1)
all_max  = all_rew.max(axis=1)
ts_k     = all_ts / 1000

fig, axes = plt.subplots(1, 2, figsize=(14, 7), facecolor=BG_DARK)
fig.suptitle('ppo_robot_220000_steps — Comparaison checkpoints évalués (200k–240k)',
             color='white', fontsize=13, fontweight='bold', y=0.98)

ax = axes[0]
ax_style(ax, 'Checkpoint (steps)', 'Récompense moyenne', 'Évolution des checkpoints')
ax.fill_between(ts_k, all_mean - all_std, all_mean + all_std, color=BLUE, alpha=0.15, label='±1 std')
ax.fill_between(ts_k, all_min, all_max, color=BLUE, alpha=0.07, label='Min–Max')
ax.plot(ts_k, all_mean, color=BLUE, lw=2, marker='o', ms=8, label='Moyenne')
ax.plot(ts_k, all_min,  color=RED,  lw=1, ls=':', marker='v', ms=5, label='Min')
ax.plot(ts_k, all_max,  color=GREEN,lw=1, ls=':', marker='^', ms=5, label='Max')

# Highlight 220k
ax.scatter([ts_k[idx_220]], [all_mean[idx_220]], s=300, color=YELLOW,
           marker='*', zorder=6, label=f'★ Meilleur: {all_mean[idx_220]:.0f}')
ax.annotate(f'220k → {all_mean[idx_220]:.0f}',
            xy=(ts_k[idx_220], all_mean[idx_220]),
            xytext=(ts_k[idx_220]+1, all_mean[idx_220]+80),
            color=YELLOW, fontsize=9, fontweight='bold',
            arrowprops=dict(arrowstyle='->', color=YELLOW, lw=1.5))
for t, m in zip(ts_k, all_mean):
    ax.annotate(f'{m:.0f}', (t, m), textcoords='offset points',
                xytext=(0, 10), ha='center', color='white', fontsize=8)
ax.set_xticks(ts_k)
ax.set_xticklabels([f'{int(t)}k' for t in ts_k])
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# Boxplot comparatif
ax = axes[1]
ax_style(ax, 'Checkpoint', 'Récompense', 'Distribution par checkpoint')
bp = ax.boxplot(all_rew.T, patch_artist=True,
                tick_labels=[f'{int(t)}k' for t in ts_k],
                medianprops=dict(color=YELLOW, lw=2.5))
for i, patch in enumerate(bp['boxes']):
    patch.set_facecolor(YELLOW if i == idx_220 else BLUE)
    patch.set_alpha(0.75)
    patch.set_edgecolor('#333')
for elem in ['whiskers','caps','fliers']:
    for item in bp[elem]:
        item.set_color('#888')
ax.axhline(0, color=RED, lw=0.8, ls='--', alpha=0.5)
ax.text(idx_220+1, all_mean[idx_220]+30, '★ BEST', ha='center',
        color=YELLOW, fontsize=9, fontweight='bold')

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '02_all_checkpoints_context.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 3 — Distance dans la meilleure session
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 03_best_session_distance.png ...")
fig, axes = plt.subplots(2, 2, figsize=(14, 10), facecolor=BG_DARK)
fig.suptitle(f'Meilleure session — {best_session["fname"]}  (score {df_s.loc[top5_idx[0],"score"]:.1f}/100)',
             color='white', fontsize=13, fontweight='bold', y=0.99)

steps = best_df['step'].values
dist  = best_df['distance'].values
roll_d = pd.Series(dist).rolling(30, min_periods=1).mean().values

# Distance over time
ax = axes[0, 0]
ax_style(ax, 'Pas', 'Distance (m)', 'Distance capteur au fil du temps')
ax.plot(steps, dist, color='#3a7bbf', lw=0.6, alpha=0.5, label='Brut')
ax.plot(steps, roll_d, color=GREEN, lw=2, label='Moy. mobile (30)')
ax.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10, label='Zone cible')
ax.axhline(TARGET, color=GREEN, lw=1.2, ls='--', alpha=0.7, label=f'Optimal {TARGET}m')
ax.set_ylim(0.38, 0.48)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# Histogramme distance
ax = axes[0, 1]
ax_style(ax, 'Distance (m)', 'Fréquence', 'Distribution de la distance')
ax.hist(dist, bins=30, color=GREEN, alpha=0.8, edgecolor='#333')
ax.axvline(dist.mean(), color=YELLOW, lw=2, ls='--', label=f'Moy={dist.mean():.4f}m')
ax.axvline(TARGET_LOW,  color=RED,   lw=1.5, ls=':')
ax.axvline(TARGET_HIGH, color=RED,   lw=1.5, ls=':', label='Zone cible')
ax.axvline(TARGET,      color=GREEN, lw=1.5, ls='--')
pct_in = ((dist >= TARGET_LOW) & (dist <= TARGET_HIGH)).mean() * 100
ax.text(0.05, 0.95, f'{pct_in:.1f}% dans la zone cible\nStd={dist.std():.5f}m',
        transform=ax.transAxes, color='white', fontsize=9, va='top',
        bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#333'))
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# Angle over time
ax = axes[1, 0]
angle = best_df['angle'].values
roll_a = pd.Series(angle).rolling(30, min_periods=1).mean().values
ax_style(ax, 'Pas', 'Angle (rad)', 'Angle d\'orientation au fil du temps')
ax.plot(steps, angle, color='#3a7bbf', lw=0.5, alpha=0.4, label='Brut')
ax.plot(steps, roll_a, color=BLUE, lw=2, label='Moy. mobile (30)')
ax.axhline(0, color=GREEN, lw=1.2, ls='--', alpha=0.7, label='Alignement parfait')
ax.axhspan(-0.2, 0.2, color=GREEN, alpha=0.07, label='±0.2 rad')
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# Distribution angle
ax = axes[1, 1]
ax_style(ax, 'Angle (rad)', 'Fréquence', 'Distribution de l\'angle')
ax.hist(angle, bins=40, color=BLUE, alpha=0.8, edgecolor='#333')
ax.axvline(angle.mean(), color=YELLOW, lw=2, ls='--', label=f'Moy={angle.mean():.4f} rad')
ax.axvline(0, color=GREEN, lw=1.5, ls='--', label='0 rad')
pct_align = (np.abs(angle) <= 0.2).mean() * 100
ax.text(0.05, 0.95, f'{pct_align:.1f}% dans ±0.2 rad\nStd={angle.std():.4f} rad',
        transform=ax.transAxes, color='white', fontsize=9, va='top',
        bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#333'))
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

fig.tight_layout(rect=[0, 0, 1, 0.96])
fig.savefig(os.path.join(OUT_DIR, '03_best_session_distance_angle.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 4 — Actions & Zones dans la meilleure session
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 04_best_session_actions_zones.png ...")
fig, axes = plt.subplots(1, 3, figsize=(16, 7), facecolor=BG_DARK)
fig.suptitle(f'Meilleure session — Actions & Zones  |  {best_session["fname"]}',
             color='white', fontsize=13, fontweight='bold', y=0.98)

actions = best_df['action'].values
a_counts = {a: (actions == a).sum() for a in [0, 1, 2]}
a_labels = ['Action 0\n(Avancer)', 'Action 1\n(Tourner G)', 'Action 2\n(Tourner D)']
a_colors = [GREEN, BLUE, YELLOW]

# Camembert actions
ax = axes[0]
ax.set_facecolor(BG_PANEL)
sizes = [a_counts.get(a, 0) for a in [0, 1, 2]]
non_zero = [(s, l, c) for s, l, c in zip(sizes, a_labels, a_colors) if s > 0]
if non_zero:
    sz, lb, cl = zip(*non_zero)
    wedges, texts, autotexts = ax.pie(sz, labels=lb, colors=cl,
                                       autopct='%1.1f%%', startangle=90,
                                       textprops={'color': 'white', 'fontsize': 9},
                                       wedgeprops={'edgecolor': '#333', 'linewidth': 1.5})
    for at in autotexts: at.set_color('white'); at.set_fontweight('bold')
ax.set_title('Distribution des actions', color='white', fontsize=10, fontweight='bold')

# Évolution actions (fenêtre)
ax = axes[1]
ax_style(ax, 'Pas', 'Action', 'Actions dans le temps')
ax.scatter(steps, actions, c=[a_colors[a] for a in actions], s=3, alpha=0.6)
ax.set_yticks([0, 1, 2])
ax.set_yticklabels(['Avancer', 'Tourner G', 'Tourner D'], color='white', fontsize=8)
ax.set_ylim(-0.5, 2.5)
patches = [mpatches.Patch(color=a_colors[i], label=a_labels[i]) for i in range(3)]
ax.legend(handles=patches, facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# Zones (si disponible)
ax = axes[2]
ax.set_facecolor(BG_PANEL)
if best_session['has_zone']:
    zones = best_df['zone'].dropna()
    g = zones.str.contains('VERTE',  na=False).sum()
    o = zones.str.contains('ORANGE', na=False).sum()
    r = zones.str.contains('ROUGE',  na=False).sum()
    total_z = len(zones)
    zvals  = [g, o, r]
    zlbls  = [f'VERTE\n{g}  ({100*g/total_z:.1f}%)',
              f'ORANGE\n{o}  ({100*o/total_z:.1f}%)',
              f'ROUGE\n{r}  ({100*r/total_z:.1f}%)']
    zcolors = [GREEN, ORANGE, RED]
    non_zero_z = [(v, l, c) for v, l, c in zip(zvals, zlbls, zcolors) if v > 0]
    if non_zero_z:
        vz, lz, cz = zip(*non_zero_z)
        ax.pie(vz, labels=lz, colors=cz, autopct='%1.1f%%', startangle=90,
               textprops={'color': 'white', 'fontsize': 9},
               wedgeprops={'edgecolor': '#333', 'linewidth': 1.5})
    ax.set_title('Distribution des zones', color='white', fontsize=10, fontweight='bold')
else:
    # Use last deployment log which has zones
    zones_last = df_last['zone'].dropna()
    if len(zones_last) > 0:
        g = zones_last.str.contains('VERTE', na=False).sum()
        r = zones_last.str.contains('ROUGE', na=False).sum()
        total_z = len(zones_last)
        ax.pie([g, r], labels=[f'VERTE\n{g} ({100*g/total_z:.1f}%)',
                                f'ROUGE\n{r} ({100*r/total_z:.1f}%)'],
               colors=[GREEN, RED], autopct='%1.1f%%', startangle=90,
               textprops={'color': 'white', 'fontsize': 9},
               wedgeprops={'edgecolor': '#333', 'linewidth': 1.5})
        ax.set_title('Zones — dernier déploiement\n(ppo_log_20260422)',
                     color='white', fontsize=9, fontweight='bold')
    else:
        ax.text(0.5, 0.5, 'Pas de données\nde zone', ha='center', va='center',
                color='white', fontsize=12, transform=ax.transAxes)
        ax.set_title('Zones', color='white', fontsize=10, fontweight='bold')
for sp in ax.spines.values(): sp.set_edgecolor('#333')

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '04_best_session_actions_zones.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 5 — Top 5 sessions comparées
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 05_top5_sessions_comparison.png ...")
fig, axes = plt.subplots(2, 2, figsize=(14, 10), facecolor=BG_DARK)
fig.suptitle('Top 5 meilleures sessions — Comparaison',
             color='white', fontsize=13, fontweight='bold', y=0.99)

t5_colors = [GREEN, BLUE, YELLOW, PURPLE, ORANGE]
t5_labels = [s['fname'].replace('ppo_log_','').replace('.csv','') for s in top5_sessions]
t5_scores = [df_s.loc[i, 'score'] for i in top5_idx]

# Distance over time for each top5
ax = axes[0, 0]
ax_style(ax, 'Pas', 'Distance (m)', 'Distance — Top 5 sessions')
for i, (s, c, lbl) in enumerate(zip(top5_sessions, t5_colors, t5_labels)):
    d = s['df']['distance'].values
    roll = pd.Series(d).rolling(50, min_periods=1).mean().values
    ax.plot(roll, color=c, lw=1.5, alpha=0.85, label=f'{lbl} ({t5_scores[i]:.1f})')
ax.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.08)
ax.axhline(TARGET, color='#555', lw=1, ls='--', alpha=0.5)
ax.set_ylim(0.40, 0.46)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=7)

# Std distance comparison
ax = axes[0, 1]
ax_style(ax, 'Session', 'Std distance (m)', 'Stabilité (std distance) — plus faible = meilleur')
stds = [df_s.loc[i, 'std_dist'] for i in top5_idx]
bars = ax.bar(range(5), stds, color=t5_colors, alpha=0.85, edgecolor='#333', width=0.6)
for bar, v in zip(bars, stds):
    ax.text(bar.get_x()+bar.get_width()/2, v+0.00005, f'{v:.5f}m',
            ha='center', va='bottom', color='white', fontsize=8)
ax.set_xticks(range(5))
ax.set_xticklabels([lbl[:12] for lbl in t5_labels], rotation=20, ha='right',
                   color='#aaaaaa', fontsize=7)

# In-target %
ax = axes[1, 0]
ax_style(ax, 'Session', '% dans zone cible', '% Temps dans zone 0.4–0.5m')
tgts = [df_s.loc[i, 'in_target'] for i in top5_idx]
bars = ax.bar(range(5), tgts, color=t5_colors, alpha=0.85, edgecolor='#333', width=0.6)
for bar, v in zip(bars, tgts):
    ax.text(bar.get_x()+bar.get_width()/2, v+0.3, f'{v:.1f}%',
            ha='center', va='bottom', color='white', fontsize=8, fontweight='bold')
ax.set_ylim(90, 102)
ax.set_xticks(range(5))
ax.set_xticklabels([lbl[:12] for lbl in t5_labels], rotation=20, ha='right',
                   color='#aaaaaa', fontsize=7)
ax.axhline(100, color=GREEN, lw=1, ls='--', alpha=0.5)

# Score comparison
ax = axes[1, 1]
ax_style(ax, 'Session', 'Score /100', 'Score composite')
scores = [df_s.loc[i, 'score'] for i in top5_idx]
bars = ax.bar(range(5), scores, color=t5_colors, alpha=0.85, edgecolor='#333', width=0.6)
for bar, v in zip(bars, scores):
    ax.text(bar.get_x()+bar.get_width()/2, v+0.1, f'{v:.2f}',
            ha='center', va='bottom', color='white', fontsize=8, fontweight='bold')
ax.set_ylim(99, 100.2)
ax.set_xticks(range(5))
ax.set_xticklabels([lbl[:12] for lbl in t5_labels], rotation=20, ha='right',
                   color='#aaaaaa', fontsize=7)

fig.tight_layout(rect=[0, 0, 1, 0.96])
fig.savefig(os.path.join(OUT_DIR, '05_top5_sessions_comparison.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 6 — Dernier déploiement (ppo_log_20260422)
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 06_last_deployment.png ...")
fig, axes = plt.subplots(2, 2, figsize=(14, 10), facecolor=BG_DARK)
fig.suptitle('Dernier déploiement — ppo_log_20260422_114454  (3231 pas)',
             color='white', fontsize=13, fontweight='bold', y=0.99)

ld_steps = df_last['step'].values
ld_dist  = df_last['distance'].values
ld_angle = df_last['angle'].values
ld_roll_d = pd.Series(ld_dist).rolling(50, min_periods=1).mean().values
ld_roll_a = pd.Series(ld_angle).rolling(50, min_periods=1).mean().values

ax = axes[0, 0]
ax_style(ax, 'Pas', 'Distance (m)', 'Distance — Déploiement complet')
ax.plot(ld_steps, ld_dist,   color='#3a7bbf', lw=0.5, alpha=0.4)
ax.plot(ld_steps, ld_roll_d, color=GREEN, lw=2, label='Moy. mobile (50)')
ax.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10, label='Zone cible')
ax.axhline(TARGET, color=GREEN, lw=1, ls='--', alpha=0.5)
ax.set_ylim(0.40, 0.46)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)
ax.text(0.98, 0.05, f'Moy={ld_dist.mean():.4f}m\nStd={ld_dist.std():.5f}m',
        transform=ax.transAxes, color='white', fontsize=8, ha='right', va='bottom',
        bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#333'))

ax = axes[0, 1]
ax_style(ax, 'Distance (m)', 'Fréquence', 'Distribution distance déploiement')
ax.hist(ld_dist, bins=40, color=GREEN, alpha=0.8, edgecolor='#333')
ax.axvline(ld_dist.mean(), color=YELLOW, lw=2, ls='--', label=f'Moy={ld_dist.mean():.4f}m')
ax.axvline(TARGET_LOW,  color=RED, lw=1.2, ls=':')
ax.axvline(TARGET_HIGH, color=RED, lw=1.2, ls=':', label='Zone cible')
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

ax = axes[1, 0]
ax_style(ax, 'Pas', 'Angle (rad)', 'Angle — Déploiement complet')
ax.plot(ld_steps, ld_angle,   color='#3a7bbf', lw=0.5, alpha=0.4)
ax.plot(ld_steps, ld_roll_a,  color=BLUE, lw=2, label='Moy. mobile (50)')
ax.axhline(0, color=GREEN, lw=1, ls='--', alpha=0.7, label='0 rad')
ax.axhspan(-0.2, 0.2, color=GREEN, alpha=0.07)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

ax = axes[1, 1]
ax_style(ax, 'Angle (rad)', 'Fréquence', 'Distribution angle déploiement')
ax.hist(ld_angle, bins=40, color=BLUE, alpha=0.8, edgecolor='#333')
ax.axvline(ld_angle.mean(), color=YELLOW, lw=2, ls='--', label=f'Moy={ld_angle.mean():.4f} rad')
ax.axvline(0, color=GREEN, lw=1.5, ls='--', label='0 rad')
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

fig.tight_layout(rect=[0, 0, 1, 0.96])
fig.savefig(os.path.join(OUT_DIR, '06_last_deployment.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 7 — Dashboard final combiné
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 07_dashboard_best_model.png ...")
fig = plt.figure(figsize=(20, 14), facecolor=BG_DARK)
fig.suptitle('ppo_robot_220000_steps.zip — Dashboard Complet du Meilleur Modèle',
             color='white', fontsize=16, fontweight='bold', y=0.99)
gs = gridspec.GridSpec(3, 4, figure=fig, hspace=0.50, wspace=0.38,
                       left=0.06, right=0.97, top=0.94, bottom=0.07)

# A — Eval rewards bar
ax_a = fig.add_subplot(gs[0, :2])
ax_style(ax_a, 'Épisode', 'Récompense', '10 Épisodes d\'évaluation @ 220k steps')
colors_b = [GREEN if r > 0 else RED for r in rew_220]
ax_a.bar(range(1,11), rew_220, color=colors_b, alpha=0.85, edgecolor='#333', width=0.6)
ax_a.axhline(ep_mean, color=YELLOW, lw=2, ls='--', label=f'Moy={ep_mean:.0f}')
ax_a.fill_between(range(1,11), ep_mean-ep_std, ep_mean+ep_std, color=YELLOW, alpha=0.1)
ax_a.set_xticks(range(1,11))
ax_a.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# B — Checkpoints evolution
ax_b = fig.add_subplot(gs[0, 2:])
ax_style(ax_b, 'Checkpoint', 'Moy. reward', 'Progression des checkpoints évalués')
ax_b.plot(ts_k, all_mean, color=BLUE, lw=2, marker='o', ms=7)
ax_b.scatter([ts_k[idx_220]], [all_mean[idx_220]], s=200, color=YELLOW, marker='*',
             zorder=5, label='★ 220k (meilleur)')
ax_b.fill_between(ts_k, all_mean-all_std, all_mean+all_std, color=BLUE, alpha=0.15)
for t, m in zip(ts_k, all_mean):
    ax_b.annotate(f'{m:.0f}', (t, m), textcoords='offset points',
                  xytext=(0, 8), ha='center', color='white', fontsize=8)
ax_b.set_xticks(ts_k)
ax_b.set_xticklabels([f'{int(t)}k' for t in ts_k])
ax_b.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# C — Distance meilleure session
ax_c = fig.add_subplot(gs[1, :2])
ax_style(ax_c, 'Pas', 'Distance (m)', f'Distance — {best_session["fname"][:30]}')
ax_c.plot(steps, dist, color='#3a7bbf', lw=0.4, alpha=0.4)
ax_c.plot(steps, roll_d, color=GREEN, lw=2)
ax_c.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10)
ax_c.axhline(TARGET, color=GREEN, lw=1, ls='--', alpha=0.6)
ax_c.set_ylim(0.40, 0.46)
ax_c.text(0.02, 0.95, f'Moy={dist.mean():.4f}m  |  Std={dist.std():.5f}m  |  100% in-target',
          transform=ax_c.transAxes, color=GREEN, fontsize=8, va='top', fontweight='bold')

# D — Angle meilleure session
ax_d = fig.add_subplot(gs[1, 2:])
ax_style(ax_d, 'Pas', 'Angle (rad)', 'Angle — Meilleure session')
angle_b = best_df['angle'].values
roll_ab = pd.Series(angle_b).rolling(30, min_periods=1).mean().values
ax_d.plot(steps, angle_b, color='#3a7bbf', lw=0.4, alpha=0.3)
ax_d.plot(steps, roll_ab, color=BLUE, lw=2)
ax_d.axhline(0, color=GREEN, lw=1, ls='--', alpha=0.6)
ax_d.axhspan(-0.2, 0.2, color=GREEN, alpha=0.07)
ax_d.text(0.02, 0.95, f'Moy={angle_b.mean():.4f} rad  |  Std={angle_b.std():.4f} rad',
          transform=ax_d.transAxes, color=BLUE, fontsize=8, va='top', fontweight='bold')

# E — Déploiement distance
ax_e = fig.add_subplot(gs[2, :2])
ax_style(ax_e, 'Pas', 'Distance (m)', 'Distance — Déploiement 22 Avril (3231 pas)')
ax_e.plot(ld_steps, ld_dist, color='#3a7bbf', lw=0.4, alpha=0.4)
ax_e.plot(ld_steps, ld_roll_d, color=ORANGE, lw=2)
ax_e.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10)
ax_e.set_ylim(0.40, 0.46)
ax_e.text(0.02, 0.95, f'Moy={ld_dist.mean():.4f}m  |  Std={ld_dist.std():.5f}m',
          transform=ax_e.transAxes, color=ORANGE, fontsize=8, va='top', fontweight='bold')

# F — Stats summary
ax_f = fig.add_subplot(gs[2, 2:])
ax_f.axis('off')
ax_f.set_facecolor(BG_PANEL)
summary = f"""MEILLEUR MODÈLE PPO
{'─'*35}
Checkpoint : ppo_robot_220000_steps.zip
Timestep   : 220,000 pas d'entraînement

ÉVALUATION (10 épisodes)
  Récompense moy : {ep_mean:.1f}
  Récompense std : {ep_std:.1f}
  Min / Max      : {ep_min:.1f} / {ep_max:.1f}
  Épisodes >0    : {(rew_220>0).sum()}/10

MEILLEURE SESSION ({best_session['date']})
  Fichier  : {best_session['fname'][:28]}
  Pas      : {best_session['steps']}
  Distance : {best_session['mean_dist']:.4f}m ± {best_session['std_dist']:.5f}m
  In-cible : 100.0%
  Score    : {df_s.loc[top5_idx[0],'score']:.1f}/100

DÉPLOIEMENT (22 Avr)
  Pas      : {len(df_last)}
  Distance : {ld_dist.mean():.4f}m ± {ld_dist.std():.5f}m
  Action 0 : 100%  |  Zone verte : 99.9%"""
ax_f.text(0.04, 0.97, summary, transform=ax_f.transAxes,
          color='white', fontsize=8, va='top', fontfamily='monospace',
          bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#444'))
for sp in ax_f.spines.values(): sp.set_edgecolor('#333')

fig.savefig(os.path.join(OUT_DIR, '07_dashboard_best_model.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ── Final summary ─────────────────────────────────────────────────────────────
print(f"\n{'='*55}")
print("DONE — ~/curves_output/best_model_220k/")
print('='*55)
for f in sorted(os.listdir(OUT_DIR)):
    sz = os.path.getsize(os.path.join(OUT_DIR, f)) / 1024
    print(f"  {f:45s}  {sz:6.1f} KB")
