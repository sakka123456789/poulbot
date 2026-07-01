import gymnasium as gym
import numpy as np
from gymnasium import spaces

class RobotLineEnv(gym.Env):
    """
    Environnement Haute Précision.
    Cible : 0.45m exactement.
    """
    metadata = {"render_modes": []}

    def __init__(self, dataset_path=None):
        super().__init__()
        # Observation : [distance, angle]
        self.observation_space = spaces.Box(
            low  = np.array([0.20, -89.0], dtype=np.float32),
            high = np.array([1.00,  89.0], dtype=np.float32),
            dtype = np.float32
        )
        self.action_space = spaces.Discrete(3)

        # Paramètres de précision
        self.target_dist = 0.45  # Ta ligne rouge sur le graphique
        self.max_steps   = 500
        self.state       = None
        self.step_count  = 0

    def _compute_reward(self, distance, angle):
        """ FONCTION MATHÉMATIQUE CONTINUE (GAUSSIENNE) """
        if distance == -1.0:
            return -10.0

        # 1. Distance : Récompense maximale à 0.45m
        # L'écart (distance - 0.45) est mis au carré pour punir l'erreur
        dist_error = (distance - self.target_dist)**2
        r_dist = 1.5 * np.exp(-30.0 * dist_error) 

        # 2. Angle : Récompense maximale à 0°
        r_angle = 0.8 * np.exp(-0.05 * abs(angle))

        # 3. Sécurité (Hors zone)
        if distance < 0.25 or distance > 0.65:
            r_dist -= 2.0

        return r_dist + r_angle - 0.01

    def _check_done(self, distance, angle):
        if distance >= 0.95 or distance <= 0.15 or abs(angle) >= 89.0:
            return True
        return self.step_count >= self.max_steps

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.step_count = 0
        # On démarre souvent proche de la cible pour affiner le comportement
        case = np.random.randint(0, 3)
        if case == 0: # Proche cible
            d, a = np.random.uniform(0.40, 0.50), np.random.uniform(-5, 5)
        elif case == 1: # Trop à gauche
            d, a = np.random.uniform(0.25, 0.35), np.random.uniform(-15, 15)
        else: # Trop à droite
            d, a = np.random.uniform(0.55, 0.65), np.random.uniform(-15, 15)
        
        self.state = np.array([d, a], dtype=np.float32)
        return self.state, {}

    def step(self, action):
        distance, angle = self.state
        self.step_count += 1
        
        # Simulation du mouvement (8mm par step)
        if action == 0:   # Avant
            d_move, a_move = 0.0, 0.0
        elif action == 1: # Gauche (s'éloigne)
            d_move, a_move = 0.008, -0.5
        else:             # Droite (se rapproche)
            d_move, a_move = -0.008, 0.5

        new_d = np.clip(distance + d_move + np.random.normal(0, 0.002), 0.20, 1.00)
        new_a = np.clip(angle + a_move + np.random.normal(0, 0.2), -89.0, 89.0)
        
        self.state = np.array([new_d, new_a], dtype=np.float32)
        return self.state, self._compute_reward(new_d, new_a), self._check_done(new_d, new_a), False, {}
