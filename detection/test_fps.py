import cv2
import time

# Initialisation de la caméra
cap = cv2.VideoCapture(0)

# CONFIGURATION ESSENTIELLE POUR LA DS-U02
# On force le format MJPEG pour atteindre les 30 FPS en 1080p
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

print("Test en cours... Appuyez sur 'Q' pour arrêter.")

while True:
    t1 = time.time() # Temps avant la capture
    
    ret, frame = cap.read()
    if not ret:
        print("Erreur : Impossible de lire le flux.")
        break

    t2 = time.time() # Temps après la capture
    
    # Calcul des FPS
    # On calcule le temps qu'il a fallu pour UNE image
    delta = t2 - t1
    fps = 1 / delta if delta > 0 else 0

    # Affichage du texte sur la vidéo
    cv2.putText(frame, f"FPS: {int(fps)}", (50, 50), 
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    
    cv2.imshow('Verification Hikvision DS-U02', frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
