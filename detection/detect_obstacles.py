from ultralytics import YOLO
import cv2

MODEL = '/home/msi/runs/detect/obstacles_detection_v3/weights/best.pt'
IMG   = '/home/msi/test_obstacle.jpg'
OUT   = '/home/msi/resultat_obstacles.jpg'

model = YOLO(MODEL)
res = model(IMG, conf=0.4, verbose=False)[0]

print("=" * 50)
print("🚧 Détection d'obstacles")
print("=" * 50)
print(f"   → {len(res.boxes)} obstacle(s) détecté(s)\n")

for i, box in enumerate(res.boxes, start=1):
    nom  = res.names[int(box.cls)]
    conf = float(box.conf) * 100
    print(f"   {i}. {nom:18s} : {conf:5.1f}%")

annotated = res.plot()
cv2.imwrite(OUT, annotated)
print(f"\n📁 Image cadrée : {OUT}")
