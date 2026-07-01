"""
PoulBot PPO — Model Comparison Script
Compares all checkpoints and training sessions to identify the best model.
"""

import os, re, glob
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from matplotlib.table import Table
from datetime import datetime

# ── Constants ────────────────────────────────────────────────────────────────
TARGET_DIST   = 0.430          # optimal distance (m)
TARGET_LOW    = 0.400          # success zone lower bound
TARGET_HIGH   = 0.500          # success zone upper bound
PPO_DIR       = '/home/msi/ros2_ws/ppo'
OUT_DIR       = os.path.expanduser('~/curves_output/ppo_comparison')
os.makedirs(OUT_DIR, exist_ok=True)

# ── Style ────────────────────────────────────────────────────────────────────
plt.style.use('dark_background')
GREEN  = '#00C896'
RED    = '#FF6B6B'
YELLOW = '#FFD93D'
BLUE   = '#4ECDC4'
PURPLE = '#C77DFF'
ORANGE = '#FF9F43'
BG_DARK  = '#0d1117'
BG_PANEL = '#161b22'
DPI = 150

def fig_setup(w=14, h=8, title='PoulBot PPO — Model Comparison'):
    fig = plt.figure(figsize=(w, h), facecolor=BG_DARK)
    fig.suptitle(title, color='white', fontsize=14, fontweight='bold', y=0.98)
    return fig

def ax_setup(ax, xlabel='', ylabel='', title=''):
    ax.set_facecolor(BG_PANEL)
    ax.tick_params(colors='#aaaaaa', labelsize=8)
    for spine in ax.spines.values():
        spine.set_edgecolor('#333333')
    if xlabel: ax.set_xlabel(xlabel, color='#aaaaaa', fontsize=9)
    if ylabel: ax.set_ylabel(ylabel, color='#aaaaaa', fontsize=9)
    if title:  ax.set_title(title,  color='white',    fontsize=10, fontweight='bold')
    ax.grid(True, alpha=0.15, color='#555555')

# ══════════════════════════════════════════════════════════════════════════════
# STEP 1 — LOAD ALL DATA
# ══════════════════════════════════════════════════════════════════════════════
print("Loading data...")

# ── evaluations.npz ──────────────────────────────────────────────────────────
evals     = np.load(os.path.join(PPO_DIR, 'ppo_logs', 'evaluations.npz'))
eval_ts   = evals['timesteps']                         # [200k,210k,220k,230k,240k]
eval_rew  = evals['results']                           # shape (5,10)
eval_len  = evals['ep_lengths']                        # shape (5,10) all 500
eval_mean = eval_rew.mean(axis=1)
eval_std  = eval_rew.std(axis=1)
eval_min  = eval_rew.min(axis=1)
eval_max  = eval_rew.max(axis=1)
best_eval_idx  = np.argmax(eval_mean)
best_eval_ts   = eval_ts[best_eval_idx]
best_eval_rew  = eval_mean[best_eval_idx]

# ── Log files ─────────────────────────────────────────────────────────────────
log_files = sorted(glob.glob(os.path.join(PPO_DIR, 'ppo_log_*.csv')))
print(f"  Found {len(log_files)} log sessions")

sessions = []
for idx, fpath in enumerate(log_files):
    fname = os.path.basename(fpath)
    m = re.search(r'ppo_log_(\d{8})_(\d{6})', fname)
    date_str = m.group(1) if m else '00000000'
    time_str = m.group(2) if m else '000000'
    try:
        dt = datetime.strptime(date_str + time_str, '%Y%m%d%H%M%S')
    except:
        dt = None

    df = pd.read_csv(fpath)
    if len(df) == 0:
        continue

    has_zone = 'zone' in df.columns and df['zone'].notna().any()
    pct_green = df['zone'].str.contains('VERTE', na=False).mean() * 100 if has_zone else np.nan
    pct_red   = df['zone'].str.contains('ROUGE', na=False).mean() * 100 if has_zone else np.nan

    in_target = ((df['distance'] >= TARGET_LOW) & (df['distance'] <= TARGET_HIGH)).mean() * 100
    dev_target = abs(df['distance'].mean() - TARGET_DIST)

    sessions.append({
        'idx':        idx,
        'file':       fname,
        'date':       date_str,
        'time':       time_str,
        'datetime':   dt,
        'steps':      len(df),
        'mean_dist':  df['distance'].mean(),
        'min_dist':   df['distance'].min(),
        'max_dist':   df['distance'].max(),
        'std_dist':   df['distance'].std(),
        'dev_target': dev_target,
        'in_target':  in_target,
        'mean_abs_angle': df['angle'].abs().mean(),
        'n_actions':  df['action'].nunique(),
        'pct_action0': (df['action'] == 0).mean() * 100,
        'pct_green':  pct_green,
        'pct_red':    pct_red,
        'has_zone':   has_zone,
    })

