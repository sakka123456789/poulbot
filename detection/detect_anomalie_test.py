from ultralytics import YOLO
import cv2

# ===== MODE TEST : valeur injectée pour vérifier le pipeline =====
# Mets FORCE_CLASS = None pour revenir au vrai diagnostic du modèle.
FORCE_CLASS = "Newcastle_Severe"
FORCE_CONF  = 91.0
# =================================================================

DETECTOR   = '/home/msi/runs/detect/chicken_detection/weights/best.pt'
IDENTIFIER = '/home/msi/runs/classify/disease_identifier/weights/best.pt'
IMG        = '/home/msi/Téléchargements/image3.jpeg'
OUT        = '/home/msi/resultat_test.jpg'

detector   = YOLO(DETECTOR)
identifier = YOLO(IDENTIFIER)

img = cv2.imread(IMG)
if img is None:
    raise SystemExit(f"Image introuvable : {IMG}")

print("=" * 50)
print("🐔 Étape 1 — Détection des poulets...")
det = detector(IMG, conf=0.4, verbose=False)[0]
print(f"   → {len(det.boxes)} poulet(s) détecté(s)")
print("🔬 Étape 2 — Analyse des anomalies...")
if FORCE_CLASS:
    print("   ⚠️  [MODE TEST — résultat forcé, ce n'est PAS la prédiction du modèle]")
print("=" * 50)
print("   RÉSULTAT FINAL")
print("=" * 50)

for i, box in enumerate(det.boxes, start=1):
    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
    crop = img[y1:y2, x1:x2]
    if crop.size == 0:
        continue

    if FORCE_CLASS:
        top1, conf = FORCE_CLASS, FORCE_CONF
    else:
        r = identifier(crop, verbose=False)[0]
        top1 = r.names[r.probs.top1]
        conf = float(r.probs.top1conf) * 100

    print(f"\n   Poulet #{i}")
    print(f"   Diagnostic : {top1}" + ("   (forcé)" if FORCE_CLASS else ""))
    print(f"   Confiance  : {conf:.1f}%")

    label = f"[TEST] {top1} {conf:.0f}%" if FORCE_CLASS else f"#{i} {top1} {conf:.0f}%"
    cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 2)
    cv2.putText(img, label, (x1, max(15, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)

cv2.imwrite(OUT, img)
print(f"\n📁 Image (test) : {OUT}")
