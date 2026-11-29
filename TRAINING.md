# Optional: a YOLO card detector

**You don't need this.** `python -m chkobba teach` (no training) is the recommended way.
Use YOLO only if you want a model that works with any deck without teaching, and then run
`python -m chkobba play --weights weights/cards.pt`.

The referee needs a YOLO model that outputs one class per card, with names like
`AH`, `7D`, `KS`, `QC` (rank + suit letter). `Card.parse` also understands `10C`, `7d`,
`Q-diamonds`, `Kh`… and silently ignores 8, 9 and 10, so **a normal 52-card model works**.

## Option A: start from a public dataset (fastest)

1. Search [Roboflow Universe](https://universe.roboflow.com) for **"playing cards"**. Several
   52-class datasets label the card corners (rank + suit), which is exactly what you want.
2. Export it in **YOLOv8** format and unzip it to `datasets/cards/`.
3. Check the class names in `data.yaml` look like `AH`, `10C`, etc.
   If they're different, `Card.parse` probably still handles them. Try it:
   ```python
   from chkobba.cards import Card
   print([Card.parse(n) for n in ["AH", "10c", "Kd", "Q-diamonds"]])
   ```
4. Train:
   ```bash
   pip install ultralytics
   yolo detect train data=datasets/cards/data.yaml model=yolov8n.pt epochs=80 imgsz=640
   cp runs/detect/train/weights/best.pt weights/cards.pt
   ```
   A free Colab T4 does this in under an hour. `yolov8n` is enough and runs in real time on a laptop CPU.

## Option B: fine-tune on *your* deck and *your* table (much better)

Tunisian decks and café lighting are not what public datasets were shot on.
200–400 photos of your own setup make a big difference:

1. Mount the camera where it will live (top-down is best). Record a few games.
2. Extract frames: `ffmpeg -i games.mp4 -vf fps=1 frames/%05d.jpg`
3. Label them in Roboflow, CVAT or Label Studio. Label the **corner index** of each card
   (that's what is visible when cards overlap), using the same class names.
4. Fine-tune from the Option A weights:
   ```bash
   yolo detect train data=mydeck/data.yaml model=weights/cards.pt epochs=40 imgsz=640
   ```

## Tips

- Cards in players' hands are filtered by the table zone (`--calibrate`), so you don't need to label them.
- Two corner boxes per card are fine: `merge_detections` keeps one per card.
- If cards flicker, lower `--conf`. The `TableTracker` vote absorbs missed frames
  (`python -m chkobba.bench` shows it holds up to about 20% missed detections).
- On an ESP32-CAM, stream at VGA and run the model on the laptop:
  `--source http://<esp-ip>:81/stream`.
