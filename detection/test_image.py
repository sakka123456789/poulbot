#!/usr/bin/env python3
"""Test du modèle YOLOv11 sur une image fixe."""

from pathlib import Path
import cv2
import sys
from ultralytics import YOLO

MODEL_PATH = Path.home() / "runs/detect/obstacles_detection_v3/weights/best.pt"

if len(sys.argv) < 2:
    print("Usage: python3 ~/test_image.py /chemin/vers/image.jpg")
    exit(1)

IMAGE_PATH = Path(sys.argv[1]).expanduser()
print(f"📸 Image : {IMAGE_PATH}")

if not IMAGE_PATH.exists():
    print(f"❌ Image introuvable !")
    exit(1)

model = YOLO(str(MODEL_PATH))
img = cv2.imread(str(IMAGE_PATH))

if img is None:
    print(f"❌ Impossible de lire l'image")
    exit(1)

print(f"📐 Dimensions : {img.shape[1]}x{img.shape[0]}")

# Test avec confiance basse pour voir TOUT
print("\n🔮 Inférence (conf=0.15)...")
results = model.predict(img, conf=0.15, verbose=False)[0]

if results.boxes is not None and len(results.boxes) > 0:
    print(f"\n✅ {len(results.boxes)} objets détectés :\n")
    
    from collections import defaultdict
    counts = defaultdict(list)
    
    for box in results.boxes:
        cls_id = int(box.cls[0])
        conf = float(box.conf[0])
        x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
        class_name = model.names[cls_id]
        counts[class_name].append(conf)
        
        # Couleurs
        color_map = {
            'chauffage': (0, 0, 255),
            'escalier': (0, 0, 255),
            'robinet': (0, 100, 255),
            'mangeoire': (0, 100, 255),
            'Tremie': (0, 100, 255),
            'separation': (0, 100, 255),
            'tuyau': (0, 100, 255),
            'Moteur': (0, 100, 255),
            'pipette': (0, 200, 255),
        }
        color = color_map.get(class_name, (0, 200, 200))
        
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)
        label = f"{class_name} {conf:.0%}"
        cv2.putText(img, label, (x1, max(y1 - 10, 25)),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        
        print(f"   • {class_name:20s} : {conf:.0%}  [pos: {x1},{y1} -> {x2},{y2}]")
    
    print(f"\n📊 Récapitulatif :")
    for cls, confs in sorted(counts.items(), key=lambda x: -len(x[1])):
        avg = sum(confs) / len(confs)
        print(f"   • {cls:20s} : {len(confs)} occurrence(s), confiance moyenne {avg:.0%}")
    
    output = Path.home() / "test_result.jpg"
    cv2.imwrite(str(output), img)
    print(f"\n💾 Image annotée : {output}")
    print(f"   Ouvre-la avec : xdg-open ~/test_result.jpg")
else:
    print("\n⚠️ AUCUN objet détecté avec conf=0.15")
    print("   Le modèle ne reconnaît rien dans cette image")
