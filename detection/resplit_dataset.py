#!/usr/bin/env python3
"""
Re-split du dataset obstacles avec une vraie validation.
Garde TOUTES les images (1888), juste redistribue 80/10/10.
"""

import shutil
import random
from pathlib import Path
from collections import defaultdict

random.seed(42)  # Pour reproductibilité

# ─── Configuration ────────────────────────────────
DATASET_DIR = Path.home() / "dataset_obstacles"
OUTPUT_DIR = Path.home() / "dataset_obstacles_split"
TRAIN_RATIO = 0.80
VALID_RATIO = 0.15
TEST_RATIO = 0.05

# ─── Étape 1 : Collecter toutes les images ────────
print("📦 Collecte des images existantes...")

all_pairs = []  # (image_path, label_path)

for split in ['train', 'valid', 'test']:
    img_dir = DATASET_DIR / split / 'images'
    lbl_dir = DATASET_DIR / split / 'labels'
    
    if not img_dir.exists():
        continue
    
    for img_path in img_dir.glob('*.*'):
        if img_path.suffix.lower() not in ['.jpg', '.jpeg', '.png']:
            continue
        
        # Trouver le label correspondant
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        if lbl_path.exists():
            all_pairs.append((img_path, lbl_path))

print(f"✅ {len(all_pairs)} paires image+label trouvées")

# ─── Étape 2 : Analyser la distribution des classes ─
print("\n📊 Analyse de la distribution des classes...")
class_counts = defaultdict(int)
images_per_class = defaultdict(list)

for img, lbl in all_pairs:
    classes_in_image = set()
    with open(lbl, 'r') as f:
        for line in f:
            parts = line.strip().split()
            if parts:
                cls_id = int(parts[0])
                classes_in_image.add(cls_id)
    
    for cls_id in classes_in_image:
        class_counts[cls_id] += 1
        images_per_class[cls_id].append((img, lbl))

print(f"   {len(class_counts)} classes différentes détectées")
print(f"   Top 5 classes les plus fréquentes :")
for cls_id, count in sorted(class_counts.items(), key=lambda x: -x[1])[:5]:
    print(f"     Classe {cls_id}: {count} images")
print(f"   Top 5 classes les moins fréquentes :")
for cls_id, count in sorted(class_counts.items(), key=lambda x: x[1])[:5]:
    print(f"     Classe {cls_id}: {count} images")

# ─── Étape 3 : Mélanger et split ──────────────────
print(f"\n🎲 Mélange et split {TRAIN_RATIO*100:.0f}/{VALID_RATIO*100:.0f}/{TEST_RATIO*100:.0f}...")
random.shuffle(all_pairs)

n = len(all_pairs)
n_train = int(n * TRAIN_RATIO)
n_valid = int(n * VALID_RATIO)

train_pairs = all_pairs[:n_train]
valid_pairs = all_pairs[n_train:n_train + n_valid]
test_pairs = all_pairs[n_train + n_valid:]

print(f"   Train : {len(train_pairs)} images")
print(f"   Valid : {len(valid_pairs)} images")
print(f"   Test  : {len(test_pairs)} images")

# ─── Étape 4 : Créer la nouvelle structure ────────
print("\n📁 Création de la nouvelle structure...")
if OUTPUT_DIR.exists():
    shutil.rmtree(OUTPUT_DIR)

for split in ['train', 'valid', 'test']:
    (OUTPUT_DIR / split / 'images').mkdir(parents=True)
    (OUTPUT_DIR / split / 'labels').mkdir(parents=True)

# ─── Étape 5 : Copier les fichiers ────────────────
print("📋 Copie des fichiers...")

def copy_pairs(pairs, split_name):
    for img, lbl in pairs:
        shutil.copy(img, OUTPUT_DIR / split_name / 'images' / img.name)
        shutil.copy(lbl, OUTPUT_DIR / split_name / 'labels' / lbl.name)

copy_pairs(train_pairs, 'train')
copy_pairs(valid_pairs, 'valid')
copy_pairs(test_pairs, 'test')

# ─── Étape 6 : Créer le data.yaml ─────────────────
print("📝 Création du data.yaml...")

# Récupérer la liste des noms depuis l'ancien yaml
old_yaml = (DATASET_DIR / 'data.yaml').read_text()
import re
match = re.search(r'names:\s*(\[.*?\])', old_yaml, re.DOTALL)
names_str = match.group(1) if match else "[]"

new_yaml = f"""train: {OUTPUT_DIR}/train/images
val: {OUTPUT_DIR}/valid/images
test: {OUTPUT_DIR}/test/images

nc: 41
names: {names_str}
"""

(OUTPUT_DIR / 'data.yaml').write_text(new_yaml)

# ─── Étape 7 : Vérifier la distribution ───────────
print("\n📊 Vérification de la distribution dans valid/...")

valid_class_counts = defaultdict(int)
for img, lbl in valid_pairs:
    classes_in_image = set()
    with open(lbl, 'r') as f:
        for line in f:
            parts = line.strip().split()
            if parts:
                classes_in_image.add(int(parts[0]))
    for cls_id in classes_in_image:
        valid_class_counts[cls_id] += 1

n_classes_in_valid = len(valid_class_counts)
print(f"   {n_classes_in_valid}/{len(class_counts)} classes représentées en validation")

if n_classes_in_valid < len(class_counts):
    missing = set(class_counts.keys()) - set(valid_class_counts.keys())
    print(f"   ⚠️ Classes manquantes en validation : {sorted(missing)}")

print("\n" + "=" * 50)
print(f"✅ Re-split terminé !")
print(f"📁 Nouveau dataset : {OUTPUT_DIR}")
print(f"\n🎯 Prochaine étape :")
print(f"   Pour valider le modèle existant :")
print(f"   python3 ~/validate_model.py")
print(f"\n   OU pour ré-entraîner avec ce dataset :")
print(f"   Modifie train_obstacles.py pour utiliser :")
print(f"   DATASET_YAML = Path.home() / 'dataset_obstacles_split' / 'data.yaml'")
