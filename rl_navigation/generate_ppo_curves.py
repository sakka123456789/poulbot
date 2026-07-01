"""
PoulBot PPO Training Curves Generator
Model: PPO — Autonomous Robot Navigation in Poultry Farm
Data:  data_semi_final.csv  (21 episodes, 5711 steps)
       ppo_log_*.csv        (186 episode logs)
       evaluations.npz      (5 eval checkpoints: 200k–240k steps)
       ppo_checkpoints/     (30 checkpoints: 10k–300k steps)
"""

import os, glob, re, shutil
from datetime import datetime
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.gridspec import GridSpec

# ── Paths ─────────────────────────────────────────────────────────────────────
HOME    = os.path.expanduser("~")
PPO_DIR = os.path.join(HOME, "ros2_ws/ppo")
OUT     = os.path.join(HOME, "curves_output/ppo")
DATE    = datetime.now().strftime("%Y-%m-%d")
os.makedirs(OUT, exist_ok=True)

# ── Style ─────────────────────────────────────────────────────────────────────
plt.style.use('dark_background')
C_GREEN  = "#00C896"
C_RED    = "#FF6B6B"
C_YELLOW = "#FFD93D"
C_CYAN   = "#4ECDC4"
C_PURPLE = "#A29BFE"
C_ORANGE = "#FD9644"
GRID_KW  = dict(alpha=0.3, linestyle='--', color='#888888')
BG_DARK  = '#0d1117'
BG_PANEL = '#161b22'
BORDER   = '#30363d'
MODEL_NAME = "PoulBot PPO — Robot Navigation"


def styled_ax(ax):
    ax.set_facecolor(BG_PANEL)
    ax.tick_params(colors='white')
    for spine in ax.spines.values():
        spine.set_edgecolor(BORDER)
    return ax


