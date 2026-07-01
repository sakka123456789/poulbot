#!/usr/bin/env python3
"""Visualisation YOLO précis + légende Claude lisible."""

from pathlib import Path
import cv2
import sys
import base64
import json
import os
from ultralytics import YOLO
import anthropic
import re

ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
if not ANTHROPIC_API_KEY:
    try:
        with open('/home/msi/farm_ai_obstacles.py', 'r') as f:
            content = f.read()
        match = re.search(r'ANTHROPIC_API_KEY\s*=\s*"([^"]+)"', content)
        if match:
            ANTHROPIC_API_KEY = match.group(1)
    except:
        pass

if not ANTHROPIC_API_KEY:
    print("❌ Clé API non trouvée")
    exit(1)

MODEL_PATH = Path.home() / "runs/detect/obstacles_detection_v3/weights/best.pt"

if len(sys.argv) < 2:
    print("Usage: python3 ~/visualiser_complete.py /chemin/image.jpg")
    exit(1)

IMAGE_PATH = Path(sys.argv[1]).expanduser()
print(f"📸 Image : {IMAGE_PATH}\n")

img = cv2.imread(str(IMAGE_PATH))
img_h, img_w = img.shape[:2]

# Créer une zone de légende à droite (300px de large)
LEGEND_WIDTH = 350
canvas = cv2.copyMakeBorder(img, 0, 0, 0, LEGEND_WIDTH,
                             cv2.BORDER_CONSTANT, value=(40, 40, 40))

# ─── YOLO ────────────────────────────────────
print("="*50)
print("🔍 YOLO v3 (détections précises)")
print("="*50)

model = YOLO(str(MODEL_PATH))
results = model.predict(img, conf=0.25, verbose=False)[0]

yolo_objects = []
yolo_class_names = []

