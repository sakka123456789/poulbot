import pandas as pd
import matplotlib.pyplot as plt
import glob
import os
import numpy as np

def generate_error_plots():
    # Trouver le dernier fichier CSV
    list_of_files = glob.glob('ppo_log_*.csv')
    if not list_of_files:
        print("❌ Aucun fichier CSV trouvé.")
        return
    
    latest_file = max(list_of_files, key=os.path.getctime)
    df = pd.read_csv(latest_file)

    # Paramètres de la cible
    target_dist = 0.45
    
    # Calcul de l'erreur (Distance Réelle - Cible)
    df['error'] = df['distance'] - target_dist

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 10), sharex=True)

    # --- GRAPHIQUE 1 : REEL vs CIBLE ---
    ax1.plot(df['step'], df['distance'], label='Distance Réelle (Capteur)', color='#1f77b4', linewidth=2)
    ax1.axhline(y=target_dist, color='red', linestyle='--', label='Cible Idéale (0.45m)', alpha=0.8)
    
    # Zone de tolérance demandée (0.4m à 0.5m)
    ax1.fill_between(df['step'], 0.4, 0.5, color='gray', alpha=0.2, label='Zone de tolérance (0.4-0.5m)')
    
    ax1.set_ylabel('Distance (m)')
    ax1.set_title('Comparaison : Distance Réelle vs Cible du Modèle')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)

    # --- GRAPHIQUE 2 : L'ERREUR ---
    # On remplit l'aire entre l'erreur et 0 pour mieux voir les déviations
    ax2.fill_between(df['step'], df['error'], 0, where=(df['error'] >= 0), color='orange', alpha=0.4, label='Erreur Positive')
    ax2.fill_between(df['step'], df['error'], 0, where=(df['error'] < 0), color='blue', alpha=0.4, label='Erreur Négative')
    ax2.plot(df['step'], df['error'], color='black', linewidth=0.8)
    
    ax2.axhline(y=0, color='black', linestyle='-', linewidth=1)
    ax2.set_ylabel('Erreur (m)')
    ax2.set_xlabel('Steps (Temps)')
    ax2.set_title('Évolution de l\'Erreur de Suivi ($E = D_{réelle} - D_{cible}$)')
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3)

    # Statistiques
    mae = df['error'].abs().mean() # Erreur Moyenne Absolue
    print(f"📊 Analyse terminée pour : {latest_file}")
    print(f"✅ Erreur Moyenne Absolue (MAE) : {mae:.4f} m")

    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    generate_error_plots()
