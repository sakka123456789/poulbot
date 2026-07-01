# PoulBot 🐔🤖 — Autonomous Poultry-House Monitoring Robot

> An end-to-end autonomous robot that navigates a poultry house on its own, detects sick birds and obstacles in real time, and reasons about the situation through an intelligent LLM agent — all controlled from a single mobile app.

**Tech:** ROS 2 Humble · PPO (Reinforcement Learning) · YOLOv11s · LLM Agent · RANSAC–Kalman · Unitree 4D LiDAR L2 · NVIDIA Jetson Xavier NX · Ignition Gazebo · Flutter · Flask

---

## 🌍 English | [Français](#-français)

### Overview

Checking thousands of birds by hand is slow, tiring, and error-prone. **PoulBot** hands this routine task to an autonomous robot that combines three complementary kinds of AI:

- **Navigate** — a Reinforcement Learning agent (PPO) follows the feeder lines on its own.
- **Detect** — two YOLOv11s models spot sick birds and obstacles in real time.
- **Reason** — an LLM agent turns raw detections into clear guidance and safe actions.

The navigation was trained and validated in **simulation** (Ignition Gazebo) and then deployed on the **real robot** with no retraining, thanks to a stable sim-to-real pipeline.

### System Architecture

```
Sensors (LiDAR + Camera)
        │
        ├── LiDAR ─► RANSAC + Kalman ─► PPO Agent ─► motion (navigation)
        └── Camera ─► YOLOv11s (disease + obstacle) ─► detections
                                   │
                        ROS 2  +  Flask backend  ◄──►  PoulBot LLM Agent
                                   │
                          Flutter app (PoulBot Monitor)  ◄──►  Farmer
```

### Repository Structure

```
poulbot/
├── rl_navigation/   # PPO navigation: Gymnasium env, RANSAC–Kalman, ROS 2 nodes, training
├── detection/       # Two YOLOv11s models (disease + obstacle), training & inference
├── agent/           # Flask backend + LLM agent (system prompt, intents, JSON output)
└── app/             # Flutter mobile application (PoulBot Monitor)
```

### Tech Stack

| Area          | Technologies                                             |
|---------------|----------------------------------------------------------|
| Navigation    | PPO (Stable-Baselines3), Gymnasium, RANSAC–Kalman        |
| Detection     | YOLOv11s (Ultralytics), Roboflow, TensorRT               |
| Agent         | LLM, Flask, strict JSON intents                          |
| Robotics      | ROS 2 Humble, RViz2, Ignition Gazebo                     |
| Hardware      | NVIDIA Jetson Xavier NX, Unitree 4D LiDAR L2, camera     |
| Mobile app    | Flutter, WebSocket (rosbridge)                           |

### 📦 Models & Datasets

Trained models (`*.pt`, `*.zip`), checkpoints, and datasets are **not stored in this repository** due to GitHub's file-size limits (100 MB per file). They are hosted externally:

➡️ **Download models & datasets:** [Google Drive](ADD_YOUR_LINK_HERE)

Once downloaded, place the files back into their module folders (`rl_navigation/models/`, `detection/models/`, `detection/datasets/`).

### 🚀 Getting Started

Clone the repository:

```bash
git clone https://github.com/sakka123456789/poulbot.git
cd poulbot
```

Install the Python dependencies:

```bash
pip install -r requirements.txt
```

Each module runs on its own:

- **Navigation** — build the ROS 2 workspace in `rl_navigation/ros2/`, then launch the PPO node.
- **Detection** — run the YOLO inference scripts in `detection/`.
- **Agent** — start the Flask backend in `agent/` (`api_complete.py`).
- **App** — open `app/poulerie_app/` in Flutter and run it.

### 📊 Results

- **Navigation:** more than 80 % of the time in the green (safe) zone in simulation, ~80 % on the real robot.
- **Sim-to-real:** deployed on the real robot with no retraining.
- **Disease model:** 13 classes, mAP50 = 0.654 (early-alert decision support).
- **Obstacle model:** 11 classes, person detection as top safety priority.
- **Real-time inference:** ~90 FPS on the Jetson Xavier NX (TensorRT).

---

## 🇫🇷 Français

### Aperçu

Vérifier des milliers de poules à la main est long, fatigant et source d'erreurs. **PoulBot** confie cette tâche répétitive à un robot autonome qui combine trois intelligences complémentaires :

- **Naviguer** — un agent d'apprentissage par renforcement (PPO) suit seul les lignes d'alimentation.
- **Détecter** — deux modèles YOLOv11s repèrent les oiseaux malades et les obstacles en temps réel.
- **Raisonner** — un agent LLM transforme les détections brutes en conseils clairs et en actions sûres.

La navigation a été entraînée et validée en **simulation** (Ignition Gazebo), puis déployée sur le **robot réel** sans réentraînement, grâce à un pipeline sim-to-real stable.

### Architecture du système

```
Capteurs (LiDAR + Caméra)
        │
        ├── LiDAR ─► RANSAC + Kalman ─► Agent PPO ─► déplacement (navigation)
        └── Caméra ─► YOLOv11s (maladie + obstacle) ─► détections
                                   │
                        ROS 2  +  backend Flask  ◄──►  Agent LLM PoulBot
                                   │
                        Application Flutter (PoulBot Monitor)  ◄──►  Éleveur
```

### Structure du dépôt

```
poulbot/
├── rl_navigation/   # Navigation PPO : env. Gymnasium, RANSAC–Kalman, nœuds ROS 2, entraînement
├── detection/       # Deux modèles YOLOv11s (maladie + obstacle), entraînement & inférence
├── agent/           # Backend Flask + agent LLM (system prompt, intents, sortie JSON)
└── app/             # Application mobile Flutter (PoulBot Monitor)
```

### 📦 Modèles & Datasets

Les modèles entraînés (`*.pt`, `*.zip`), les checkpoints et les datasets **ne sont pas inclus dans ce dépôt** en raison des limites de taille de GitHub (100 Mo par fichier). Ils sont hébergés en externe :

➡️ **Télécharger les modèles & datasets :** [Google Drive](ADD_YOUR_LINK_HERE)

Après téléchargement, replace les fichiers dans les dossiers de chaque module (`rl_navigation/models/`, `detection/models/`, `detection/datasets/`).

### 📊 Résultats

- **Navigation :** plus de 80 % du temps en zone verte (sûre) en simulation, ~80 % sur le robot réel.
- **Sim-to-real :** déployé sur le robot réel sans réentraînement.
- **Modèle maladie :** 13 classes, mAP50 = 0,654 (aide à la décision, alerte précoce).
- **Modèle obstacle :** 11 classes, la détection de personne comme priorité de sécurité.
- **Inférence temps réel :** ~90 FPS sur le Jetson Xavier NX (TensorRT).

---

## 👤 Author

**Mohamed Amine SAKKA** — Industrial Computing Engineer, ENET'Com Sfax
Final-Year Project (PFE) carried out at **Novel-Ti**, Sfax — 2026.

📧 mohamedaminesakka28@gmail.com
🔗 [LinkedIn](https://www.linkedin.com/in/mohamed-amine-sakka-)