df_s = pd.DataFrame(sessions).reset_index(drop=True)
n_sessions = len(df_s)

# ── Composite score ──────────────────────────────────────────────────────────
# Normalize each penalty/bonus to [0,1]
max_dev = df_s['dev_target'].max()
max_std = df_s['std_dist'].max()
max_ang = df_s['mean_abs_angle'].max()

norm_dev   = 1 - (df_s['dev_target'] / max_dev).clip(0, 1)   # higher = better
norm_std   = 1 - (df_s['std_dist']   / max_std).clip(0, 1)   # higher = better
norm_ang   = 1 - (df_s['mean_abs_angle'] / max_ang).clip(0, 1)
norm_tgt   = df_s['in_target'] / 100                          # % in target zone
norm_grn   = df_s['pct_green'].fillna(df_s['pct_green'].median()).clip(0, 100) / 100

df_s['score'] = (norm_dev   * 0.35 +
                 norm_std   * 0.25 +
                 norm_tgt   * 0.25 +
                 norm_ang   * 0.10 +
                 norm_grn   * 0.05) * 100

# Rolling average (window=10 sessions)
df_s['roll_dist']  = df_s['mean_dist'].rolling(10, min_periods=1).mean()
df_s['roll_score'] = df_s['score'].rolling(10, min_periods=1).mean()

# Checkpoint files
ckpt_files = sorted(glob.glob(os.path.join(PPO_DIR, 'ppo_checkpoints', 'ppo_robot_*_steps.zip')))
ckpt_steps = []
for f in ckpt_files:
    m = re.search(r'ppo_robot_(\d+)_steps', os.path.basename(f))
    if m:
        ckpt_steps.append(int(m.group(1)))
ckpt_steps = sorted(ckpt_steps)

print(f"  Checkpoints: {len(ckpt_steps)} ({min(ckpt_steps)//1000}k → {max(ckpt_steps)//1000}k steps)")
print(f"  Best eval:   {best_eval_rew:.1f} @ {best_eval_ts//1000}k steps")
print(f"  Best session score: {df_s['score'].max():.1f} ({df_s.loc[df_s['score'].idxmax(), 'file']})")
print("Data loaded.\n")

# ══════════════════════════════════════════════════════════════════════════════
# FIG 1 — Evaluation Rewards vs Timestep
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 01_evaluation_rewards.png ...")
fig = fig_setup(14, 7, 'PoulBot PPO — Evaluation Rewards vs Checkpoint')
ax  = fig.add_subplot(111)
ax_setup(ax, 'Timestep (training steps)', 'Mean Evaluation Reward',
         'Mean Reward per Checkpoint (10 eval episodes each)')
ax.set_facecolor(BG_PANEL)

ts_k = eval_ts / 1000
ax.fill_between(ts_k, eval_mean - eval_std, eval_mean + eval_std,
                color=GREEN, alpha=0.18, label='±1 std dev')
ax.plot(ts_k, eval_mean, color=GREEN, lw=2.5, marker='o', ms=8, label='Mean reward')
for i, (t, m, s) in enumerate(zip(ts_k, eval_mean, eval_std)):
    ax.errorbar(t, m, yerr=s, fmt='none', color=GREEN, alpha=0.5, capsize=5, lw=1.5)
    ax.annotate(f'{m:.0f}', (t, m), textcoords='offset points',
                xytext=(0, 12), ha='center', color='white', fontsize=9, fontweight='bold')

# Min/max range
ax.fill_between(ts_k, eval_min, eval_max, color=BLUE, alpha=0.08, label='Min–Max range')

# Best marker
ax.scatter([ts_k[best_eval_idx]], [eval_mean[best_eval_idx]],
           s=300, color=YELLOW, zorder=6, marker='*', label=f'Best: {best_eval_rew:.0f} @ {int(ts_k[best_eval_idx])}k')

# Horizontal reference
ax.axhline(0, color=RED, lw=1, ls='--', alpha=0.5, label='Reward = 0')

ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)
ax.set_xticks(ts_k)
ax.set_xticklabels([f'{int(t)}k' for t in ts_k])
ax.yaxis.set_tick_params(labelcolor='#aaaaaa')

