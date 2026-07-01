#!/usr/bin/env python3
"""
Filtre le dataset pour garder les 11 classes utiles au robot.
Supprime : doublons + équipements fixes + objets non pertinents + classes faibles.
"""

import shutil
import random
from pathlib import Path
from collections import defaultdict

random.seed(42)

# ─── Configuration ────────────────────────────────
SOURCE_DIR = Path.home() / "dataset_obstacles"
OUTPUT_DIR = Path.home() / "dataset_obstacles_clean"

# 11 classes SOLIDES (≥13 images chacune)
KEEP_CLASSES_ORIGINAL = {
    0:  'Moteur',         # 257 images
    2:  'Tremie',         # 569 images
    3:  'Ventilateur',    # 432 images
    12: 'chauffage',      # ⭐ CRITICAL - 75 images
    13: 'escalier',       # ⭐ CRITICAL - 18 images
    17: 'mangeoire',      # HIGH - 33 images
    23: 'pipette',        # 231 images
    27: 'robinet',        # ⭐ HIGH - 48 images
    32: 'seau',           # 210 images
    33: 'separation',     # 13 images
    40: 'tuyau',          # HIGH - 51 images
}

# Mapping ancien_id → nouveau_id
sorted_old_ids = sorted(KEEP_CLASSES_ORIGINAL.keys())
OLD_TO_NEW = {old: new for new, old in enumerate(sorted_old_ids)}
NEW_NAMES = [KEEP_CLASSES_ORIGINAL[old] for old in sorted_old_ids]

print("=" * 60)
print("🔧 FILTRAGE DU DATASET - 41 → 11 classes SOLIDES")
print("=" * 60)
print(f"\n📋 {len(KEEP_CLASSES_ORIGINAL)} classes conservées :")
for new_id, old_id in enumerate(sorted_old_ids):
    name = KEEP_CLASSES_ORIGINAL[old_id]
    marker = "⭐" if name in ['chauffage', 'escalier', 'robinet'] else "  "
    print(f"   {marker} {new_id:2d}: {name:30s} (était {old_id})")

print(f"\n❌ Classes supprimées : 30 classes")
print("   - Classes avec données insuffisantes (<13 images)")
print("   - Doublons : temie, tremiie")
print("   - Équipements fixes : Peson, balance, regulateur")
print("   - Non pertinents : roue de voiture, sea, canon")

# ─── Étape 1 : Collecter et filtrer ────────────────
print(f"\n📦 Analyse des images sources...")

valid_pairs = []

for split in ['train', 'valid', 'test']:
    img_dir = SOURCE_DIR / split / 'images'
    lbl_dir = SOURCE_DIR / split / 'labels'
    if not img_dir.exists():
        continue
    for img_path in img_dir.glob('*.*'):
        if img_path.suffix.lower() not in ['.jpg', '.jpeg', '.png']:
            continue
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        if not lbl_path.exists():
            continue

        new_lines = []
        with open(lbl_path, 'r') as f:
            for line in f:
                parts = line.strip().split()
                if not parts:
                    continue
                old_id = int(parts[0])
                if old_id in OLD_TO_NEW:
                    new_id = OLD_TO_NEW[old_id]
                    new_line = f"{new_id} " + " ".join(parts[1:])
                    new_lines.append(new_line)
        if new_lines:
            valid_pairs.append((img_path, lbl_path, new_lines))

print(f"✅ {len(valid_pairs)} images conservées")

# ─── Statistiques ──────────────────────────────────
print(f"\n📊 Distribution des classes :")
class_counts = defaultdict(int)
for _, _, new_lines in valid_pairs:
    classes = set(int(line.split()[0]) for line in new_lines)
    for c in classes:
        class_counts[c] += 1

for new_id in sorted(class_counts.keys()):
    name = NEW_NAMES[new_id]
    count = class_counts[new_id]
    bar = "█" * min(40, count // 20)
    quality = "✅" if count >= 30 else ("🟡" if count >= 10 else "⚠️ ")
    print(f"   {quality} {new_id:2d} {name:30s} : {count:4d} {bar}")

# ─── Split 80/15/5 ─────────────────────────────────
print(f"\n🎲 Split 80/15/5...")
random.shuffle(valid_pairs)
n = len(valid_pairs)
n_train = int(n * 0.80)
n_valid = int(n * 0.15)

train = valid_pairs[:n_train]
valid = valid_pairs[n_train:n_train + n_valid]
test = valid_pairs[n_train + n_valid:]

print(f"   Train : {len(train)} images")
print(f"   Valid : {len(valid)} images")
print(f"   Test  : {len(test)} images")

# ─── Création structure ────────────────────────────
print(f"\n📁 Création du nouveau dataset...")
if OUTPUT_DIR.exists():
    shutil.rmtree(OUTPUT_DIR)
for s in ['train', 'valid', 'test']:
    (OUTPUT_DIR / s / 'images').mkdir(parents=True)
    (OUTPUT_DIR / s / 'labels').mkdir(parents=True)

def write_split(pairs, split_name):
    for img, lbl, new_lines in pairs:
        shutil.copy(img, OUTPUT_DIR / split_name / 'images' / img.name)
        new_lbl = OUTPUT_DIR / split_name / 'labels' / lbl.name
        new_lbl.write_text("\n".join(new_lines) + "\n")

write_split(train, 'train')
write_split(valid, 'valid')
write_split(test, 'test')

# ─── data.yaml ─────────────────────────────────────
print(f"📝 Création du data.yaml...")
names_str = "['" + "', '".join(NEW_NAMES) + "']"
yaml_content = f"""train: {OUTPUT_DIR}/train/images
val: {OUTPUT_DIR}/valid/images
test: {OUTPUT_DIR}/test/images

nc: {len(NEW_NAMES)}
names: {names_str}
"""
(OUTPUT_DIR / 'data.yaml').write_text(yaml_content)

# ─── Vérification finale ───────────────────────────
print(f"\n📊 Distribution en validation :")
valid_classes = defaultdict(int)
for _, _, new_lines in valid:
    classes = set(int(line.split()[0]) for line in new_lines)
    for c in classes:
        valid_classes[c] += 1

n_in_valid = len(valid_classes)
print(f"   {n_in_valid}/{len(NEW_NAMES)} classes en validation")

if n_in_valid < len(NEW_NAMES):
    missing = set(range(len(NEW_NAMES))) - set(valid_classes.keys())
    missing_names = [NEW_NAMES[i] for i in missing]
    print(f"   ⚠️ Manquantes : {missing_names}")
else:
    print(f"   ✅ TOUTES les classes représentées !")

print("\n" + "=" * 60)
print(f"✅ Dataset nettoyé créé : {OUTPUT_DIR}")
print("=" * 60)
