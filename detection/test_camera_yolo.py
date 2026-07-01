#!/usr/bin/env python3
"""
Test direct du pipeline YOLO 2 étages sur le flux caméra USB.
Pas de ROS2, pas d'app, juste OpenCV + YOLO.

Touches :
  q = quitter
  s = sauvegarder le frame courant
"""

import cv2
from pathlib import Path
from ultralytics import YOLO

# ─── Configuration ──────────────────────────────────────────────────────────
CAMERA_DEVICE = 2          # Numéro de ta caméra USB (2 pour /dev/video2)
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

CHICKEN_MODEL_PATH = Path.home() / "runs/detect/chicken_detection/weights/best.pt"
DISEASE_MODEL_PATH = Path.home() / "runs/classify/disease_identifier/weights/best.pt"

CHICKEN_CONF = 0.15   # seuil bas pour détecter même si peu sûr
DISEASE_CONF = 0.2    # seuil bas pour afficher même si peu sûr

# ─── Chargement des modèles ─────────────────────────────────────────────────
print("Loading chicken detector...")
chicken_model = YOLO(str(CHICKEN_MODEL_PATH))
print("Loading disease identifier...")
disease_model = YOLO(str(DISEASE_MODEL_PATH))
print("Models loaded ✓")
print(f"Chicken classes: {chicken_model.names}")
print(f"Disease classes: {disease_model.names}")

# ─── Ouverture de la caméra ─────────────────────────────────────────────────
print(f"\nOpening camera /dev/video{CAMERA_DEVICE}...")
cap = cv2.VideoCapture(CAMERA_DEVICE)
if not cap.isOpened():
    print(f"ERROR: cannot open camera /dev/video{CAMERA_DEVICE}")
    exit(1)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
print(f"Camera opened. Resolution: {FRAME_WIDTH}x{FRAME_HEIGHT}")
print("\n═══ Starting live inference. Press 'q' to quit, 's' to save ═══\n")

frame_count = 0
save_count = 0

while True:
    ret, frame = cap.read()
    if not ret:
        print("ERROR: cannot read frame from camera")
        break

    frame_count += 1
    annotated = frame.copy()

    # ─── Étape 1 : détecter les poulets ─────────────────────────────────
    chicken_results = chicken_model.predict(
        frame, conf=CHICKEN_CONF, verbose=False
    )[0]
    boxes = chicken_results.boxes

    n_chickens = 0 if boxes is None else len(boxes)

    if n_chickens == 0:
        cv2.putText(
            annotated, "No chicken detected",
            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2
        )
        if frame_count % 30 == 0:
            print(f"Frame #{frame_count}: no chicken detected")

    else:
        # ─── Étape 2 : pour chaque poulet, classifier la maladie ────────
        chickens_info = []

        for i, box in enumerate(boxes):
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            chicken_conf = float(box.conf[0].cpu().numpy())

            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)

            if x2 - x1 < 20 or y2 - y1 < 20:
                continue

            chicken_crop = frame[y1:y2, x1:x2]

            # Classification maladie
            disease_results = disease_model.predict(chicken_crop, verbose=False)[0]
            probs = disease_results.probs

            if probs is None:
                continue

            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf.cpu().numpy())
            class_name = disease_model.names[top_idx]

            is_sick = not (class_name.lower().startswith("heal") or
                          class_name.lower().startswith("heat"))
            color = (0, 0, 255) if is_sick else (0, 255, 0)

            # Dessiner la boîte
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label = f"{class_name} {top_conf:.2f}"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
            cv2.rectangle(annotated, (x1, y1 - th - 10), (x1 + tw + 6, y1), color, -1)
            cv2.putText(
                annotated, label, (x1 + 3, y1 - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2
            )

            chickens_info.append((class_name, top_conf, is_sick))

        # Log dans le terminal
        if frame_count % 15 == 0:
            print(f"Frame #{frame_count}: {n_chickens} chicken(s):")
            for idx, (cls, conf, sick) in enumerate(chickens_info):
                marker = "SICK" if sick else "OK  "
                print(f"  [{marker}] #{idx+1}: {cls} ({conf:.2%})")

    # Afficher l'image
    cv2.imshow("PoulBot Pipeline Test - Press 'q' to quit", annotated)

    # Gestion des touches
    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    elif key == ord('s'):
        save_count += 1
        filename = f"/tmp/poulbot_frame_{save_count:03d}.jpg"
        cv2.imwrite(filename, annotated)
        print(f"Saved: {filename}")

cap.release()
cv2.destroyAllWindows()
print("\nDone.")