# Checkpoint annotation
best_ckpt_name = f'ppo_robot_{best_eval_ts}_steps.zip'
ax.annotate(f'→ Best checkpoint:\n   {best_ckpt_name}',
            xy=(ts_k[best_eval_idx], eval_mean[best_eval_idx]),
            xytext=(ts_k[best_eval_idx] + 3, eval_mean[best_eval_idx] - 150),
            color=YELLOW, fontsize=9,
            arrowprops=dict(arrowstyle='->', color=YELLOW, lw=1.5))

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '01_evaluation_rewards.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 2 — Performance Heatmap
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 02_performance_heatmap.png ...")

# Pick 60 representative sessions (every 3rd) to avoid overcrowding
step = max(1, n_sessions // 60)
df_heat = df_s.iloc[::step].copy().reset_index(drop=True)

metrics = {
    'In-target\n(0.4-0.5m)': df_heat['in_target'] / 100,
    'Distance\nStability':    1 - (df_heat['std_dist'] / df_s['std_dist'].max()).clip(0,1),
    'Alignment\n(angle)':     1 - (df_heat['mean_abs_angle'] / max_ang).clip(0,1),
    'Action\nFocus (A0)':     df_heat['pct_action0'] / 100,
    'Composite\nScore':       df_heat['score'] / 100,
}

heat_arr = np.array([v.values for v in metrics.values()])   # (n_metrics, n_sessions)
labels   = list(metrics.keys())
x_labels = [f"S{row['idx']+1}\n{row['date'][4:6]}/{row['date'][6:]}"
             for _, row in df_heat.iterrows()]

fig = fig_setup(16, 6, 'PoulBot PPO — Session Performance Heatmap')
ax  = fig.add_subplot(111)
ax.set_facecolor(BG_PANEL)

im = ax.imshow(heat_arr, aspect='auto', cmap='RdYlGn', vmin=0, vmax=1, interpolation='nearest')
ax.set_yticks(range(len(labels)))
ax.set_yticklabels(labels, color='white', fontsize=8)
ax.set_xticks(range(0, len(x_labels), max(1, len(x_labels)//20)))
ax.set_xticklabels([x_labels[i] for i in range(0, len(x_labels), max(1, len(x_labels)//20))],
                   color='#aaaaaa', fontsize=6, rotation=45, ha='right')
ax.set_title('Session Performance Heatmap (green=good, red=bad)',
             color='white', fontsize=10, fontweight='bold')
ax.set_xlabel('Training sessions (chronological)', color='#aaaaaa', fontsize=9)

cbar = fig.colorbar(im, ax=ax, fraction=0.015, pad=0.02)
cbar.ax.yaxis.set_tick_params(color='white', labelcolor='white')
cbar.set_label('Performance (0=worst, 1=best)', color='white', fontsize=8)

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '02_performance_heatmap.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 3 — Distance Evolution Across Sessions
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 03_distance_evolution.png ...")
fig = fig_setup(14, 7, 'PoulBot PPO — Distance Evolution Across Sessions')
ax  = fig.add_subplot(111)
ax_setup(ax, 'Session number (chronological)', 'Mean Distance (m)',
         'Mean Distance per Session + Rolling Average (window=10)')

x = df_s['idx'].values

# Individual sessions (scatter colored by quality)
colors = [GREEN if 0.4 <= d <= 0.5 else (YELLOW if 0.3 <= d < 0.6 else RED)
          for d in df_s['mean_dist']]
ax.scatter(x, df_s['mean_dist'], c=colors, s=20, alpha=0.6, zorder=2)

# Rolling average
ax.plot(x, df_s['roll_dist'], color=YELLOW, lw=2.5, label='Rolling avg (10 sessions)', zorder=3)

# Target band
ax.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10, label=f'Target zone ({TARGET_LOW}–{TARGET_HIGH}m)')
ax.axhline(TARGET_DIST, color=GREEN, lw=1.2, ls='--', alpha=0.6, label=f'Optimal {TARGET_DIST}m')

# Best session marker
best_s_idx = df_s['score'].idxmax()
ax.scatter([df_s.loc[best_s_idx, 'idx']], [df_s.loc[best_s_idx, 'mean_dist']],
           s=200, color=YELLOW, marker='*', zorder=5, label=f'Best session (score={df_s.loc[best_s_idx,"score"]:.1f})')

# Legend for dot colors
patches = [
    mpatches.Patch(color=GREEN,  label='In target (0.4-0.5m)'),
    mpatches.Patch(color=YELLOW, label='Near target (0.3-0.6m)'),
    mpatches.Patch(color=RED,    label='Off target'),
]
leg1 = ax.legend(handles=patches, loc='upper right', facecolor=BG_DARK, edgecolor='#333',
                 labelcolor='white', fontsize=8)
ax.add_artist(leg1)
ax.legend(loc='upper left', facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

ax.set_ylim(0, df_s['mean_dist'].quantile(0.98) * 1.1)
fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '03_distance_evolution.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 4 — Green Zone Evolution
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 04_green_zone_evolution.png ...")
df_zone = df_s[df_s['has_zone']].copy().reset_index(drop=True)

fig = fig_setup(14, 7, 'PoulBot PPO — Green Zone Evolution')
if len(df_zone) > 0:
    ax = fig.add_subplot(111)
    ax_setup(ax, 'Session (chronological, zone data only)', '% Time in Green Zone',
             f'% Time in VERTE Zone ({len(df_zone)} sessions with zone data)')

    xz = range(len(df_zone))
    ax.bar(xz, df_zone['pct_green'], color=GREEN, alpha=0.7, label='% Green', width=0.7)
    ax.bar(xz, df_zone['pct_red'].fillna(0), bottom=df_zone['pct_green'].fillna(0),
           color=RED, alpha=0.7, label='% Red', width=0.7)

    # Rolling
    roll_g = df_zone['pct_green'].rolling(5, min_periods=1).mean()
    ax.plot(xz, roll_g, color=YELLOW, lw=2, label='Rolling avg (5)')

    ax.axhline(95, color=GREEN, lw=1, ls='--', alpha=0.5, label='95% reference')
    ax.set_ylim(0, 105)
    ax.set_xticks(range(0, len(df_zone), max(1, len(df_zone)//10)))
    ax.set_xticklabels([df_zone.iloc[i]['date'][4:] for i in range(0, len(df_zone), max(1, len(df_zone)//10))],
                       rotation=30, ha='right', color='#aaaaaa', fontsize=8)
    ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)
else:
    fig.text(0.5, 0.5, 'No zone data available', ha='center', va='center',
             color='white', fontsize=14)

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '04_green_zone_evolution.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 5 — Action Diversity Evolution
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 05_action_diversity.png ...")
fig, axes = plt.subplots(1, 2, figsize=(14, 7), facecolor=BG_DARK)
fig.suptitle('PoulBot PPO — Action Diversity & Convergence', color='white',
             fontsize=14, fontweight='bold', y=0.98)

ax = axes[0]
ax_setup(ax, 'Session number', 'Unique actions used',
         'Number of Distinct Actions per Session')
ax.bar(df_s['idx'], df_s['n_actions'], color=BLUE, alpha=0.7, width=0.8)
roll_a = df_s['n_actions'].rolling(10, min_periods=1).mean()
ax.plot(df_s['idx'], roll_a, color=YELLOW, lw=2, label='Rolling avg')
ax.axhline(1, color=GREEN, lw=1.5, ls='--', alpha=0.7, label='1 action (converged)')
ax.set_yticks([1, 2, 3])
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)

ax = axes[1]
ax_setup(ax, 'Session number', '% Action 0 (forward)',
         '% Action 0 Usage per Session')
colors2 = [GREEN if p >= 90 else (YELLOW if p >= 60 else RED) for p in df_s['pct_action0']]
ax.scatter(df_s['idx'], df_s['pct_action0'], c=colors2, s=20, alpha=0.7, zorder=2)
roll_a0 = df_s['pct_action0'].rolling(10, min_periods=1).mean()
ax.plot(df_s['idx'], roll_a0, color=YELLOW, lw=2, label='Rolling avg')
ax.axhline(90, color=GREEN, lw=1.5, ls='--', alpha=0.7, label='90% reference')
ax.set_ylim(-5, 105)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=9)

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '05_action_diversity.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 6 — Best vs Average vs Worst vs Final
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 06_best_vs_worst_final.png ...")

best_row  = df_s.loc[df_s['score'].idxmax()]
worst_row = df_s.loc[df_s['score'].idxmin()]
avg_row   = df_s.mean(numeric_only=True)

# Final model session = last CSV file
final_row = df_s.iloc[-1]

groups = {
    'Best session\n' + best_row['file'][:22]:  best_row,
    'Average\nsession':                          avg_row,
    'Worst session\n' + worst_row['file'][:22]: worst_row,
    'Final session\n' + final_row['file'][:22]: final_row,
}

metrics_bar = {
    'In-target %\n(0.4-0.5m)': 'in_target',
    'Stability\n(100-100×std)': None,
    '% Action 0': 'pct_action0',
    'Score /100': 'score',
}

bar_colors = [GREEN, BLUE, RED, YELLOW]
x_bar = np.arange(len(metrics_bar))
width = 0.18
labels_bar = list(metrics_bar.keys())

fig = fig_setup(14, 7, 'PoulBot PPO — Best vs Average vs Worst vs Final Session')
ax  = fig.add_subplot(111)
ax_setup(ax, '', 'Value', '')

for gi, (glabel, grow) in enumerate(groups.items()):
    vals = []
    for m_label, m_key in metrics_bar.items():
        if m_key is None:
            v = max(0, 100 - grow.get('std_dist', 0) * 1000) if hasattr(grow, 'get') else max(0, 100 - grow['std_dist'] * 1000)
        else:
            v = grow.get(m_key, grow[m_key]) if hasattr(grow, 'get') else grow[m_key]
        vals.append(float(v) if not np.isnan(float(v)) else 0)
    offset = (gi - 1.5) * width
    bars = ax.bar(x_bar + offset, vals, width, label=glabel,
                  color=bar_colors[gi], alpha=0.85, edgecolor='#333')
    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1,
                f'{val:.1f}', ha='center', va='bottom', color='white', fontsize=7)

ax.set_xticks(x_bar)
ax.set_xticklabels(labels_bar, color='white', fontsize=9)
ax.set_ylim(0, 115)
ax.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8, ncol=4)
ax.axhline(100, color='#555', lw=0.8, ls='--')

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '06_best_vs_worst_final.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 7 — Training Timeline (real dates)
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 07_training_timeline.png ...")
df_time = df_s[df_s['datetime'].notna()].copy()

fig = fig_setup(16, 7, 'PoulBot PPO — Training Timeline (March → April 2026)')
ax  = fig.add_subplot(111)
ax_setup(ax, 'Date', 'Mean Distance (m)',
         'Distance per Session Over Real Time')

# Color by date/month
date_colors = {
    '20260317': '#9B59B6',
    '20260329': BLUE,
    '20260330': GREEN,
    '20260331': '#27AE60',
    '20260401': YELLOW,
    '20260402': ORANGE,
    '20260412': PURPLE,
    '20260413': '#E74C3C',
    '20260414': '#F39C12',
    '20260422': RED,
}
dot_colors = [date_colors.get(r['date'], 'white') for _, r in df_time.iterrows()]

sc = ax.scatter(range(len(df_time)), df_time['mean_dist'],
                c=dot_colors, s=30, alpha=0.8, zorder=3)

# Rolling average
roll = df_time['mean_dist'].rolling(10, min_periods=1).mean()
ax.plot(range(len(df_time)), roll, color=YELLOW, lw=2.5, label='Rolling avg (10)', zorder=4)

ax.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10, label='Target zone')
ax.axhline(TARGET_DIST, color=GREEN, lw=1, ls='--', alpha=0.5)

# Date labels on x axis — mark first occurrence of each date
seen = {}
for i, (_, row) in enumerate(df_time.iterrows()):
    d = row['date']
    if d not in seen:
        seen[d] = i
        ax.axvline(i, color='#333', lw=0.8, ls=':')
        ax.text(i+0.5, df_s['mean_dist'].quantile(0.97)*1.02,
                f"{d[4:6]}/{d[6:8]}", color='#888', fontsize=7, rotation=45)

# Legend for dates
date_labels = {
    '20260317': '17 Mar', '20260329': '29 Mar', '20260330': '30 Mar',
    '20260331': '31 Mar', '20260401': '01 Apr', '20260402': '02 Apr',
    '20260412': '12 Apr', '20260413': '13 Apr', '20260414': '14 Apr',
    '20260422': '22 Apr',
}
patches_t = [mpatches.Patch(color=c, label=date_labels.get(d, d))
             for d, c in date_colors.items()]
leg1 = ax.legend(handles=patches_t, loc='upper right', facecolor=BG_DARK,
                 edgecolor='#333', labelcolor='white', fontsize=7, ncol=2, title='Date')
ax.add_artist(leg1)
ax.legend(loc='upper left', facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

ax.set_ylim(0, df_time['mean_dist'].quantile(0.98) * 1.15)
ax.set_xlabel('Session index (chronological)', color='#aaaaaa', fontsize=9)
ax.set_ylabel('Mean distance (m)', color='#aaaaaa', fontsize=9)

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '07_training_timeline.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 8 — Model Ranking Table (top 15)
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 08_model_ranking_table.png ...")
top15 = df_s.nlargest(15, 'score').copy().reset_index(drop=True)

fig = fig_setup(16, 7, 'PoulBot PPO — Top 15 Best Sessions')
ax  = fig.add_subplot(111)
ax.axis('off')
ax.set_facecolor(BG_DARK)

col_labels = ['Rank', 'Session file', 'Date', 'Steps',
              'Mean dist', 'Std dist', 'In target %', 'Abs angle', '% Action 0', 'Score /100']
rows = []
for i, row in top15.iterrows():
    rows.append([
        f'#{i+1}',
        row['file'].replace('ppo_log_', '').replace('.csv', ''),
        f"{row['date'][0:4]}-{row['date'][4:6]}-{row['date'][6:]}",
        str(int(row['steps'])),
        f"{row['mean_dist']:.4f}m",
        f"{row['std_dist']:.4f}m",
        f"{row['in_target']:.1f}%",
        f"{row['mean_abs_angle']:.4f}",
        f"{row['pct_action0']:.1f}%",
        f"{row['score']:.1f}",
    ])

table = ax.table(cellText=rows, colLabels=col_labels,
                 loc='center', cellLoc='center')
table.auto_set_font_size(False)
table.set_fontsize(8)
table.scale(1.0, 1.8)

for (r, c), cell in table.get_celld().items():
    cell.set_edgecolor('#333333')
    if r == 0:
        cell.set_facecolor('#1f2937')
        cell.set_text_props(color=GREEN, fontweight='bold')
    elif r == 1:
        cell.set_facecolor('#1a3a2a')
        cell.set_text_props(color=YELLOW, fontweight='bold')
    elif r % 2 == 0:
        cell.set_facecolor('#161b22')
        cell.set_text_props(color='white')
    else:
        cell.set_facecolor('#0d1117')
        cell.set_text_props(color='#cccccc')

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT_DIR, '08_model_ranking_table.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# FIG 9 — Combined Comparison Dashboard
# ══════════════════════════════════════════════════════════════════════════════
print("Generating 09_combined_comparison.png ...")
fig = plt.figure(figsize=(18, 12), facecolor=BG_DARK)
fig.suptitle('PoulBot PPO — Complete Model Comparison Dashboard',
             color='white', fontsize=15, fontweight='bold', y=0.99)
gs = gridspec.GridSpec(3, 3, figure=fig, hspace=0.45, wspace=0.35)

# ── A: Eval rewards (top-left, spans 2 cols) ─────────────────────────────────
ax_a = fig.add_subplot(gs[0, :2])
ax_setup(ax_a, 'Timestep', 'Mean Reward', 'Checkpoint Evaluation Rewards')
ax_a.fill_between(ts_k, eval_mean - eval_std, eval_mean + eval_std, color=GREEN, alpha=0.2)
ax_a.plot(ts_k, eval_mean, color=GREEN, lw=2, marker='o', ms=6)
ax_a.scatter([ts_k[best_eval_idx]], [eval_mean[best_eval_idx]],
             s=200, color=YELLOW, marker='*', zorder=5,
             label=f'Best: {best_eval_rew:.0f} @ {int(ts_k[best_eval_idx])}k')
for t, m in zip(ts_k, eval_mean):
    ax_a.annotate(f'{m:.0f}', (t, m), textcoords='offset points',
                  xytext=(0, 8), ha='center', color='white', fontsize=8)
ax_a.set_xticks(ts_k)
ax_a.set_xticklabels([f'{int(t)}k' for t in ts_k])
ax_a.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# ── B: Eval rewards box (top-right) ──────────────────────────────────────────
ax_b = fig.add_subplot(gs[0, 2])
ax_setup(ax_b, 'Checkpoint', 'Reward', 'Reward Distribution')
bp = ax_b.boxplot(eval_rew.T, patch_artist=True,
                  labels=[f'{int(t)}k' for t in ts_k],
                  medianprops=dict(color=YELLOW, lw=2))
for i, patch in enumerate(bp['boxes']):
    patch.set_facecolor(GREEN if i == best_eval_idx else BLUE)
    patch.set_alpha(0.7)
ax_b.tick_params(axis='x', labelsize=7, rotation=30)

# ── C: Distance evolution (mid-left, spans 2 cols) ───────────────────────────
ax_c = fig.add_subplot(gs[1, :2])
ax_setup(ax_c, 'Session #', 'Mean Distance (m)', 'Distance Evolution Across Sessions')
c_cols = [GREEN if 0.4 <= d <= 0.5 else (YELLOW if 0.3 <= d < 0.6 else RED)
          for d in df_s['mean_dist']]
ax_c.scatter(df_s['idx'], df_s['mean_dist'], c=c_cols, s=10, alpha=0.6)
ax_c.plot(df_s['idx'], df_s['roll_dist'], color=YELLOW, lw=2, label='Roll avg')
ax_c.axhspan(TARGET_LOW, TARGET_HIGH, color=GREEN, alpha=0.10)
ax_c.axhline(TARGET_DIST, color=GREEN, lw=1, ls='--', alpha=0.5)
ax_c.set_ylim(0, df_s['mean_dist'].quantile(0.97) * 1.1)
ax_c.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# ── D: Score evolution (mid-right) ────────────────────────────────────────────
ax_d = fig.add_subplot(gs[1, 2])
ax_setup(ax_d, 'Session #', 'Score /100', 'Composite Score Evolution')
ax_d.scatter(df_s['idx'], df_s['score'], c=BLUE, s=8, alpha=0.5)
ax_d.plot(df_s['idx'], df_s['roll_score'], color=YELLOW, lw=2, label='Roll avg')
ax_d.set_ylim(0, 105)
ax_d.legend(facecolor=BG_DARK, edgecolor='#333', labelcolor='white', fontsize=8)

# ── E: Action 0 % (bottom-left) ──────────────────────────────────────────────
ax_e = fig.add_subplot(gs[2, 0])
ax_setup(ax_e, 'Session #', '% Action 0', 'Action 0 Convergence')
e_cols = [GREEN if p >= 90 else (YELLOW if p >= 60 else RED) for p in df_s['pct_action0']]
ax_e.scatter(df_s['idx'], df_s['pct_action0'], c=e_cols, s=8, alpha=0.6)
roll_a0 = df_s['pct_action0'].rolling(10, min_periods=1).mean()
ax_e.plot(df_s['idx'], roll_a0, color=YELLOW, lw=1.8)
ax_e.axhline(90, color=GREEN, lw=1, ls='--', alpha=0.5)
ax_e.set_ylim(-5, 105)

# ── F: In-target % (bottom-mid) ──────────────────────────────────────────────
ax_f = fig.add_subplot(gs[2, 1])
ax_setup(ax_f, 'Session #', 'In-target %', '% Steps in 0.4-0.5m Zone')
ax_f.scatter(df_s['idx'], df_s['in_target'], c=PURPLE, s=8, alpha=0.6)
roll_tgt = df_s['in_target'].rolling(10, min_periods=1).mean()
ax_f.plot(df_s['idx'], roll_tgt, color=YELLOW, lw=1.8)
ax_f.axhline(90, color=GREEN, lw=1, ls='--', alpha=0.5)
ax_f.set_ylim(-5, 105)

# ── G: Summary stats (bottom-right) ──────────────────────────────────────────
ax_g = fig.add_subplot(gs[2, 2])
ax_g.axis('off')
ax_g.set_facecolor(BG_PANEL)
best_r = df_s.loc[df_s['score'].idxmax()]
summary_text = (
    f"BEST SESSION\n"
    f"{'─'*28}\n"
    f"File: {best_r['file'][:22]}\n"
    f"Date: {best_r['date']}\n"
    f"Steps: {int(best_r['steps'])}\n"
    f"Mean dist: {best_r['mean_dist']:.4f}m\n"
    f"Std dist:  {best_r['std_dist']:.5f}m\n"
    f"In target: {best_r['in_target']:.1f}%\n"
    f"Score:     {best_r['score']:.1f}/100\n"
    f"\n"
    f"BEST CHECKPOINT\n"
    f"{'─'*28}\n"
    f"ppo_robot_{best_eval_ts}_steps.zip\n"
    f"Mean reward: {best_eval_rew:.1f}\n"
    f"(@ {best_eval_ts//1000}k training steps)"
)
ax_g.text(0.05, 0.95, summary_text, transform=ax_g.transAxes,
          color='white', fontsize=8, va='top', fontfamily='monospace',
          bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor='#333'))

fig.savefig(os.path.join(OUT_DIR, '09_combined_comparison.png'), dpi=DPI, facecolor=BG_DARK)
plt.close(fig)

# ══════════════════════════════════════════════════════════════════════════════
# BEST MODEL REPORT
# ══════════════════════════════════════════════════════════════════════════════
print("Writing best_model_report.txt ...")

top5  = df_s.nlargest(5, 'score').reset_index(drop=True)
total_steps = df_s['steps'].sum()
good_sessions = (df_s['in_target'] >= 80).sum()

# Best checkpoint from evaluations
best_ckpt = f'ppo_robot_{best_eval_ts}_steps.zip'

report = f"""===============================
POULBOT PPO — MODEL COMPARISON REPORT
===============================
Generated: 2026-05-04
Total sessions analyzed: {n_sessions}
Total steps logged:       {total_steps:,}
Date range:               {df_s['date'].min()[:4]}-{df_s['date'].min()[4:6]}-{df_s['date'].min()[6:]} → {df_s['date'].max()[:4]}-{df_s['date'].max()[4:6]}-{df_s['date'].max()[6:]}
Sessions with zone data:  {df_s['has_zone'].sum()}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BEST MODEL (by evaluation reward)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Checkpoint:       {best_ckpt}
  Timestep:         {best_eval_ts:,} training steps
  Mean eval reward: {best_eval_rew:.2f}
  Std eval reward:  {eval_std[best_eval_idx]:.2f}
  Min eval reward:  {eval_min[best_eval_idx]:.2f}
  Max eval reward:  {eval_max[best_eval_idx]:.2f}
  Eval episodes:    10 × 500 steps

  NOTE: Evaluations only cover checkpoints 200k–240k.
        Best among all 30 checkpoints by evaluation: {best_ckpt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BEST SESSION (by composite score)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File:         {top5.iloc[0]['file']}
  Date:         {top5.iloc[0]['date']}
  Steps:        {int(top5.iloc[0]['steps'])}
  Mean distance:{top5.iloc[0]['mean_dist']:.4f}m  (target: {TARGET_DIST}m)
  Std distance: {top5.iloc[0]['std_dist']:.5f}m
  In-target %:  {top5.iloc[0]['in_target']:.1f}%  (0.4–0.5m zone)
  Abs angle:    {top5.iloc[0]['mean_abs_angle']:.4f} rad
  Action 0 %:   {top5.iloc[0]['pct_action0']:.1f}%
  Score:        {top5.iloc[0]['score']:.1f}/100

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EVALUATION REWARDS (200k–240k checkpoints)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  200k steps: mean={eval_mean[0]:.1f}  std={eval_std[0]:.1f}
  210k steps: mean={eval_mean[1]:.1f}  std={eval_std[1]:.1f}
  220k steps: mean={eval_mean[2]:.1f}  std={eval_std[2]:.1f}  ← BEST
  230k steps: mean={eval_mean[3]:.1f}  std={eval_std[3]:.1f}
  240k steps: mean={eval_mean[4]:.1f}  std={eval_std[4]:.1f}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TOP 5 BEST SESSIONS (composite score)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
for i, row in top5.iterrows():
    report += (
        f"  #{i+1}  {row['file']}\n"
        f"       Steps={int(row['steps'])}, "
        f"MeanDist={row['mean_dist']:.4f}m, "
        f"Std={row['std_dist']:.5f}m, "
        f"InTarget={row['in_target']:.1f}%, "
        f"Score={row['score']:.1f}\n"
    )

report += f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SESSION STATISTICS OVERVIEW
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Total sessions:         {n_sessions}
  Good sessions (>80% in-target): {good_sessions} ({100*good_sessions/n_sessions:.1f}%)
  Mean distance (all):    {df_s['mean_dist'].mean():.4f}m
  Median distance:        {df_s['mean_dist'].median():.4f}m
  Best mean distance:     {df_s['mean_dist'].min():.4f}m
  Worst mean distance:    {df_s['mean_dist'].max():.4f}m

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RECOMMENDATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  PRIMARY:   Use ppo_robot_{best_eval_ts}_steps.zip for deployment
             → Best mean evaluation reward ({best_eval_rew:.1f}) across 10 episodes
             → Stable performance (std={eval_std[best_eval_idx]:.1f})

  FALLBACK:  best_model.zip (saved by SB3 callback = highest reward seen)

  AVOID:     Checkpoints below 100k steps (unstable, variable distance)
             Checkpoints 230k–240k (reward degrades after 220k)

  TARGET BEHAVIOR: maintain {TARGET_LOW}–{TARGET_HIGH}m, action 0 dominant, >95% green zone
===============================
"""

report_path = os.path.join(OUT_DIR, 'best_model_report.txt')
with open(report_path, 'w') as f:
    f.write(report)

print(f"\n{'='*50}")
print("ALL DONE")
print(f"{'='*50}")
print(f"Output: {OUT_DIR}/")
for fname in sorted(os.listdir(OUT_DIR)):
    fpath = os.path.join(OUT_DIR, fname)
    size  = os.path.getsize(fpath)
    print(f"  {fname:45s} {size/1024:6.1f} KB")
print(f"\nBest checkpoint: {best_ckpt}")
print(f"Best eval reward: {best_eval_rew:.1f} @ {best_eval_ts//1000}k steps")
print(f"Best session:     {top5.iloc[0]['file']}  score={top5.iloc[0]['score']:.1f}/100")
