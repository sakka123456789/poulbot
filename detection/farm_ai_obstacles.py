#!/usr/bin/env python3
"""
FARM AI - Détection d'obstacles hybride YOLO + Claude
Adapté pour PoulBot Monitor
"""

import cv2
import base64
import json
import os
from pathlib import Path
import anthropic
from ultralytics import YOLO

# ─── Configuration ────────────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")  # ⚠️ METS TA CLÉ ICI

# ⭐ MODÈLE : choisir v1 (41 classes) ou v3 (11 classes)
USE_V3 = True  # True = v3 (11 classes solides), False = v1 (41 classes)

if USE_V3:
    YOLO_MODEL_PATH = str(Path.home() / "runs/detect/obstacles_detection_v3/weights/best.pt")
    YOLO_CLASSES = {
        0: "Moteur", 1: "Tremie", 2: "Ventilateur", 3: "chauffage",
        4: "escalier", 5: "mangeoire", 6: "pipette", 7: "robinet",
        8: "seau", 9: "separation", 10: "tuyau"
    }
else:
    YOLO_MODEL_PATH = str(Path.home() / "runs/detect/obstacles_detection_v1_41classes/weights/best.pt")
    YOLO_CLASSES = {
        0: "Moteur", 1: "Peson", 2: "Tremie", 3: "Ventilateur",
        4: "abreuvoir automatique", 5: "balance", 6: "balance de tri mobile",
        7: "baril", 8: "brouette", 9: "cage", 10: "caillebotis avicole",
        11: "canon", 12: "chauffage", 13: "escalier", 14: "filet attrape poulet",
        15: "foin", 16: "lampe", 17: "mangeoire", 18: "nid automatique",
        19: "nid manuelle", 20: "panier", 21: "pelle", 22: "perchoir",
        23: "pipette", 24: "plateau", 25: "poteau en bois", 26: "regulateur",
        27: "robinet", 28: "roue de la voiture", 29: "sac aliment",
        30: "sacs", 31: "sea", 32: "seau", 33: "separation",
        34: "souche", 35: "support de poteau", 36: "systeme d alimentation",
        37: "tas de bois", 38: "temie", 39: "tremiie", 40: "tuyau"
    }

CONFIDENCE_THRESHOLD = 0.4

# Toutes les classes sont des obstacles pour le robot
OBSTACLE_CLASSES = list(YOLO_CLASSES.values())


def analyser_avec_yolo(image_path):
    print("\n" + "="*50)
    print(f"🔍 PARTIE 1 : Analyse YOLO (modèle : {'v3' if USE_V3 else 'v1'})")
    print("="*50)
    
    model = YOLO(YOLO_MODEL_PATH)
    image = cv2.imread(image_path)
    if image is None:
        print("❌ Image non trouvée")
        return [], False, None, False
    
    results = model(image, conf=CONFIDENCE_THRESHOLD)
    obstacles_detectes = []
    yolo_utile = False
    seau_renverse = False

    for result in results:
        for box in result.boxes:
            class_id = int(box.cls[0])
            class_name = YOLO_CLASSES.get(class_id, "inconnu")
            confidence = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0])

            # Position horizontale
            img_width = image.shape[1]
            center_x = (x1 + x2) / 2
            if center_x < img_width / 3:
                position = "gauche"
            elif center_x > 2 * img_width / 3:
                position = "droite"
            else:
                position = "centre"

            # Distance estimée par taille
            box_area = (x2 - x1) * (y2 - y1)
            img_area = image.shape[0] * image.shape[1]
            ratio_area = box_area / img_area
            if ratio_area > 0.3:
                distance = "proche"
            elif ratio_area > 0.1:
                distance = "moyen"
            else:
                distance = "loin"

            # Détection seau renversé
            if class_name == "seau":
                width = x2 - x1
                height = y2 - y1
                ratio_forme = width / height if height > 0 else 0
                if ratio_forme > 1.2:
                    print(f"  🪣 YOLO: seau RENVERSÉ détecté (ratio={ratio_forme:.2f})")
                    seau_renverse = True
                    continue
                else:
                    print(f"  ✅ YOLO: seau NORMAL | {confidence:.0%} | {position} | {distance}")
            else:
                emoji = "⭐" if class_name in ['chauffage', 'escalier'] else "✅"
                print(f"  {emoji} YOLO: {class_name} | {confidence:.0%} | {position} | {distance}")

            if class_name in OBSTACLE_CLASSES:
                obstacles_detectes.append({
                    "nom": class_name,
                    "position": position,
                    "distance": distance,
                    "confiance": round(confidence, 2),
                    "source": "YOLO"
                })
                yolo_utile = True

    # Sauvegarder l'image annotée
    annotated = results[0].plot()
    output_path = Path.home() / "yolo_result.jpg"
    cv2.imwrite(str(output_path), annotated)
    print(f"\n  💾 Image YOLO annotée : {output_path}")

    if not yolo_utile:
        print("  ⚠️  YOLO n'a rien détecté → Claude va analyser")

    return obstacles_detectes, yolo_utile, image, seau_renverse


