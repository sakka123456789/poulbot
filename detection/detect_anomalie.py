
from ultralytics import YOLO

import cv2

DETECTOR   = '/home/msi/runs/detect/chicken_detection/weights/best.pt'

IDENTIFIER = '/home/msi/runs/classify/disease_identifier/weights/best.pt'

IMG        = '/home/msi/Téléchargements/image3.jpeg'

OUT        = '/home/msi/resultat_final.jpg'

detector   = YOLO(DETECTOR)

identifier = YOLO(IDENTIFIER)

img = cv2.imread(IMG)

if img is None:

    raise SystemExit(f"Image introuvable : {IMG}")

def statut(nom):

    nl = nom.lower()

    if 'heal' in nl or 'heat' in nl: return "✅ POULE SAINE"

    if 'early'    in nl:             return "⚠️  MALADIE PRÉCOCE — Surveillance recommandée"

    if 'moderate' in nl:             return "🟠 MALADIE MODÉRÉE — Traitement conseillé"

    if 'severe'   in nl:             return "🚨 MALADIE SÉVÈRE — Vétérinaire urgent !"

    return "ℹ️  À vérifier"

print("=" * 50)

print("🐔 Étape 1 — Détection des poulets...")

det = detector(IMG, conf=0.4, verbose=False)[0]

n = len(det.boxes)

print(f"   → {n} poulet(s) détecté(s)")

print("🔬 Étape 2 — Analyse des anomalies...")

print("=" * 50)

print("   RÉSULTAT FINAL")

print("=" * 50)

for i, box in enumerate(det.boxes, start=1):

    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())

    crop = img[y1:y2, x1:x2]

    if crop.size == 0:

        continue

    r     = identifier(crop, verbose=False)[0]

    probs = r.probs

    top1  = r.names[probs.top1]

    conf  = float(probs.top1conf) * 100

    print(f"\n   Poulet #{i}")

    print(f"   Diagnostic : {top1}")

    print(f"   Confiance  : {conf:.1f}%")

    print(f"   Statut     : {statut(top1)}")

    print(f"   Top 3 :")

    for idx in probs.top5[:3]:

        nom = r.names[int(idx)]

        p   = float(probs.data[int(idx)]) * 100

        bar = "█" * int(p / 5)

        print(f"      {nom:22s} : {p:5.1f}% {bar}")

    nl    = top1.lower()

    sain  = ('heal' in nl) or ('heat' in nl)

    color = (0, 180, 0) if sain else (0, 0, 255)

    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

    cv2.putText(img, f"#{i} {top1} {conf:.0f}%", (x1, max(15, y1 - 8)),

                cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

cv2.imwrite(OUT, img)

print("\n" + "=" * 50)

print(f"📁 Image annotée : {OUT}")

print("=" * 50)