def savefig(fig, path, dpi=150):
    fig.savefig(path, dpi=dpi, bbox_inches='tight', facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  ✓ {os.path.basename(path)}")


def rolling(series, w):
    return series.rolling(window=w, min_periods=1).mean()


# ══════════════════════════════════════════════════════════════════════════════
#  LOAD ALL DATA
# ══════════════════════════════════════════════════════════════════════════════
print("Loading data...")

# ── Main training dataset ─────────────────────────────────────────────────────
df = pd.read_csv(os.path.join(PPO_DIR, "data_semi_final.csv"))
df.columns = df.columns.str.strip()

# Per-episode aggregation
ep = df.groupby('episode_id').agg(
    total_reward  = ('reward',       'sum'),
    mean_reward   = ('reward',       'mean'),
    steps         = ('step_id',      'count'),
    min_distance  = ('distance',     'min'),
    mean_distance = ('distance',     'mean'),
    final_distance= ('next_distance','last'),
    done          = ('done',         'max'),
    mean_abs_angle= ('angle',        lambda x: x.abs().mean()),
    reward_std    = ('reward',       'std'),
).reset_index()

# Fix sentinel final_distance (-1.0 = episode terminated abnormally)
ep['final_distance_clean'] = ep['final_distance'].apply(lambda x: x if x > 0 else np.nan)

# Success: min_distance < 0.15 m
ep['success'] = (ep['min_distance'] < 0.15).astype(int)

# Rolling window (21 episodes only → w=5)
W = 5
ep['reward_roll']   = rolling(ep['total_reward'],  W)
ep['length_roll']   = rolling(ep['steps'],         W)
ep['distance_roll'] = rolling(ep['mean_distance'], W)
ep['success_roll']  = rolling(ep['success'],       W)

# ── Evaluations ───────────────────────────────────────────────────────────────
evals = np.load(os.path.join(PPO_DIR, "ppo_logs/evaluations.npz"))
eval_timesteps = evals['timesteps']          # [200k,210k,220k,230k,240k]
eval_results   = evals['results']            # (5, 10) — 10 episodes per eval
eval_lengths   = evals['ep_lengths']         # (5, 10)
eval_mean      = eval_results.mean(axis=1)
eval_std       = eval_results.std(axis=1)
eval_len_mean  = eval_lengths.mean(axis=1)

# ── PPO log files (combined) ──────────────────────────────────────────────────
logs = sorted(glob.glob(os.path.join(PPO_DIR, "ppo_log_*.csv")))
log_dfs = []
for i, l in enumerate(logs):
    tmp = pd.read_csv(l)
    tmp['log_index'] = i
    log_dfs.append(tmp)
all_logs = pd.concat(log_dfs, ignore_index=True)
all_logs.columns = all_logs.columns.str.strip()

# Per-log stats for progression analysis
log_stats = all_logs.groupby('log_index').agg(
    steps        = ('step',     'count'),
    min_dist     = ('distance', 'min'),
    mean_dist    = ('distance', 'mean'),
    mean_abs_ang = ('angle',    lambda x: x.abs().mean()),
).reset_index()
log_stats['min_dist_roll']  = rolling(log_stats['min_dist'],     15)
log_stats['mean_dist_roll'] = rolling(log_stats['mean_dist'],    15)
log_stats['angle_roll']     = rolling(log_stats['mean_abs_ang'], 15)

# Zone data (only in latest 42 logs that have the column)
zone_logs = all_logs.dropna(subset=['zone']) if 'zone' in all_logs.columns else pd.DataFrame()
if not zone_logs.empty:
    zone_logs = zone_logs.copy()
    zone_logs['zone_clean'] = zone_logs['zone'].apply(
        lambda z: 'GREEN'  if 'VERTE'   in str(z) else
                  'ORANGE' if 'ORANGE'  in str(z) else
                  'RED'    if 'ROUGE'   in str(z) else 'OTHER'
    )
    zone_counts = zone_logs['zone_clean'].value_counts()

# Checkpoints
ckpt_files = sorted(glob.glob(os.path.join(PPO_DIR, "ppo_checkpoints/ppo_robot_*_steps.zip")))
ckpt_steps = sorted([int(re.search(r'(\d+)_steps', os.path.basename(c)).group(1))
                     for c in ckpt_files])

print(f"  Episodes: {len(ep)}")
print(f"  Total steps (main): {len(df)}")
print(f"  Log files: {len(logs)}, combined rows: {len(all_logs)}")
print(f"  Eval checkpoints: {len(eval_timesteps)}")
print(f"  Model checkpoints: {len(ckpt_steps)}, max: {max(ckpt_steps):,}")
print()

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 1 — Episode Rewards
# ══════════════════════════════════════════════════════════════════════════════
best_ep_idx = ep['total_reward'].idxmax()
best_ep_id  = ep.loc[best_ep_idx, 'episode_id']
best_reward = ep.loc[best_ep_idx, 'total_reward']
final_avg   = ep['total_reward'].tail(5).mean()

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nEpisode Rewards — {DATE}", fontsize=14, color='white')

ax = styled_ax(axes[0])
ax.fill_between(ep['episode_id'], ep['total_reward'].min(), ep['total_reward'],
                alpha=0.15, color=C_GREEN)
ax.plot(ep['episode_id'], ep['total_reward'],  color=C_GREEN,  linewidth=2,
        marker='o', markersize=5, label=f"Total reward")
ax.axvline(x=best_ep_id, color=C_YELLOW, linestyle=':', linewidth=1.5,
           label=f"Best ep {best_ep_id} ({best_reward:.0f})")
ax.set_xlabel("Episode", fontsize=12, color='white')
ax.set_ylabel("Total Reward", fontsize=12, color='white')
ax.set_title(f"Total Reward per Episode (final avg: {final_avg:.0f})", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
ax.plot(ep['episode_id'], ep['mean_reward'], color=C_CYAN, linewidth=2,
        marker='s', markersize=4, label="Mean reward/step")
ax.plot(ep['episode_id'], ep['reward_roll'],  color=C_YELLOW, linewidth=2.5,
        linestyle='--', label=f"Rolling avg (w={W})")
ax.axvline(x=best_ep_id, color=C_RED, linestyle=':', linewidth=1.2, alpha=0.7)
ax.set_xlabel("Episode", fontsize=12, color='white')
ax.set_ylabel("Mean Reward / Step", fontsize=12, color='white')
ax.set_title(f"Mean Reward per Step", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(**GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "01_episode_rewards.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 2 — Reward rolling average + envelope
# ══════════════════════════════════════════════════════════════════════════════
fig, ax = plt.subplots(figsize=(14, 7))
fig.patch.set_facecolor(BG_DARK)
styled_ax(ax)

r_max = ep['total_reward'].rolling(W, min_periods=1).max()
r_min = ep['total_reward'].rolling(W, min_periods=1).min()
ax.fill_between(ep['episode_id'], r_min, r_max, alpha=0.2, color=C_GREEN, label="Min–Max envelope")
ax.plot(ep['episode_id'], ep['total_reward'], color=C_GREEN, linewidth=1.5,
        alpha=0.6, marker='o', markersize=4, label="Episode reward")
ax.plot(ep['episode_id'], ep['reward_roll'],  color=C_YELLOW, linewidth=3,
        label=f"Rolling mean (w={W})")
ax.axvline(x=best_ep_id, color=C_RED, linestyle=':', linewidth=1.8,
           label=f"Best episode {best_ep_id}")
ax.axhline(y=ep['total_reward'].mean(), color=C_PURPLE, linestyle='--',
           linewidth=1.2, alpha=0.8, label=f"Overall mean: {ep['total_reward'].mean():.0f}")
ax.set_xlabel("Episode", fontsize=13, color='white')
ax.set_ylabel("Total Reward", fontsize=13, color='white')
ax.set_title(f"{MODEL_NAME}\nReward Rolling Average with Envelope — {DATE}", fontsize=14, color='white')
ax.legend(fontsize=11, framealpha=0.8)
ax.grid(**GRID_KW)
plt.tight_layout()
savefig(fig, os.path.join(OUT, "02_reward_rolling_average.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 3 — Episode Length
# ══════════════════════════════════════════════════════════════════════════════
fig, ax = plt.subplots(figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
styled_ax(ax)

ax.bar(ep['episode_id'], ep['steps'], color=C_CYAN, alpha=0.7, label="Steps/episode")
ax.plot(ep['episode_id'], ep['length_roll'], color=C_YELLOW, linewidth=2.5,
        label=f"Rolling mean (w={W})")
ax.axhline(y=ep['steps'].mean(), color=C_GREEN, linestyle='--', linewidth=1.5,
           label=f"Mean: {ep['steps'].mean():.0f} steps")
ax.set_xlabel("Episode", fontsize=13, color='white')
ax.set_ylabel("Steps", fontsize=13, color='white')
ax.set_title(f"{MODEL_NAME}\nEpisode Length (final avg: {ep['steps'].tail(5).mean():.0f} steps) — {DATE}",
             fontsize=14, color='white')
ax.legend(fontsize=11, framealpha=0.8)
ax.grid(axis='y', **GRID_KW)
plt.tight_layout()
savefig(fig, os.path.join(OUT, "03_episode_length.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 4 — Success Rate
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nSuccess & Done Rate — {DATE}", fontsize=14, color='white')

ax = styled_ax(axes[0])
ax.bar(ep['episode_id'], ep['success'], color=C_GREEN, alpha=0.8, label="Success (dist<0.15m)")
ax.plot(ep['episode_id'], ep['success_roll'], color=C_YELLOW, linewidth=2.5,
        label=f"Rolling rate (w={W})")
ax.set_ylim(0, 1.2)
ax.set_xlabel("Episode", fontsize=12, color='white')
ax.set_ylabel("Success (0/1)", fontsize=12, color='white')
ax.set_title(f"Success Rate (total: {ep['success'].sum()}/{len(ep)})", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(axis='y', **GRID_KW)

ax = styled_ax(axes[1])
# Done rate from main dataset (all episodes ended with done=1)
ax.bar(ep['episode_id'], ep['done'], color=C_PURPLE, alpha=0.8, label="Done")
ax.set_ylim(0, 1.2)
ax.set_xlabel("Episode", fontsize=12, color='white')
ax.set_ylabel("Done", fontsize=12, color='white')
ax.set_title(f"Episode Completion (all {ep['done'].sum()} episodes terminated)", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(axis='y', **GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "04_success_rate.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 5 — Distance to Target
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nDistance to Target — {DATE}", fontsize=14, color='white', y=1.01)

ax = styled_ax(axes[0])
ax.plot(ep['episode_id'], ep['mean_distance'], color=C_GREEN, linewidth=2,
        marker='o', markersize=4, label="Mean dist/episode")
ax.plot(ep['episode_id'], ep['distance_roll'], color=C_YELLOW, linewidth=2.5,
        linestyle='--', label=f"Rolling mean (w={W})")
ax.set_xlabel("Episode", fontsize=11, color='white')
ax.set_ylabel("Distance (m)", fontsize=11, color='white')
ax.set_title(f"Mean Distance (final: {ep['mean_distance'].iloc[-1]:.3f}m)", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
ax.plot(ep['episode_id'], ep['min_distance'], color=C_CYAN, linewidth=2,
        marker='^', markersize=5, label="Min distance achieved")
ax.fill_between(ep['episode_id'], ep['min_distance'], ep['min_distance'].min(),
                alpha=0.15, color=C_CYAN)
ax.axhline(y=0.15, color=C_RED, linestyle='--', linewidth=1.5, label="Success threshold (0.15m)")
ax.axhline(y=ep['min_distance'].min(), color=C_GREEN, linestyle=':', linewidth=1.2,
           label=f"Best: {ep['min_distance'].min():.3f}m (ep {ep['min_distance'].idxmin()})")
ax.set_xlabel("Episode", fontsize=11, color='white')
ax.set_ylabel("Min Distance (m)", fontsize=11, color='white')
ax.set_title("Min Distance Achieved per Episode", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[2])
# Distance histogram using all steps
ax.hist(df['distance'].dropna(), bins=30, color=C_GREEN, alpha=0.7, edgecolor='white',
        linewidth=0.3, density=True, label="All steps")
ax.axvline(x=df['distance'].mean(), color=C_YELLOW, linewidth=2,
           label=f"Mean: {df['distance'].mean():.3f}m")
ax.axvline(x=0.15, color=C_RED, linestyle='--', linewidth=1.5, label="Success threshold")
ax.set_xlabel("Distance (m)", fontsize=11, color='white')
ax.set_ylabel("Density", fontsize=11, color='white')
ax.set_title("Distance Distribution (all steps)", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "05_distance_to_target.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 6 — Action Distribution
# ══════════════════════════════════════════════════════════════════════════════
action_labels = {0: "Action 0\n(Forward)", 1: "Action 1\n(Turn L)", 2: "Action 2\n(Turn R)"}
action_counts_main = df['action'].value_counts().sort_index()
action_counts_logs = all_logs['action'].value_counts().sort_index()

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nAction Distribution — {DATE}", fontsize=14, color='white')

colors_act = [C_GREEN, C_CYAN, C_ORANGE, C_PURPLE]

ax = styled_ax(axes[0])
bars = ax.bar(
    [action_labels.get(k, f"A{k}") for k in action_counts_main.index],
    action_counts_main.values,
    color=[colors_act[i % len(colors_act)] for i in range(len(action_counts_main))],
    alpha=0.85, edgecolor='white', linewidth=0.5
)
for bar, val in zip(bars, action_counts_main.values):
    pct = 100 * val / action_counts_main.sum()
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 10,
            f"{val:,}\n({pct:.1f}%)", ha='center', va='bottom', fontsize=11, color='white')
ax.set_ylabel("Count", fontsize=12, color='white')
ax.set_title(f"Main Dataset ({action_counts_main.sum():,} steps)", fontsize=12, color='white')
ax.grid(axis='y', **GRID_KW)

ax = styled_ax(axes[1])
bars = ax.bar(
    [action_labels.get(k, f"A{k}") for k in action_counts_logs.index],
    action_counts_logs.values,
    color=[colors_act[i % len(colors_act)] for i in range(len(action_counts_logs))],
    alpha=0.85, edgecolor='white', linewidth=0.5
)
for bar, val in zip(bars, action_counts_logs.values):
    pct = 100 * val / action_counts_logs.sum()
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 500,
            f"{val:,}\n({pct:.1f}%)", ha='center', va='bottom', fontsize=11, color='white')
ax.set_ylabel("Count", fontsize=12, color='white')
ax.set_title(f"All Logs ({action_counts_logs.sum():,} steps across {len(logs)} episodes)", fontsize=12, color='white')
ax.grid(axis='y', **GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "06_action_distribution.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 7 — Zone Distribution
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nNavigation Zone Distribution — {DATE}", fontsize=14, color='white')

if not zone_logs.empty:
    zone_color_map = {'GREEN': C_GREEN, 'ORANGE': C_ORANGE, 'RED': C_RED, 'OTHER': C_PURPLE}
    zc = zone_logs['zone_clean'].value_counts()

    ax = styled_ax(axes[0])
    bar_colors = [zone_color_map.get(z, C_CYAN) for z in zc.index]
    bars = ax.bar(zc.index, zc.values, color=bar_colors, alpha=0.85, edgecolor='white', linewidth=0.5)
    for bar, val in zip(bars, zc.values):
        pct = 100 * val / zc.sum()
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 100,
                f"{val:,}\n({pct:.1f}%)", ha='center', va='bottom', fontsize=11, color='white')
    ax.set_ylabel("Steps", fontsize=12, color='white')
    ax.set_title(f"Zone Count (from {len(zone_logs['log_index'].unique())} recent episodes)", fontsize=12, color='white')
    ax.grid(axis='y', **GRID_KW)

    ax = styled_ax(axes[1])
    wedge_colors = [zone_color_map.get(z, C_CYAN) for z in zc.index]
    wedges, texts, autotexts = ax.pie(
        zc.values, labels=zc.index, colors=wedge_colors,
        autopct='%1.1f%%', startangle=90,
        textprops={'color': 'white', 'fontsize': 12},
        wedgeprops={'edgecolor': BG_DARK, 'linewidth': 2}
    )
    for at in autotexts:
        at.set_fontsize(11)
        at.set_color('white')
    ax.set_title("Zone Time Distribution (%)", fontsize=12, color='white')
    ax.set_facecolor(BG_PANEL)
else:
    for ax in axes:
        styled_ax(ax)
        ax.text(0.5, 0.5, "No zone data available", ha='center', va='center',
                color='white', fontsize=14, transform=ax.transAxes)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "07_zone_distribution.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 8 — Angle Error
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nAngle Error Analysis — {DATE}", fontsize=14, color='white', y=1.01)

ax = styled_ax(axes[0])
ax.plot(ep['episode_id'], ep['mean_abs_angle'], color=C_ORANGE, linewidth=2,
        marker='o', markersize=5, label="Mean |angle| per episode")
ang_roll = rolling(ep['mean_abs_angle'], W)
ax.plot(ep['episode_id'], ang_roll, color=C_YELLOW, linewidth=2.5,
        linestyle='--', label=f"Rolling mean (w={W})")
ax.set_xlabel("Episode", fontsize=11, color='white')
ax.set_ylabel("|Angle| (rad)", fontsize=11, color='white')
ax.set_title(f"Mean Absolute Angle Error (final: {ep['mean_abs_angle'].iloc[-1]:.3f} rad)",
             fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
ax.hist(df['angle'].dropna(), bins=40, color=C_ORANGE, alpha=0.75,
        edgecolor='white', linewidth=0.3, density=True)
ax.axvline(x=0, color='white', linewidth=1.5, linestyle='--', label="Aligned (0 rad)")
ax.axvline(x=df['angle'].mean(), color=C_YELLOW, linewidth=2,
           label=f"Mean: {df['angle'].mean():.3f} rad")
ax.set_xlabel("Angle (rad)", fontsize=11, color='white')
ax.set_ylabel("Density", fontsize=11, color='white')
ax.set_title("Angle Distribution (all steps)", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[2])
# Angle over training from all logs
ax.plot(log_stats['log_index'], log_stats['mean_abs_ang'], color=C_ORANGE,
        linewidth=1, alpha=0.4, label="Per-log mean |angle|")
ax.plot(log_stats['log_index'], log_stats['angle_roll'], color=C_YELLOW,
        linewidth=2.5, label="Rolling mean (w=15)")
ax.set_xlabel("Episode log index", fontsize=11, color='white')
ax.set_ylabel("|Angle| (rad)", fontsize=11, color='white')
ax.set_title(f"Angle Error over {len(logs)} Training Episodes", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "08_angle_error.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 9 — Training Stability
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nTraining Stability — {DATE}", fontsize=14, color='white', y=1.01)

ax = styled_ax(axes[0])
ax.plot(ep['episode_id'], ep['reward_std'], color=C_RED, linewidth=2,
        marker='o', markersize=4, label="Reward std/episode")
std_roll = rolling(ep['reward_std'], W)
ax.plot(ep['episode_id'], std_roll, color=C_YELLOW, linewidth=2.5,
        linestyle='--', label=f"Rolling std (w={W})")
ax.set_xlabel("Episode", fontsize=11, color='white')
ax.set_ylabel("Reward Std", fontsize=11, color='white')
ax.set_title("Reward Variance (lower = more stable)", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
eff = ep['total_reward'] / ep['steps']
eff_roll = rolling(eff, W)
ax.plot(ep['episode_id'], eff, color=C_CYAN, linewidth=2,
        marker='s', markersize=4, label="Reward per step")
ax.plot(ep['episode_id'], eff_roll, color=C_YELLOW, linewidth=2.5,
        linestyle='--', label=f"Rolling mean (w={W})")
ax.axhline(y=eff.mean(), color=C_GREEN, linestyle='--', linewidth=1.2,
           label=f"Mean: {eff.mean():.3f}")
ax.set_xlabel("Episode", fontsize=11, color='white')
ax.set_ylabel("Reward / Step", fontsize=11, color='white')
ax.set_title("Step Efficiency (reward per step)", fontsize=11, color='white')
ax.legend(fontsize=9, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[2])
# Reward value frequency pie chart
rew_counts = df['reward'].value_counts().sort_index(ascending=False)
top_n = min(6, len(rew_counts))
rew_top = rew_counts.head(top_n)
rew_colors = [C_GREEN if v > 0 else C_RED for v in rew_top.index]
wedges, texts, autotexts = ax.pie(
    rew_top.values, labels=[f"{v:.2f}" for v in rew_top.index],
    colors=rew_colors, autopct='%1.1f%%', startangle=140,
    textprops={'color': 'white', 'fontsize': 10},
    wedgeprops={'edgecolor': BG_DARK, 'linewidth': 2}
)
for at in autotexts: at.set_fontsize(9); at.set_color('white')
ax.set_title("Reward Value Distribution", fontsize=11, color='white')
ax.set_facecolor(BG_PANEL)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "09_training_stability.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 10 — Checkpoint Evaluations
# ══════════════════════════════════════════════════════════════════════════════
best_eval_idx = eval_mean.argmax()
best_eval_ts  = eval_timesteps[best_eval_idx]
best_eval_rew = eval_mean[best_eval_idx]

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nCheckpoint Evaluations (10 episodes each) — {DATE}",
             fontsize=14, color='white')

ax = styled_ax(axes[0])
ax.fill_between(eval_timesteps/1000,
                eval_mean - eval_std,
                eval_mean + eval_std,
                alpha=0.2, color=C_GREEN, label="±1 std")
ax.plot(eval_timesteps/1000, eval_mean, color=C_GREEN, linewidth=2.5,
        marker='D', markersize=8, label=f"Mean reward (10 episodes)")
for i, (ts, m, s) in enumerate(zip(eval_timesteps/1000, eval_mean, eval_std)):
    ax.scatter([ts]*10, eval_results[i], color='white', alpha=0.3, s=15, zorder=3)
ax.axvline(x=best_eval_ts/1000, color=C_YELLOW, linestyle=':', linewidth=1.8,
           label=f"Best: {best_eval_rew:.0f} @ {best_eval_ts//1000}k steps")
ax.set_xlabel("Timesteps (k)", fontsize=12, color='white')
ax.set_ylabel("Eval Reward", fontsize=12, color='white')
ax.set_title(f"Eval Reward vs Timestep (best: {best_eval_rew:.0f} @ {best_eval_ts//1000}k)",
             fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
ax.bar([f"{int(ts//1000)}k" for ts in eval_timesteps], eval_len_mean,
       color=C_CYAN, alpha=0.85, edgecolor='white', linewidth=0.5)
ax.set_xlabel("Checkpoint", fontsize=12, color='white')
ax.set_ylabel("Mean Episode Length", fontsize=12, color='white')
ax.set_title(f"Eval Episode Length (all capped at 500)", fontsize=12, color='white')
ax.grid(axis='y', **GRID_KW)
for i, (bar_val, val) in enumerate(zip(ax.patches, eval_len_mean)):
    ax.text(i, val + 2, f"{val:.0f}", ha='center', va='bottom',
            fontsize=11, color='white')

plt.tight_layout()
savefig(fig, os.path.join(OUT, "10_checkpoint_evaluations.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 11 — Action Evolution (early / mid / late)
# ══════════════════════════════════════════════════════════════════════════════
n_logs = len(logs)
thirds = {
    'Early\n(ep 1–62)':  all_logs[all_logs['log_index'] < n_logs//3],
    'Mid\n(ep 63–124)':  all_logs[(all_logs['log_index'] >= n_logs//3) & (all_logs['log_index'] < 2*n_logs//3)],
    'Late\n(ep 125–186)':all_logs[all_logs['log_index'] >= 2*n_logs//3],
}

fig, axes = plt.subplots(1, 4, figsize=(18, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nAction Evolution: Early / Mid / Late Training — {DATE}",
             fontsize=14, color='white')

for ax, (period, subset) in zip(axes[:3], thirds.items()):
    styled_ax(ax)
    ac = subset['action'].value_counts().sort_index()
    bcolors = [colors_act[i % len(colors_act)] for i in range(len(ac))]
    bars = ax.bar([action_labels.get(k, f"A{k}") for k in ac.index],
                  ac.values, color=bcolors, alpha=0.85, edgecolor='white', linewidth=0.5)
    for bar, val in zip(bars, ac.values):
        pct = 100 * val / ac.sum()
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + ac.max()*0.01,
                f"{pct:.1f}%", ha='center', va='bottom', fontsize=10, color='white')
    ax.set_title(period, fontsize=12, color='white')
    ax.set_ylabel("Count", fontsize=11, color='white')
    ax.grid(axis='y', **GRID_KW)

# Action stacked area over log index
ax = styled_ax(axes[3])
unique_actions = sorted(all_logs['action'].unique())
pivot = all_logs.groupby(['log_index', 'action']).size().unstack(fill_value=0)
pivot_pct = pivot.div(pivot.sum(axis=1), axis=0) * 100
pivot_roll = pivot_pct.rolling(15, min_periods=1).mean()

bottom = np.zeros(len(pivot_roll))
act_colors_map = {0: C_GREEN, 1: C_CYAN, 2: C_ORANGE, 3: C_PURPLE}
for act in pivot_roll.columns:
    vals = pivot_roll[act].values
    ax.fill_between(pivot_roll.index, bottom, bottom + vals,
                    alpha=0.75, color=act_colors_map.get(act, C_RED),
                    label=action_labels.get(act, f"A{act}"))
    bottom += vals

ax.set_xlabel("Episode log index", fontsize=11, color='white')
ax.set_ylabel("Action % (rolling w=15)", fontsize=11, color='white')
ax.set_title("Action Share over Training", fontsize=11, color='white')
ax.set_ylim(0, 100)
ax.legend(fontsize=9, framealpha=0.8, loc='upper right')
ax.grid(axis='y', **GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "11_action_evolution.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 12 — Combined Summary (6 subplots)
# ══════════════════════════════════════════════════════════════════════════════
fig = plt.figure(figsize=(20, 14))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nTraining Summary Dashboard — {DATE}",
             fontsize=16, color='white', y=1.01)
gs = GridSpec(3, 3, figure=fig, hspace=0.42, wspace=0.35)

# — Top left: Episode reward
ax = styled_ax(fig.add_subplot(gs[0, 0]))
ax.plot(ep['episode_id'], ep['total_reward'], color=C_GREEN, linewidth=2,
        marker='o', markersize=4, alpha=0.7)
ax.plot(ep['episode_id'], ep['reward_roll'], color=C_YELLOW, linewidth=2.5)
ax.axvline(x=best_ep_id, color=C_RED, linestyle=':', linewidth=1.2)
ax.set_title(f"Episode Reward (best: {best_reward:.0f})", fontsize=11, color='white')
ax.set_xlabel("Episode", fontsize=10, color='white')
ax.grid(**GRID_KW)

# — Top center: Episode length
ax = styled_ax(fig.add_subplot(gs[0, 1]))
ax.bar(ep['episode_id'], ep['steps'], color=C_CYAN, alpha=0.7)
ax.plot(ep['episode_id'], ep['length_roll'], color=C_YELLOW, linewidth=2.5)
ax.set_title(f"Episode Length (mean: {ep['steps'].mean():.0f})", fontsize=11, color='white')
ax.set_xlabel("Episode", fontsize=10, color='white')
ax.grid(axis='y', **GRID_KW)

# — Top right: Eval rewards
ax = styled_ax(fig.add_subplot(gs[0, 2]))
ax.fill_between(eval_timesteps/1000, eval_mean-eval_std, eval_mean+eval_std,
                alpha=0.2, color=C_GREEN)
ax.plot(eval_timesteps/1000, eval_mean, color=C_GREEN, linewidth=2.5,
        marker='D', markersize=7)
ax.axvline(x=best_eval_ts/1000, color=C_YELLOW, linestyle=':', linewidth=1.2)
ax.set_title(f"Eval Reward @ Checkpoints", fontsize=11, color='white')
ax.set_xlabel("Timesteps (k)", fontsize=10, color='white')
ax.grid(**GRID_KW)

# — Mid left: Distance to target
ax = styled_ax(fig.add_subplot(gs[1, 0]))
ax.plot(ep['episode_id'], ep['mean_distance'], color=C_ORANGE, linewidth=2, alpha=0.7)
ax.plot(ep['episode_id'], ep['distance_roll'], color=C_YELLOW, linewidth=2.5)
ax.axhline(y=0.15, color=C_RED, linestyle='--', linewidth=1.2, alpha=0.7)
ax.set_title(f"Mean Distance (min: {ep['min_distance'].min():.3f}m)", fontsize=11, color='white')
ax.set_xlabel("Episode", fontsize=10, color='white')
ax.set_ylabel("Dist (m)", fontsize=10, color='white')
ax.grid(**GRID_KW)

# — Mid center: Success rate
ax = styled_ax(fig.add_subplot(gs[1, 1]))
ax.bar(ep['episode_id'], ep['success'], color=C_GREEN, alpha=0.8)
ax.plot(ep['episode_id'], ep['success_roll'], color=C_YELLOW, linewidth=2.5)
ax.set_ylim(0, 1.3)
ax.set_title(f"Success Rate ({ep['success'].sum()}/{len(ep)} episodes)", fontsize=11, color='white')
ax.set_xlabel("Episode", fontsize=10, color='white')
ax.grid(axis='y', **GRID_KW)

# — Mid right: Angle error
ax = styled_ax(fig.add_subplot(gs[1, 2]))
ax.plot(ep['episode_id'], ep['mean_abs_angle'], color=C_ORANGE, linewidth=2, alpha=0.7)
ax.plot(ep['episode_id'], rolling(ep['mean_abs_angle'], W), color=C_YELLOW, linewidth=2.5)
ax.set_title(f"Mean |Angle| Error", fontsize=11, color='white')
ax.set_xlabel("Episode", fontsize=10, color='white')
ax.set_ylabel("rad", fontsize=10, color='white')
ax.grid(**GRID_KW)

# — Bottom left: Action distribution (main dataset)
ax = styled_ax(fig.add_subplot(gs[2, 0]))
bcolors = [colors_act[i % len(colors_act)] for i in range(len(action_counts_main))]
bars = ax.bar([action_labels.get(k, f"A{k}") for k in action_counts_main.index],
              action_counts_main.values, color=bcolors, alpha=0.85, edgecolor='white', linewidth=0.5)
for bar, val in zip(bars, action_counts_main.values):
    pct = 100 * val / action_counts_main.sum()
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 10,
            f"{pct:.1f}%", ha='center', va='bottom', fontsize=10, color='white')
ax.set_title("Action Distribution", fontsize=11, color='white')
ax.grid(axis='y', **GRID_KW)

# — Bottom center: Zone distribution pie
ax = styled_ax(fig.add_subplot(gs[2, 1]))
if not zone_logs.empty:
    zc2 = zone_logs['zone_clean'].value_counts()
    wcolors = [zone_color_map.get(z, C_CYAN) for z in zc2.index]
    ax.pie(zc2.values, labels=zc2.index, colors=wcolors, autopct='%1.1f%%',
           startangle=90, textprops={'color': 'white', 'fontsize': 9},
           wedgeprops={'edgecolor': BG_DARK, 'linewidth': 2})
ax.set_title("Zone Distribution", fontsize=11, color='white')
ax.set_facecolor(BG_PANEL)

# — Bottom right: Summary text
ax = styled_ax(fig.add_subplot(gs[2, 2]))
ax.axis('off')
summary_txt = (
    f"  TRAINING SUMMARY\n\n"
    f"  Episodes (main): {len(ep)}\n"
    f"  Total steps: {len(df):,}\n"
    f"  Log files: {len(logs)}\n"
    f"  Combined log steps: {len(all_logs):,}\n\n"
    f"  Best episode: #{best_ep_id} ({best_reward:.0f} rew)\n"
    f"  Best mAP dist: {ep['min_distance'].min():.3f} m\n"
    f"  Successes: {ep['success'].sum()}/{len(ep)}\n\n"
    f"  Checkpoints: {len(ckpt_steps)}\n"
    f"  Max timestep: {max(ckpt_steps):,}\n"
    f"  Best eval rew: {best_eval_rew:.0f}\n"
    f"  @ {best_eval_ts//1000}k steps"
)
ax.text(0.05, 0.95, summary_txt, transform=ax.transAxes, fontsize=10,
        color=C_GREEN, va='top', fontfamily='monospace',
        bbox=dict(boxstyle='round', facecolor=BG_DARK, edgecolor=C_GREEN, alpha=0.9))

plt.tight_layout()
savefig(fig, os.path.join(OUT, "12_combined_summary.png"), dpi=150)

# ══════════════════════════════════════════════════════════════════════════════
#  FIG 13 — Distance evolution across all 186 log files
# ══════════════════════════════════════════════════════════════════════════════
fig, axes = plt.subplots(1, 2, figsize=(16, 6))
fig.patch.set_facecolor(BG_DARK)
fig.suptitle(f"{MODEL_NAME}\nNavigation Progress over {len(logs)} Episodes — {DATE}",
             fontsize=14, color='white')

ax = styled_ax(axes[0])
ax.plot(log_stats['log_index'], log_stats['min_dist'], color=C_CYAN,
        linewidth=1, alpha=0.4, label="Min dist per episode")
ax.plot(log_stats['log_index'], log_stats['min_dist_roll'], color=C_GREEN,
        linewidth=2.5, label="Rolling min (w=15)")
ax.axhline(y=0.15, color=C_RED, linestyle='--', linewidth=1.5, label="Success threshold (0.15m)")
ax.axhline(y=log_stats['min_dist'].min(), color=C_YELLOW, linestyle=':',
           linewidth=1.2, label=f"Best: {log_stats['min_dist'].min():.3f}m")
ax.set_xlabel("Episode log index", fontsize=12, color='white')
ax.set_ylabel("Min Distance (m)", fontsize=12, color='white')
ax.set_title("Best Distance Reached per Episode", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(**GRID_KW)

ax = styled_ax(axes[1])
ax.plot(log_stats['log_index'], log_stats['mean_dist'], color=C_ORANGE,
        linewidth=1, alpha=0.4, label="Mean dist per episode")
ax.plot(log_stats['log_index'], log_stats['mean_dist_roll'], color=C_YELLOW,
        linewidth=2.5, label="Rolling mean (w=15)")
ax.set_xlabel("Episode log index", fontsize=12, color='white')
ax.set_ylabel("Mean Distance (m)", fontsize=12, color='white')
ax.set_title("Mean Distance to Target per Episode", fontsize=12, color='white')
ax.legend(fontsize=10, framealpha=0.8)
ax.grid(**GRID_KW)

plt.tight_layout()
savefig(fig, os.path.join(OUT, "13_navigation_progress.png"))

# ══════════════════════════════════════════════════════════════════════════════
#  SUMMARY TXT
# ══════════════════════════════════════════════════════════════════════════════
summary_path = os.path.join(OUT, "summary.txt")
with open(summary_path, 'w') as f:
    f.write(f"PoulBot PPO Training Summary\n")
    f.write(f"Generated: {DATE}\n")
    f.write(f"{'='*40}\n\n")
    f.write(f"DATA\n")
    f.write(f"  Total episodes (main dataset): {len(ep)}\n")
    f.write(f"  Total steps (main dataset):    {len(df):,}\n")
    f.write(f"  Log files (episodes):          {len(logs)}\n")
    f.write(f"  Combined log steps:            {len(all_logs):,}\n\n")
    f.write(f"BEST PERFORMANCE\n")
    f.write(f"  Best episode:     #{best_ep_id} (reward: {best_reward:.2f})\n")
    f.write(f"  Best min distance: {ep['min_distance'].min():.3f} m\n")
    f.write(f"  Successes (<0.15m): {ep['success'].sum()}/{len(ep)}\n\n")
    f.write(f"FINAL METRICS (last 5 episodes)\n")
    f.write(f"  Mean total reward:  {ep['total_reward'].tail(5).mean():.2f}\n")
    f.write(f"  Mean steps:         {ep['steps'].tail(5).mean():.0f}\n")
    f.write(f"  Mean distance:      {ep['mean_distance'].tail(5).mean():.3f} m\n\n")
    f.write(f"CHECKPOINTS\n")
    f.write(f"  Number:       {len(ckpt_steps)}\n")
    f.write(f"  Range:        {min(ckpt_steps):,} – {max(ckpt_steps):,} steps\n\n")
    f.write(f"EVALUATIONS\n")
    f.write(f"  Timesteps:    {', '.join([str(t//1000)+'k' for t in eval_timesteps])}\n")
    f.write(f"  Best eval:    {best_eval_rew:.2f} @ {best_eval_ts//1000}k steps\n")
    f.write(f"  Worst eval:   {eval_mean.min():.2f}\n\n")
    f.write(f"ACTIONS (main dataset)\n")
    for k, v in action_counts_main.items():
        f.write(f"  Action {k}: {v:,} ({100*v/action_counts_main.sum():.1f}%)\n")
    if not zone_logs.empty:
        f.write(f"\nZONES (recent {len(zone_logs['log_index'].unique())} episodes)\n")
        for z, v in zone_counts.items():
            f.write(f"  {z}: {v:,} ({100*v/zone_counts.sum():.1f}%)\n")
print("  ✓ summary.txt")

# ══════════════════════════════════════════════════════════════════════════════
#  FINAL REPORT
# ══════════════════════════════════════════════════════════════════════════════
png_files = sorted([f for f in os.listdir(OUT) if f.endswith('.png')])
print(f"\n{'='*55}")
print(f"  PPO CURVES GENERATION COMPLETE")
print(f"{'='*55}")
print(f"  ✅ {len(png_files)} figures generated")
print(f"  📁 Output: {OUT}\n")
for f in png_files:
    size = os.path.getsize(os.path.join(OUT, f))
    print(f"     {f}  ({size//1024} KB)")
print()
print("  KEY METRICS:")
print(f"  • Episodes: {len(ep)} | Steps: {len(df):,}")
print(f"  • Best reward: {best_reward:.0f} (episode {best_ep_id})")
print(f"  • Best distance: {ep['min_distance'].min():.3f} m")
print(f"  • Best eval: {best_eval_rew:.0f} @ {best_eval_ts//1000}k steps")
print(f"  • Checkpoints: {len(ckpt_steps)} (up to {max(ckpt_steps):,} steps)")