def analyser_avec_claude(image_path, obstacles_yolo=None, seau_renverse=False):
    print("\n" + "="*50)
    print("🧠 PARTIE 2 : Analyse Claude")
    print("="*50)
    
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    ext = image_path.split(".")[-1].lower()
    media_type = "image/jpeg" if ext in ["jpg", "jpeg"] else "image/png"
    
    with open(image_path, "rb") as f:
        img_base64 = base64.b64encode(f.read()).decode("utf-8")

    if obstacles_yolo:
        noms = [o["nom"] for o in obstacles_yolo]
        contexte = f"YOLO a détecté : {', '.join(noms)}. Complète si tu vois d'autres obstacles."
    else:
        contexte = "YOLO n'a rien détecté. Analyse complète requise."

    if seau_renverse:
        contexte += " ATTENTION: YOLO a détecté un seau potentiellement renversé. Confirme."

    prompt = f"""RÉPONDS UNIQUEMENT EN JSON. NE RAJOUTE PAS DE TEXTE.

CONTEXTE : Robot patrouilleur dans un poulailler de poulets de chair.
{contexte}

INSTRUCTIONS :
1. Identifie TOUS les obstacles visibles.
   Obstacles possibles : Moteur, Tremie, Ventilateur, mangeoire, pipette,
   robinet, separation, chauffage, seau, seau renversé, tuyau, escalier,
   panier, brouette, sac, autre.
2. Évalue position (gauche/centre/droite) et distance (proche/moyen/loin).
3. Ignore : Poulets, sol, mur.
4. DÉCISION robot :
   - Chemin libre → AVANCER
   - Obstacle au centre → GAUCHE ou DROITE
   - Obstacles des deux côtés → RECULER
   - Obstacle imminent → STOP
   - Chauffage ou escalier proche → STOP impératif

FORMAT JSON :
{{
  "obstacles": [
    {{"nom": "nom", "position": "gauche/centre/droite", "distance": "proche/moyen/loin"}}
  ],
  "action": "AVANCER/GAUCHE/DROITE/RECULER/STOP",
  "explication": "raison courte"
}}"""

    try:
        response = client.messages.create(
            model="claude-opus-4-5",
            max_tokens=500,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_base64}},
                    {"type": "text", "text": prompt}
                ]
            }]
        )
        result_text = response.content[0].text.strip()
        clean = result_text.replace("```json", "").replace("```", "").strip()
        print(f"  📝 Réponse Claude : {clean}")
        return json.loads(clean)
    except Exception as e:
        print(f"  ❌ ERREUR Claude : {e}")
        return None


def decision_finale(obstacles_yolo, resultat_claude):
    print("\n" + "="*50)
    print("🎯 DÉCISION FINALE")
    print("="*50)
    
    tous_obstacles = []
    
    if obstacles_yolo:
        for obs in obstacles_yolo:
            tous_obstacles.append(obs)
            print(f"  [YOLO]   {obs['nom']:25s} | {obs['position']:7s} | {obs['distance']}")
    
    if resultat_claude and resultat_claude.get("obstacles"):
        noms_yolo = [o["nom"].lower() for o in obstacles_yolo] if obstacles_yolo else []
        for obs in resultat_claude["obstacles"]:
            if obs["nom"].lower() not in noms_yolo:
                obs["source"] = "Claude"
                tous_obstacles.append(obs)
                print(f"  [Claude] {obs['nom']:25s} | {obs['position']:7s} | {obs['distance']}")
    
    if not tous_obstacles:
        print("  ✅ Aucun obstacle détecté → AVANCER")
    
    action = "STOP"
    explication = ""
    if resultat_claude:
        action = resultat_claude.get("action", "STOP")
        explication = resultat_claude.get("explication", "")
    
    # Code couleur pour l'action
    action_emoji = {
        "AVANCER": "✅",
        "GAUCHE": "↩️",
        "DROITE": "↪️",
        "RECULER": "⬇️",
        "STOP": "🛑"
    }
    emoji = action_emoji.get(action, "❓")
    
    print(f"\n  {emoji} ACTION FINALE : {action}")
    if explication:
        print(f"  💭 Explication   : {explication}")
    print("="*50)
    
    return action, tous_obstacles


def main(image_path=None):
    if image_path is None:
        # Image par défaut pour test
        image_path = "/home/msi/Téléchargements/ObjectDetection.v10i.yolov11/test/images/telechargement-_3__png.rf.8bbb00cb0da555afd429a6417d2c86bd.jpg"
    
    print("\n" + "🐔"*30)
    print("  FARM AI - Détection hybride YOLO + Claude")
    print("🐔"*30)
    print(f"\n📸 Image : {image_path}")
    
    obstacles_yolo, yolo_utile, image, seau_renverse = analyser_avec_yolo(image_path)
    resultat_claude = analyser_avec_claude(image_path, obstacles_yolo, seau_renverse)
    action, tous_obstacles = decision_finale(obstacles_yolo, resultat_claude)
    
    return action


if __name__ == '__main__':
    import sys
    img = sys.argv[1] if len(sys.argv) > 1 else None
    main(img)
