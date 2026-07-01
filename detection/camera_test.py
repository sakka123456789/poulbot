import cv2

def open_camera(index=0):
    cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        print(f"Erreur : Impossible d'ouvrir la caméra à l'index {index}")
        return

    while True:
        ret, frame = cap.read()
        if not ret: break
        
        cv2.imshow('Flux Camera USB', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    open_camera(0)