if results.boxes is not None:
    for box in results.boxes:
        x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
        cls_id = int(box.cls[0])
        conf = float(box.conf[0])
        class_name = model.names[cls_id]
        
        yolo_objects.append({
            'class': class_name, 'conf': conf, 'box': (x1, y1, x2, y2)
        })
        yolo_class_names.append(class_name.lower())
        
        # Rectangle BLEU épais pour YOLO
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (255, 50, 50), 3)
        label = f"{class_name} {conf:.0%}"
        (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        label_y = y1 - 8 if y1 > 25 else y2 + 20
        cv2.rectangle(canvas, (x1, label_y - lh - 4),
                     (x1 + lw + 8, label_y + 4), (255, 50, 50), -1)
        cv2.putText(canvas, label, (x1 + 4, label_y),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        
        print(f"  🔵 {class_name} | {conf:.0%}")

# ─── Claude (analyse texte uniquement) ─────────────
print(f"\n{'='*50}")
print("🧠 Claude (analyse contextuelle)")
print("="*50)

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
ext = str(IMAGE_PATH).split(".")[-1].lower()
media_type = "image/jpeg" if ext in ["jpg", "jpeg"] else "image/png"

with open(IMAGE_PATH, "rb") as f:
    img_base64 = base64.b64encode(f.read()).decode("utf-8")

contexte = f"YOLO a déjà détecté : {', '.join([o['class'] for o in yolo_objects]) if yolo_objects else 'rien'}"

prompt = f"""Tu es un expert en analyse d'images de poulailler. RÉPONDS UNIQUEMENT EN JSON.

DÉJÀ DÉTECTÉ par YOLO : {contexte}

INSTRUCTIONS :
1. Identifie les obstacles que YOLO n'a PAS détectés.
2. Pour chaque type d'obstacle, donne le NOMBRE et la POSITION GLOBALE.
3. Exemples : "5 mangeoires au centre", "ligne de pipettes en haut"
4. Décide action robot.

FORMAT JSON :
{{
  "obstacles_detectes": [
    {{"nom": "mangeoire", "nombre": 5, "position": "centre", "distance": "moyen"}},
    {{"nom": "pipette", "nombre": 8, "position": "haut", "distance": "loin"}}
  ],
  "action": "AVANCER/GAUCHE/DROITE/RECULER/STOP",
  "explication": "raison courte (1 phrase)"
}}"""

claude_obstacles = []
action = "?"
explication = ""

try:
    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=1500,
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
    claude_result = json.loads(clean)
    
    for obs in claude_result.get('obstacles_detectes', []):
        if obs['nom'].lower() not in yolo_class_names:
            claude_obstacles.append(obs)
            print(f"  🟢 {obs['nombre']}x {obs['nom']} | {obs.get('position', '?')}")
    
    action = claude_result.get('action', '?')
    explication = claude_result.get('explication', '')
    print(f"\n  🎯 ACTION : {action}")
    print(f"  💭 {explication}")

except Exception as e:
    print(f"❌ Erreur Claude : {e}")

# ─── Construire la légende sur le côté droit ───────
legend_x = img_w + 15
y_pos = 30

# Titre
cv2.putText(canvas, "ANALYSE HYBRIDE", (legend_x, y_pos),
           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
y_pos += 35

cv2.line(canvas, (legend_x, y_pos), (img_w + LEGEND_WIDTH - 15, y_pos),
        (200, 200, 200), 1)
y_pos += 25

# Section YOLO
cv2.putText(canvas, "YOLO v3 (precis)", (legend_x, y_pos),
           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 100, 100), 2)
y_pos += 25

for obj in yolo_objects:
    text = f"  - {obj['class']} ({obj['conf']:.0%})"
    cv2.putText(canvas, text, (legend_x, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    y_pos += 22

y_pos += 10

# Section Claude
cv2.putText(canvas, "Claude (contextuel)", (legend_x, y_pos),
           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 255, 100), 2)
y_pos += 25

for obs in claude_obstacles:
    nb = obs.get('nombre', 1)
    pos = obs.get('position', '?')
    text = f"  - {nb}x {obs['nom']}"
    cv2.putText(canvas, text, (legend_x, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    y_pos += 18
    text2 = f"     ({pos})"
    cv2.putText(canvas, text2, (legend_x, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
    y_pos += 24

y_pos += 15
cv2.line(canvas, (legend_x, y_pos), (img_w + LEGEND_WIDTH - 15, y_pos),
        (200, 200, 200), 1)
y_pos += 30

# Section Action
cv2.putText(canvas, "DECISION ROBOT", (legend_x, y_pos),
           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
y_pos += 35

action_color = {
    "AVANCER": (0, 255, 0),
    "GAUCHE": (0, 165, 255),
    "DROITE": (0, 165, 255),
    "RECULER": (0, 100, 255),
    "STOP": (0, 0, 255)
}.get(action, (255, 255, 255))

cv2.putText(canvas, action, (legend_x + 20, y_pos),
           cv2.FONT_HERSHEY_SIMPLEX, 1.2, action_color, 3)
y_pos += 40

# Explication wrappée
words = explication.split()
line = ""
for word in words:
    test_line = line + " " + word if line else word
    (tw, _), _ = cv2.getTextSize(test_line, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
    if tw > LEGEND_WIDTH - 30:
        cv2.putText(canvas, line, (legend_x, y_pos),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
        y_pos += 18
        line = word
    else:
        line = test_line
if line:
    cv2.putText(canvas, line, (legend_x, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

# Bandeau d'info en haut de l'image
total_obs = len(yolo_objects) + sum(o.get('nombre', 1) for o in claude_obstacles)
info = f"Total obstacles: {total_obs} (YOLO: {len(yolo_objects)} + Claude: ~{sum(o.get('nombre', 1) for o in claude_obstacles)})"
cv2.rectangle(canvas, (0, 0), (img_w, 30), (0, 0, 0), -1)
cv2.putText(canvas, info, (10, 22),
           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

# Sauvegarder
output = Path.home() / "complete_result.jpg"
cv2.imwrite(str(output), canvas)

print(f"\n💾 Image : {output}")
print(f"   xdg-open {output}")
