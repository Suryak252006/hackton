"""
train_head_model.py — Interactive head model trainer for FacePlay.

Run this once before playing to train a personalised head-direction model.
The script opens your webcam and walks you through 5 recording sessions
(CENTER / LEFT / RIGHT / UP / DOWN). It then trains a RandomForestClassifier
and saves head_model.pkl.

Usage:
    python train_head_model.py
"""

import cv2
import mediapipe as mp
import numpy as np
import time
import sys

from head_model import HeadDirectionModel, LABELS, LABEL_TO_IDX

mp_face_mesh = mp.solutions.face_mesh

SESSIONS = [
    ('CENTER', 'Look straight at the camera. Hold perfectly still.',  4.0),
    ('LEFT',   'Slowly tilt your head to the LEFT (your left).',      4.0),
    ('RIGHT',  'Slowly tilt your head to the RIGHT (your right).',    4.0),
    ('UP',     'Tilt your head UPWARD — chin toward chest.',          4.0),
    ('DOWN',   'Tilt your head DOWNWARD — look slightly down.',       4.0),
]

SAMPLES_PER_SESSION = 80
SETTLE_TIME = 1.2   # seconds to skip at start of each session


def run_training():
    model = HeadDirectionModel()

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print('ERROR: Cannot open webcam.')
        sys.exit(1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    X_all = []
    y_all = []

    with mp_face_mesh.FaceMesh(
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ) as fm:

        for label, instruction, duration in SESSIONS:
            label_idx = LABEL_TO_IDX[label]
            samples_collected = 0
            start = time.time()

            print(f'\n[{label}] {instruction}')
            print(f'  Recording for {duration}s...')

            while time.time() - start < duration:
                ret, frame = cap.read()
                if not ret:
                    continue
                frame = cv2.flip(frame, 1)
                rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res   = fm.process(rgb)

                elapsed  = time.time() - start
                progress = elapsed / duration
                bar_w    = int(w * progress)

                # HUD
                overlay = frame.copy()
                cv2.rectangle(overlay, (0, 0), (w, h), (10, 10, 30), -1)
                cv2.addWeighted(overlay, 0.5, frame, 0.5, 0, frame)

                cv2.putText(frame, f'Training: {label}', (20, 45),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.0, (80, 220, 255), 2)
                cv2.putText(frame, instruction, (20, 85),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
                cv2.putText(frame, f'Samples: {samples_collected} / {SAMPLES_PER_SESSION}',
                            (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
                cv2.rectangle(frame, (20, h - 30), (20 + bar_w, h - 10), (50, 200, 120), -1)
                cv2.rectangle(frame, (20, h - 30), (w - 20, h - 10), (255, 255, 255), 1)

                if res.multi_face_landmarks and elapsed > SETTLE_TIME:
                    lm = res.multi_face_landmarks[0].landmark
                    feats = model._extract_features(lm)
                    X_all.append(feats)
                    y_all.append(label_idx)
                    samples_collected += 1
                    cv2.circle(frame, (w - 30, 30), 10, (0, 220, 0), -1)
                else:
                    cv2.circle(frame, (w - 30, 30), 10, (0, 60, 200), -1)

                cv2.imshow('FacePlay — Head Model Trainer', frame)
                if cv2.waitKey(1) & 0xFF == 27:
                    print('Cancelled.')
                    cap.release()
                    cv2.destroyAllWindows()
                    sys.exit(0)

            print(f'  Collected {samples_collected} samples for {label}.')
            # Brief pause
            cv2.waitKey(600)

    cap.release()
    cv2.destroyAllWindows()

    if not X_all:
        print('No samples collected — aborting.')
        sys.exit(1)

    print(f'\nTraining on {len(X_all)} total samples...')
    model.train(np.array(X_all), np.array(y_all))
    print('head_model.pkl saved. You can now run launcher.py.')


if __name__ == '__main__':
    run_training()
