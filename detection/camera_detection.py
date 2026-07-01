import subprocess, os, time
from ultralytics import YOLO
from collections import Counter

model_cls = YOLO('/home/msi/runs/classify/classifier_v2/weights/best.pt')
model_id  = YOLO('/home/msi/runs/classify/disease_identifier/weights/best.pt')

SEUIL   = 0.50
N_VOTES = 5

print("Détection active avec vote — Ctrl+C pour arrêter")

i     = 0
votes = []

try:
    while True:
        img_path = f'/tmp/frame_{i}.jpg'
        subprocess.run([
            'ffmpeg', '-y', '-f', 'v4l2',
            '-video_size', '1280x720',
            '-i', '/dev/video2',
            '-frames:v', '1',
            '-loglevel', 'quiet',
            img_path
        ])

        if not os.path.exists(img_path):
            i += 1
            continue

        r1     = model_cls(img_path, verbose=False)
        top1_c = r1[0].names[r1[0].probs.top1]
        conf1  = float(r1[0].probs.top1conf)

        if conf1 < SEUIL:
            print(f"Frame {i:04d} : incertain {conf1*100:.1f}%", end='\r')
            i += 1
            time.sleep(0.3)
            continue

        if top1_c != 'healthy':
            r2     = model_id(img_path, verbose=False)
            top1_d = r2[0].names[r2[0].probs.top1]
            conf2  = float(r2[0].probs.top1conf)
            if conf2 >= SEUIL:
                votes.append(top1_d)
                print(f"Frame {i:04d} : vote {top1_d} ({conf2*100:.1f}%)", end='\r')
        else:
            votes.append('healthy')
            print(f"Frame {i:04d} : vote healthy ({conf1*100:.1f}%)", end='\r')

        if len(votes) >= N_VOTES:
            decision = Counter(votes).most_common(1)[0][0]
            count    = Counter(votes).most_common(1)[0][1]

            print(f"\n{'='*45}")
            if decision == 'healthy':
                print(f"✅ RÉSULTAT FINAL : SAINE")
                print(f"   Confirmé : {count}/{N_VOTES} frames")
            else:
                maladie = decision.split('_')[0]
                stade   = decision.split('_')[1] if '_' in decision else ''
                print(f"🚨 RÉSULTAT FINAL : {maladie} stade {stade}")
                print(f"   Confirmé : {count}/{N_VOTES} frames")
            print(f"{'='*45}")
            votes = []

        i += 1
        time.sleep(0.3)

except KeyboardInterrupt:
    print(f"\nArrêté — {i} frames analysées")
