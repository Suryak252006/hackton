"""
head_model.py — Head Direction ML Model Wrapper
Uses MediaPipe face landmarks to classify head direction.
Falls back to geometric estimation if no trained model is available.
"""

import numpy as np
import os
import pickle

try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

LABELS = ['CENTER', 'LEFT', 'RIGHT', 'UP', 'DOWN']
LABEL_TO_IDX = {l: i for i, l in enumerate(LABELS)}

# Key MediaPipe face landmark indices
NOSE_TIP       = 4
LEFT_EYE_OUT   = 33
RIGHT_EYE_OUT  = 263
LEFT_EYE_IN    = 133
RIGHT_EYE_IN   = 362
CHIN           = 152
FOREHEAD       = 10
LEFT_CHEEK     = 234
RIGHT_CHEEK    = 454
NOSE_BASE      = 1
LEFT_CORNER    = 61
RIGHT_CORNER   = 291


class HeadDirectionModel:
    """Wraps a scikit-learn classifier for head-direction prediction.

    Usage:
        model = HeadDirectionModel()
        direction = model.predict(face_landmarks.landmark)  # returns 'LEFT' etc.

    Training (collect data then call):
        model.train(X, y)   # X = feature arrays, y = label indices
    """

    def __init__(self, model_path='head_model.pkl'):
        self.model_path = model_path
        self.classifier = None
        self.scaler = None
        self._load()

    # ------------------------------------------------------------------ #
    #  Feature Extraction                                                   #
    # ------------------------------------------------------------------ #

    def _extract_features(self, landmarks):
        def lm(i):
            return np.array([landmarks[i].x, landmarks[i].y, landmarks[i].z])

        nose    = lm(NOSE_TIP)
        l_eye   = lm(LEFT_EYE_OUT)
        r_eye   = lm(RIGHT_EYE_OUT)
        chin    = lm(CHIN)
        forehead= lm(FOREHEAD)
        l_cheek = lm(LEFT_CHEEK)
        r_cheek = lm(RIGHT_CHEEK)
        nose_b  = lm(NOSE_BASE)

        eye_cx  = (l_eye[0] + r_eye[0]) / 2
        eye_cy  = (l_eye[1] + r_eye[1]) / 2
        face_cx = (l_cheek[0] + r_cheek[0]) / 2
        face_cy = (chin[1] + forehead[1]) / 2

        face_w  = abs(l_cheek[0] - r_cheek[0]) + 1e-6
        face_h  = abs(chin[1] - forehead[1]) + 1e-6

        dx = nose[0] - eye_cx
        dy = nose[1] - eye_cy

        features = np.array([
            dx,                          # raw x offset
            dy,                          # raw y offset
            dx / face_w,                 # normalised x
            dy / face_h,                 # normalised y
            nose[2],                     # depth (z)
            nose_b[2],                   # nose-base depth
            face_w,                      # face width
            face_h,                      # face height
            chin[0] - forehead[0],       # horizontal tilt
            l_eye[0] - r_eye[0],         # eye span (mirrors when head turns)
            nose[0] - face_cx,           # nose vs face centre x
            nose[1] - face_cy,           # nose vs face centre y
        ], dtype=np.float32)
        return features

    # ------------------------------------------------------------------ #
    #  Prediction                                                           #
    # ------------------------------------------------------------------ #

    def predict(self, landmarks):
        """Return one of: 'CENTER', 'LEFT', 'RIGHT', 'UP', 'DOWN'."""
        if self.classifier is not None and self.scaler is not None:
            try:
                features = self._extract_features(landmarks).reshape(1, -1)
                fs = self.scaler.transform(features)
                idx = int(self.classifier.predict(fs)[0])
                return LABELS[idx]
            except Exception:
                pass
        return self._geometric(landmarks)

    def _geometric(self, landmarks):
        """Rule-based fallback when no trained model is available."""
        try:
            nose_x  = landmarks[NOSE_TIP].x
            nose_y  = landmarks[NOSE_TIP].y
            l_x     = landmarks[LEFT_EYE_OUT].x
            r_x     = landmarks[RIGHT_EYE_OUT].x
            eye_cx  = (l_x + r_x) / 2
            fore_y  = landmarks[FOREHEAD].y
            chin_y  = landmarks[CHIN].y
            face_cy = (fore_y + chin_y) / 2

            dx = nose_x - eye_cx
            dy = nose_y - face_cy

            THRESH_X = 0.027
            THRESH_Y = 0.035

            if abs(dx) > abs(dy):
                if dx > THRESH_X:
                    return 'LEFT'
                if dx < -THRESH_X:
                    return 'RIGHT'
            else:
                if dy < -THRESH_Y:
                    return 'UP'
                if dy > THRESH_Y:
                    return 'DOWN'
        except Exception:
            pass
        return 'CENTER'

    # ------------------------------------------------------------------ #
    #  Training                                                             #
    # ------------------------------------------------------------------ #

    def train(self, X, y):
        """Train the model.

        Parameters
        ----------
        X : list of feature arrays (from _extract_features)
        y : list of int label indices (use LABEL_TO_IDX)
        """
        if not SKLEARN_AVAILABLE:
            print('[HeadModel] scikit-learn not available — cannot train.')
            return False

        X = np.array(X, dtype=np.float32)
        y = np.array(y, dtype=np.int32)

        self.scaler = StandardScaler()
        Xs = self.scaler.fit_transform(X)

        self.classifier = RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            random_state=42,
            n_jobs=-1,
        )
        self.classifier.fit(Xs, y)
        self._save()
        print('[HeadModel] Training complete.')
        return True

    def collect_sample(self, landmarks, label: str):
        """Helper: extract features + label index for one frame."""
        return self._extract_features(landmarks), LABEL_TO_IDX[label]

    # ------------------------------------------------------------------ #
    #  Persistence                                                          #
    # ------------------------------------------------------------------ #

    def _load(self):
        if os.path.exists(self.model_path):
            try:
                with open(self.model_path, 'rb') as f:
                    data = pickle.load(f)
                self.classifier = data.get('classifier')
                self.scaler     = data.get('scaler')
                print(f'[HeadModel] Loaded from {self.model_path}')
            except Exception as e:
                print(f'[HeadModel] Load failed: {e}')

    def _save(self):
        with open(self.model_path, 'wb') as f:
            pickle.dump({'classifier': self.classifier, 'scaler': self.scaler}, f)
        print(f'[HeadModel] Saved to {self.model_path}')
