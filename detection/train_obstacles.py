#!/usr/bin/env python3
"""
Entraînement YOLOv11 v3 - 11 classes propres
Augmentations RAISONNABLES (pas trop agressives).

Dataset    : 11 classes solides (≥13 images chacune)
GPU        : NVIDIA RTX 4050 (6GB VRAM)
Modèle     : YOLOv11s
Durée      : 40-50 minutes
"""

from pathlib import Path
import sys
from ultralytics import YOLO

DATASET_YAML = Path.home() / "dataset_obstacles_clean" / "data.yaml"
BASE_MODEL = Path.home() / "yolo11s.pt"
OUTPUT_NAME = "obstacles_detection_v3"

# Paramètres d'entraînement
EPOCHS = 100         # Plus d'epochs pour bien apprendre
IMG_SIZE = 640
BATCH_SIZE = 16
PATIENCE = 30        # Plus de patience

print("=" * 60)
print("🚀 ENTRAÎNEMENT YOLOv11 v3 - Augmentations RAISONNABLES")
print("=" * 60)

import ultralytics
print(f"📦 Ultralytics : {ultralytics.__version__}")

if not DATASET_YAML.exists():
    print(f"❌ Dataset introuvable : {DATASET_YAML}")
    sys.exit(1)
print(f"✅ Dataset : {DATASET_YAML}")

if BASE_MODEL.exists():
    print(f"✅ YOLOv11s : {BASE_MODEL}")

print(f"\n🏋️  Démarrage entraînement YOLOv11s")
print(f"   • Epochs     : {EPOCHS}")
print(f"   • Image size : {IMG_SIZE}x{IMG_SIZE}")
print(f"   • Batch      : {BATCH_SIZE}")
print(f"   • Patience   : {PATIENCE}")
print(f"   • GPU        : RTX 4050")
print(f"   • Output     : ~/runs/detect/{OUTPUT_NAME}/")
print(f"   • Augmentation : RAISONNABLE (pas de flip vertical)")
print(f"\n⏳ Durée estimée : 45-60 minutes\n")

model = YOLO(str(BASE_MODEL))

results = model.train(
    data=str(DATASET_YAML),
    epochs=EPOCHS,
    imgsz=IMG_SIZE,
    batch=BATCH_SIZE,
    patience=PATIENCE,
    device=0,
    project=str(Path.home() / "runs" / "detect"),
    name=OUTPUT_NAME,
    exist_ok=True,
    save=True,
    save_period=20,
    cache=False,
    workers=4,
    verbose=True,
    plots=True,
    
    # ⭐ AUGMENTATIONS RAISONNABLES
    # On garde mosaic + flip horizontal (toujours utiles)
    # On supprime flip vertical (catastrophique pour mangeoire/chauffage)
    # On réduit rotation/scale (modéré)
    
    degrees=5.0,         # rotation ±5° seulement (au lieu de 15°)
    translate=0.1,       # translation 10% (au lieu de 20%)
    scale=0.3,           # zoom modéré (au lieu de 0.6)
    shear=0.0,           # PAS de cisaillement
    perspective=0.0,     # PAS de perspective
    flipud=0.0,          # ❌ PAS de flip vertical (catastrophique !)
    fliplr=0.5,          # ✅ Flip horizontal OK
    mosaic=1.0,          # ✅ Mosaic (utile)
    mixup=0.0,           # PAS de mixup (peut nuire)
    copy_paste=0.0,      # PAS de copy-paste
    hsv_h=0.015,         # variation teinte modérée
    hsv_s=0.7,           # saturation
    hsv_v=0.4,           # luminosité modérée
    
    # Optimiseur classique (qui marche bien pour YOLO)
    optimizer='SGD',     # SGD classique (mieux que AdamW pour YOLO)
    lr0=0.01,            # learning rate par défaut YOLO
    lrf=0.01,
    momentum=0.937,
    weight_decay=0.0005,
    warmup_epochs=3.0,
    cos_lr=False,        # Pas de cosine
)

print("\n" + "=" * 60)
print("✅ ENTRAÎNEMENT v3 TERMINÉ !")
print("=" * 60)

best = Path.home() / "runs" / "detect" / OUTPUT_NAME / "weights" / "best.pt"
print(f"\n📁 Modèle : {best}")
if best.exists():
    size = best.stat().st_size / (1024 * 1024)
    print(f"   Taille : {size:.1f} MB")

print(f"\n📊 Résultats : ~/runs/detect/{OUTPUT_NAME}/")

print(f"\n🎯 Pour tester avec caméra :")
print(f"   sed -i 's|obstacles_detection_v2_clean|{OUTPUT_NAME}|g' ~/test_obstacles_camera.py")
print(f"   sed -i 's|obstacles_detection_v2_clean|{OUTPUT_NAME}|g' ~/test_image.py")
print(f"   python3 ~/test_obstacles_camera.py")
