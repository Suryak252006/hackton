# FacePlay

**Hands-free game controller for hospitalized patients, rehabilitation users, and anyone who cannot comfortably use their hands.**  
A webcam and microphone are the only hardware required.

---

## Quick Start

```bat
:: 1. Run setup (creates venv + installs deps)
setup.bat

:: 2. (Optional but recommended) Train the head-direction model
.venv\Scripts\activate
python train_head_model.py

:: 3. Launch
python launcher.py
```

---

## How to Play

1. Run `launcher.py`
2. Complete the **5-step calibration** (≈15 seconds, no keyboard needed)
3. Say the name of a game — or tilt your head left/right to navigate cards
4. Say **"select"** or tilt your head **up** to launch
5. Use facial gestures to play

---

## Controls at a Glance

### Flappy Bird
| Gesture | Action |
|---|---|
| Blink | Flap |
| Raise eyebrows | Flap |

### Super Mario
| Gesture | Action |
|---|---|
| Tilt head left | Run left |
| Tilt head right | Run right |
| Raise eyebrows | Jump (hold for height) |
| Tilt up-left | Jump left |
| Tilt up-right | Jump right |
| Blink | Run boost |
| Left wink | Pause / unpause |

### OG Snake
| Gesture | Action |
|---|---|
| Tilt head left/right/up/down | Change direction |
| Blink | Dash burst |
| Hold eyebrows raised | Slow motion |

### Pac-Man
| Gesture | Action |
|---|---|
| Tilt head left/right/up/down | Move |
| Hold eyebrows raised | Slow all ghosts |
| Blink | Restart after game over |
| Hold blink 3 seconds | Close game |

### Snake & Ladders
| Gesture | Action |
|---|---|
| Tilt head up | Roll the dice |
| Blink | Roll the dice |
| Raise eyebrows | Roll the dice |

### Voice Commands (all games except Flappy Bird)
| Say | Action |
|---|---|
| "pause" | Pause game |
| "resume" | Resume game |

---

## Installation Requirements

- Windows 10 or 11
- Python 3.11
- Built-in or USB webcam
- Built-in or USB microphone
- Internet connection (Google Speech Recognition)

---

## Accessibility Goal

FacePlay is meant to be a hands-free experience for hospitalized players, rehabilitation users, and people living with limited hand mobility.

- The launcher now starts with a camera and microphone readiness check.
- The main menus can be opened with head movement or voice commands.
- Gameplay continues through face gestures after calibration.

---

## Project Structure

```
FacePlay/
  launcher.py              Tkinter game launcher
  main.py                  Face controller (calibration + gesture loop)
  head_model.py            Head direction ML model
  train_head_model.py      Optional: train personalised model
  requirements.txt
  setup.bat
  Games/
    og-snake.py
    snake_ladders.py
    Flappy-bird-python/flappy.py
    super-mario-python/main.py
    PacMan/pacman.py
```

---

## Troubleshooting

**Camera not found** — Close any app using the webcam, then relaunch.

**Voice not recognised** — Set your mic as Windows default recording device.
An internet connection is required for Google Speech-to-Text.

**Gestures not responding** — Ensure good lighting and your face is centred.
Restart and redo calibration.

**Game doesn't respond to gestures** — Let the game window fully load before gesturing.
The controller needs a moment to find the window handle.
"# hackton" 
