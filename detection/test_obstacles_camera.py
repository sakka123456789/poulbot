#!/usr/bin/env python3
"""Test du modèle YOLOv11 obstacles avec caméra USB."""

from pathlib import Path
import cv2
from ultralytics import YOLO

# ─── Configuration ──────────────────────────────────────────
MODEL_PATH = Path.home() / "runs/detect/obstacles_detection_v3/weights/best.pt"
CAMERA_INDEX = 2  # ⚠️ Change selon ta caméra (0, 1, 2...)
CONF_THRESHOLD = 0.4

# Stratégie d'évitement par classe (pour ton robot)
PRIORITY_CLASSES = {
    'chauffage': 'CRITICAL',     # ⚠️ Risque brûlure
    'escalier': 'CRITICAL',      # ⚠️ Risque chute
    'robinet': 'HIGH',           # Eau
    'mangeoire': 'HIGH',
    'Tremie': 'HIGH',
    'separation': 'HIGH',
    'tuyau': 'HIGH',
    'Moteur': 'HIGH',
    'Ventilateur': 'MEDIUM',
    'pipette': 'MEDIUM',
    'seau': 'MEDIUM',
}

COLORS = {
    'CRITICAL': (0, 0, 255),      # Rouge
    'HIGH': (0, 100, 255),        # Orange
    'MEDIUM': (0, 200, 255),      # Jaune
    'LOW': (128, 128, 128),       # Gris
}

# ─── Chargement modèle ──────────────────────────────────────
print(f"🔍 Chargement YOLOv11 : {MODEL_PATH}")
if not MODEL_PATH.exists():
    print(f"❌ Modèle introuvable !")
    exit(1)

model = YOLO(str(MODEL_PATH))
print(f"✅ Modèle chargé ({len(model.names)} classes)")

print(f"\n📋 Classes du modèle :")
for idx, name in sorted(model.names.items()):
    priority = PRIORITY_CLASSES.get(name, 'LOW')
    marker = "⭐" if priority == "CRITICAL" else "  "
    print(f"   {marker} {idx:2d}: {name:30s} [{priority}]")

# ─── Caméra ─────────────────────────────────────────────────
print(f"\n🎥 Ouverture caméra (index={CAMERA_INDEX})...")
cap = cv2.VideoCapture(CAMERA_INDEX)
if not cap.isOpened():
    print(f"❌ Caméra index {CAMERA_INDEX} introuvable !")
    print(f"   Essaie un autre index (0, 1, 2...) en éditant le fichier")
    exit(1)

print("✅ Caméra ouverte")
print("\n" + "=" * 50)
print("Contrôles :")
print("  q = quitter")
print("  s = sauvegarder une capture")
print("  + = augmenter la confiance")
print("  - = diminuer la confiance")
print("=" * 50 + "\n")

frame_count = 0
conf = CONF_THRESHOLD

while True:
    ret, frame = cap.read()
    if not ret:
        print("❌ Erreur lecture")
        break

    frame_count += 1

    # Inférence YOLO
    results = model.predict(frame, conf=conf, verbose=False)[0]
    counts = {'CRITICAL': 0, 'HIGH': 0, 'MEDIUM': 0, 'LOW': 0}

    if results.boxes is not None:
        for box in results.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            cls_id = int(box.cls[0])
            score = float(box.conf[0])
            class_name = model.names[cls_id]

            priority = PRIORITY_CLASSES.get(class_name, 'LOW')
            color = COLORS[priority]
            counts[priority] += 1

            thickness = 3 if priority in ['CRITICAL', 'HIGH'] else 1

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
            label = f"{class_name} {score:.0%}"
            cv2.putText(frame, label, (x1, max(y1 - 8, 20)),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    # Bandeau d'info en haut
    info = (
        f"Frame:{frame_count} Conf:{conf:.2f} | "
        f"CRIT:{counts['CRITICAL']} HIGH:{counts['HIGH']} "
        f"MED:{counts['MEDIUM']} LOW:{counts['LOW']}"
    )
    cv2.rectangle(frame, (0, 0), (frame.shape[1], 30), (0, 0, 0), -1)
    cv2.putText(frame, info, (10, 20),
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    cv2.imshow("Obstacles YOLOv11 - PoulBot", frame)

    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    elif key == ord('s'):
        fn = f"obstacle_capture_{frame_count}.jpg"
        cv2.imwrite(fn, frame)
        print(f"💾 Sauvegardé : {fn}")
    elif key == ord('+') or key == ord('='):
        conf = min(conf + 0.05, 1.0)
        print(f"⬆️  Conf : {conf:.2f}")
    elif key == ord('-'):
        conf = max(conf - 0.05, 0.1)
        print(f"⬇️  Conf : {conf:.2f}")

cap.release()
cv2.destroyAllWindows()
print(f"\n✅ Test terminé ({frame_count} frames)")
