"""
ÉTAPE 5 — Évaluation du modèle PPO
=====================================
Teste le modèle entraîné et génère
un rapport de performance.

Usage :
  python3 evaluate_ppo.py
"""

import numpy as np
import os
import sys
from stable_baselines3 import PPO

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from robot_env import RobotLineEnv


# ══════════════════════════════════════════════
# CONFIGURATION
# ══════════════════════════════════════════════
DATASET_PATH   = "data_semi_final.csv"
MODEL_PPO_PATH = "model_ppo_final.zip"
N_EVAL_EPISODES = 100


# ══════════════════════════════════════════════
# ÉVALUATION DÉTAILLÉE
# ══════════════════════════════════════════════
def evaluate(model, env, n_episodes=100):

    all_rewards      = []
    all_ep_lengths   = []
    actions_count    = {0: 0, 1: 0, 2: 0}
    dist_in_zone     = 0
    angle_in_zone    = 0
    total_steps      = 0

    for ep in range(n_episodes):
        obs, _  = env.reset()
        ep_r    = 0.0
        ep_len  = 0
        done    = False

        while not done:
            action, _ = model.predict(obs, deterministic=True)
            obs, reward, terminated, truncated, _ = env.step(int(action))
            done = terminated or truncated

            ep_r   += reward
            ep_len += 1
            total_steps += 1

            dist  = obs[0]
            angle = obs[1]

            actions_count[int(action)] = actions_count.get(int(action), 0) + 1

            if 0.32 <= dist <= 0.52:
                dist_in_zone += 1
            if abs(angle) < 10.0:
                angle_in_zone += 1

        all_rewards.append(ep_r)
        all_ep_lengths.append(ep_len)

        if (ep + 1) % 20 == 0:
            print(f"  Ep {ep+1:3d}/{n_episodes} | "
                  f"reward={ep_r:.2f} | "
                  f"len={ep_len}")

    return {
        'rewards'       : all_rewards,
        'ep_lengths'    : all_ep_lengths,
        'actions_count' : actions_count,
        'dist_in_zone'  : dist_in_zone / total_steps,
        'angle_in_zone' : angle_in_zone / total_steps,
        'total_steps'   : total_steps
    }


# ══════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════
if __name__ == "__main__":

    print("══════════════════════════════════════════")
    print("  ÉTAPE 5 — Évaluation modèle PPO")
    print("══════════════════════════════════════════\n")

    # Charger modèle
    if not os.path.exists(MODEL_PPO_PATH):
        print(f"❌ Modèle introuvable : {MODEL_PPO_PATH}")
        print("   Lance d'abord : python3 train_ppo.py")
        sys.exit(1)

    print(f"[EVAL] Chargement modèle : {MODEL_PPO_PATH}")
    env   = RobotLineEnv(dataset_path=DATASET_PATH)
    model = PPO.load(MODEL_PPO_PATH, env=env)
    print(f"[EVAL] ✅ Modèle chargé\n")

    # Évaluer
    print(f"[EVAL] Évaluation sur {N_EVAL_EPISODES} épisodes...\n")
    results = evaluate(model, env, n_episodes=N_EVAL_EPISODES)

    rewards    = results['rewards']
    ep_lengths = results['ep_lengths']
    actions    = results['actions_count']
    total_a    = sum(actions.values())

    # ══════════════════════════════════════════
    # RAPPORT
    # ══════════════════════════════════════════
    print("\n══════════════════════════════════════════")
    print("  RAPPORT DE PERFORMANCE")
    print("══════════════════════════════════════════")

    print(f"\n📊 RÉCOMPENSES ({N_EVAL_EPISODES} épisodes) :")
    print(f"  Moyenne  : {np.mean(rewards):8.2f}")
    print(f"  Médiane  : {np.median(rewards):8.2f}")
    print(f"  Max      : {np.max(rewards):8.2f}")
    print(f"  Min      : {np.min(rewards):8.2f}")
    print(f"  Std      : {np.std(rewards):8.2f}")

    print(f"\n📏 LONGUEUR ÉPISODES :")
    print(f"  Moyenne  : {np.mean(ep_lengths):8.1f} steps")
    print(f"  Max      : {np.max(ep_lengths):8.0f} steps")
    print(f"  Min      : {np.min(ep_lengths):8.0f} steps")

    print(f"\n🎯 ACTIONS CHOISIES :")
    for a, c in sorted(actions.items()):
        name = ['Avant', 'Avant-Gauche', 'Avant-Droite'][a]
        print(f"  action={a} ({name:12s}) : "
              f"{c:5d} ({100*c/total_a:.1f}%)")

    print(f"\n📍 QUALITÉ NAVIGATION :")
    print(f"  Dist zone optimale : {100*results['dist_in_zone']:.1f}%"
          f"  {'✅' if results['dist_in_zone'] > 0.6 else '⚠️'}")
    print(f"  Angle < 10°        : {100*results['angle_in_zone']:.1f}%"
          f"  {'✅' if results['angle_in_zone'] > 0.7 else '⚠️'}")

    # Score global
    score = 0
    checks = [
        ("Reward moyen >= 100",      np.mean(rewards) >= 100),
        ("Longueur moy >= 200",      np.mean(ep_lengths) >= 200),
        ("Dist zone opt >= 60%",     results['dist_in_zone'] >= 0.60),
        ("Angle ok >= 70%",          results['angle_in_zone'] >= 0.70),
        ("3 actions utilisées",      all(c > 0 for c in actions.values())),
    ]

    print(f"\n✅ CRITÈRES DÉPLOIEMENT :")
    for name, passed in checks:
        print(f"  {'✅' if passed else '❌'} {name}")
        if passed: score += 1

    verdict = "✅ PRÊT POUR DÉPLOIEMENT" if score >= 4 \
              else "⚠️  CONTINUER ENTRAÎNEMENT"

    print(f"\n  Score   : {score}/{len(checks)}")
    print(f"  Verdict : {verdict}")

    if score < 4:
        print(f"\n💡 Conseil : augmente TOTAL_STEPS dans train_ppo.py")
        print(f"   Actuel : 100_000 → Essaie : 200_000 ou 300_000")
    else:
        print(f"\n💡 Prochaine étape : déploiement sur Jetson")
        print(f"   Copier model_ppo_final.zip sur la Jetson")
        print(f"   Lancer le nœud ROS2 d'inférence")
