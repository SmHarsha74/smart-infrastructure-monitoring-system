
from ultralytics import YOLO
from PIL import Image
from collections import Counter
import os


# ==========================================================
# PROJECT ROOT
# ==========================================================

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)


# ==========================================================
# MODEL CONFIGURATION
# ==========================================================

MODEL_PATH = os.path.join(
    PROJECT_ROOT,
    "yolo11m.pt"
)

if not os.path.isfile(MODEL_PATH):
    raise FileNotFoundError(
        f"YOLO model not found: {MODEL_PATH}"
    )

model = YOLO(MODEL_PATH)


# ==========================================================
# ACTIVITY SCORING CONFIGURATION
# ==========================================================

# These are activity indicators, NOT actual construction
# completion percentages.
#
# The standard YOLO COCO model can detect people and trucks,
# but may not detect excavators, cranes, or other machinery.
# Those classes require a model trained to recognize them.

ACTIVITY_WEIGHTS = {
    "person": 5,
    "truck": 10,
    "excavator": 20,
    "crane": 20,
    "forklift": 15,
    "bulldozer": 20,
    "cement mixer": 20,
    "construction vehicle": 20,
    "machinery": 15,
}

# Only detections at or above this confidence are used
# for the activity estimate.
ACTIVITY_CONFIDENCE_THRESHOLD = 40.0

# Avoid allowing many repeated detections of one class
# to dominate the score.
MAX_OBJECT_COUNTS = {
    "person": 5,
    "truck": 3,
    "excavator": 2,
    "crane": 2,
    "forklift": 2,
    "bulldozer": 2,
    "cement mixer": 2,
    "construction vehicle": 2,
    "machinery": 2,
}


# ==========================================================
# COUNT OBJECTS
# ==========================================================

def count_detected_objects(detected_objects):
    """
    Count detected object classes.

    The input is a list of dictionaries containing:
    name and confidence.
    """

    counts = Counter()

    for obj in detected_objects:
        name = obj.get("name", "unknown").lower().strip()
        counts[name] += 1

    return dict(counts)


# ==========================================================
# ESTIMATE CONSTRUCTION ACTIVITY
# ==========================================================

def calculate_construction_progress(detected_objects):
    """
    Calculate an experimental construction activity score.

    IMPORTANT:
    This score is not the percentage of physical project
    completion. It is only an indicator based on detected
    objects and their confidence.
    """

    if not detected_objects:
        return 0

    reliable_counts = Counter()

    for obj in detected_objects:
        name = obj.get("name", "unknown").lower().strip()

        try:
            confidence = float(obj.get("confidence", 0))
        except (TypeError, ValueError):
            continue

        # Ignore detections below the activity threshold.
        if confidence < ACTIVITY_CONFIDENCE_THRESHOLD:
            continue

        # Only configured activity classes contribute.
        if name not in ACTIVITY_WEIGHTS:
            continue

        reliable_counts[name] += 1

    if not reliable_counts:
        return 0

    score = 0

    for name, count in reliable_counts.items():
        limited_count = min(
            count,
            MAX_OBJECT_COUNTS.get(name, 1)
        )

        score += limited_count * ACTIVITY_WEIGHTS[name]

    # Small bonus when workers and recognized machinery
    # appear together in the same image.
    machinery_classes = {
        "excavator",
        "crane",
        "forklift",
        "bulldozer",
        "cement mixer",
        "construction vehicle",
        "machinery",
    }

    has_workers = reliable_counts.get("person", 0) > 0

    has_machinery = any(
        reliable_counts.get(name, 0) > 0
        for name in machinery_classes
    )

    if has_workers and has_machinery:
        score += 10

    # Small bonus for workers and a detected truck.
    if has_workers and reliable_counts.get("truck", 0) > 0:
        score += 5

    # Bound the score to the 0-100 range.
    score = min(score, 100)

    return int(round(score))


# ==========================================================
# OBJECT DETECTION
# ==========================================================

def detect_objects(image_path):
    """
    Detect objects in an image, save the annotated image,
    and return:
        output_path,
        detected_objects,
        construction_activity_score
    """

    if not os.path.isfile(image_path):
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # ------------------------------------------------------
    # OUTPUT FOLDER
    # ------------------------------------------------------

    output_folder = os.path.join(
        PROJECT_ROOT,
        "uploads",
        "detected",
        "results"
    )

    os.makedirs(output_folder, exist_ok=True)

    # ------------------------------------------------------
    # RUN YOLO
    # ------------------------------------------------------

    results = model.predict(
        source=image_path,
        conf=0.20,
        verbose=False
    )

    detected_objects = []
    output_path = None

    # ------------------------------------------------------
    # PROCESS RESULTS
    # ------------------------------------------------------

    for result in results:

        for box in result.boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            class_name = result.names[class_id]

            detected_objects.append({
                "name": str(class_name).lower().strip(),
                "confidence": round(confidence * 100, 2)
            })

        # --------------------------------------------------
        # DRAW BOUNDING BOXES
        # --------------------------------------------------

        plotted_image = result.plot()

        output_filename = os.path.basename(image_path)

        output_path = os.path.join(
            output_folder,
            output_filename
        )

        # YOLO returns a BGR image; convert to RGB for PIL.
        image = Image.fromarray(
            plotted_image[:, :, ::-1]
        )

        image.save(output_path)

    # ------------------------------------------------------
    # CALCULATE ACTIVITY SCORE
    # ------------------------------------------------------

    activity_score = calculate_construction_progress(
        detected_objects
    )

    object_counts = count_detected_objects(
        detected_objects
    )

    # ------------------------------------------------------
    # DISPLAY RESULTS IN TERMINAL
    # ------------------------------------------------------

    print()
    print("=" * 60)
    print("SMARTINFRA MONITOR - IMAGE AI RESULT")
    print("=" * 60)

    print("Image:", os.path.basename(image_path))
    print("Total detections:", len(detected_objects))
    print("Object counts:", object_counts)

    print(
        "Estimated construction activity:",
        f"{activity_score}/100"
    )

    print(
        "Note: This is not the actual percentage of "
        "construction completion."
    )

    print("Detection details:", detected_objects)
    print("=" * 60)

    # Keep the existing three-value return format so that
    # app.py can continue using this function.
    return (
        output_path,
        detected_objects,
        activity_score
    )
