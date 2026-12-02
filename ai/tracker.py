from ultralytics import YOLO

import os
import glob
import subprocess
import shutil


# ==========================================================
# PROJECT ROOT
# ==========================================================

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)


# ==========================================================
# LOAD YOLO MODEL
# ==========================================================

MODEL_PATH = os.path.join(
    PROJECT_ROOT,
    "yolo11m.pt"
)

model = YOLO(MODEL_PATH)


# ==========================================================
# FIND FFMPEG
# ==========================================================

def find_ffmpeg():

    ffmpeg_path = shutil.which("ffmpeg")

    if ffmpeg_path:
        return ffmpeg_path

    possible_paths = [

        os.path.expandvars(
            r"%LOCALAPPDATA%\Microsoft\WinGet\Packages"
            r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
            r"\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
        ),

        r"C:\ffmpeg\bin\ffmpeg.exe",

        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"

    ]

    for path in possible_paths:

        if os.path.exists(path):

            return path

    return None


# ==========================================================
# CONSTRUCTION OBJECT WEIGHTS
# ==========================================================

CONSTRUCTION_WEIGHTS = {

    
    "person": 4,

    "truck": 12,
   
    "car": 1,

    "bus": 2,

    "motorcycle": 1,
    
    "excavator": 20,

    "crane": 25,

    "forklift": 15,

    "bulldozer": 20,

    "cement mixer": 20,

    "construction vehicle": 20,

    "machinery": 15,

    "loader": 20

}


# ==========================================================
# OBJECTS TO IGNORE
# ==========================================================

IGNORED_OBJECTS = {

    "horse",

    "boat",

    "train",

    "traffic light",

    "bicycle",

    "bench",

    "bird",

    "cat",

    "dog",

    "sheep",

    "cow",

    "elephant",

    "bear",

    "zebra",

    "giraffe"

}


# ==========================================================
# CALCULATE FRAME ACTIVITY
# ==========================================================

def calculate_frame_activity(
    frame_objects
):

    if not frame_objects:

        return 0

    # ------------------------------------------------------
    # COUNT OBJECT TYPES IN THIS FRAME
    # ------------------------------------------------------

    object_counts = {}

    for object_name in frame_objects:

        object_name = (
            object_name
            .lower()
            .strip()
        )

        if object_name in IGNORED_OBJECTS:

            continue

        object_counts[object_name] = (

            object_counts.get(
                object_name,
                0
            ) + 1

        )

    # ------------------------------------------------------
    # NO RELEVANT OBJECTS
    # ------------------------------------------------------

    if not object_counts:

        return 0

    # ------------------------------------------------------
    # CALCULATE SCORE
    # ------------------------------------------------------

    score = 0

    for object_name, count in object_counts.items():

        if object_name not in CONSTRUCTION_WEIGHTS:

            continue

        weight = CONSTRUCTION_WEIGHTS[
            object_name
        ]

        # --------------------------------------------------
        # LIMIT REPEATED OBJECTS
        # --------------------------------------------------

        if object_name == "person":

            effective_count = min(
                count,
                5
            )

        elif object_name == "truck":

            effective_count = min(
                count,
                3
            )

        elif object_name in {
            "car",
            "bus",
            "motorcycle"
        }:

            effective_count = min(
                count,
                2
            )

        else:

            effective_count = min(
                count,
                2
            )

        score += (
            effective_count * weight
        )

    # ------------------------------------------------------
    # WORKER + MACHINERY BONUS
    # ------------------------------------------------------

    workers_present = (
        object_counts.get(
            "person",
            0
        ) > 0
    )

    machinery_names = {

        "excavator",
        "crane",
        "forklift",
        "bulldozer",
        "cement mixer",
        "construction vehicle",
        "machinery",
        "loader"

    }

    machinery_present = any(

        object_counts.get(
            name,
            0
        ) > 0

        for name in machinery_names

    )

    if workers_present and machinery_present:

        score += 10

    # ------------------------------------------------------
    # WORKER + TRUCK BONUS
    # ------------------------------------------------------

    truck_present = (
        object_counts.get(
            "truck",
            0
        ) > 0
    )

    if workers_present and truck_present:

        score += 5

    # ------------------------------------------------------
    # LIMIT FRAME SCORE
    # ------------------------------------------------------

    score = max(
        0,
        min(
            score,
            80
        )
    )

    return int(
        round(score)
    )


# ==========================================================
# VIDEO OBJECT TRACKING
# ==========================================================

def track_objects(video_path):

    # ------------------------------------------------------
    # OUTPUT FOLDERS
    # ------------------------------------------------------

    output_folder = os.path.join(

        PROJECT_ROOT,

        "uploads",

        "tracked"

    )

    results_folder = os.path.join(

        output_folder,

        "results"

    )

    os.makedirs(

        results_folder,

        exist_ok=True

    )

    # ------------------------------------------------------
    # VIDEO NAME
    # ------------------------------------------------------

    video_name = os.path.basename(
        video_path
    )

    name, extension = os.path.splitext(
        video_name
    )

    # ------------------------------------------------------
    # STATISTICS
    # ------------------------------------------------------

    object_counts = {}

    frame_count = 0

    frame_activity_scores = []

    # ======================================================
    # START YOLO TRACKING
    # ======================================================

    print()

    print("=" * 60)

    print(
        "STARTING YOLO VIDEO TRACKING"
    )

    print("=" * 60)

    print(
        "Input video:",
        video_path
    )

    try:

        results = model.track(

            source=video_path,

            conf=0.25,

            tracker="bytetrack.yaml",

            save=True,

            project=output_folder,

            name="results",

            exist_ok=True,

            verbose=True

        )

        # ==================================================
        # ANALYZE EACH FRAME
        # ==================================================

        for result in results:

            frame_count += 1

            current_frame_objects = []

            # ------------------------------------------------
            # NO BOXES
            # ------------------------------------------------

            if result.boxes is None:

                frame_activity_scores.append(0)

                continue

            # ------------------------------------------------
            # PROCESS BOXES
            # ------------------------------------------------

            for box in result.boxes:

                try:

                    class_id = int(
                        box.cls[0]
                    )

                    class_name = result.names[
                        class_id
                    ]

                    class_name = (
                        class_name
                        .lower()
                        .strip()
                    )

                    # ----------------------------------------
                    # SAVE OBJECT FOR THIS FRAME
                    # ----------------------------------------

                    current_frame_objects.append(
                        class_name
                    )

                    # ----------------------------------------
                    # TOTAL OBJECT COUNTS
                    # ----------------------------------------

                    object_counts[
                        class_name
                    ] = (

                        object_counts.get(
                            class_name,
                            0
                        ) + 1

                    )

                except Exception:

                    continue

            # ------------------------------------------------
            # CALCULATE THIS FRAME'S ACTIVITY
            # ------------------------------------------------

            frame_score = calculate_frame_activity(

                current_frame_objects

            )

            frame_activity_scores.append(
                frame_score
            )

    except Exception as e:

        print()

        print(
            "YOLO TRACKING ERROR:"
        )

        print(e)

        raise

    # ======================================================
    # CHECK FRAMES
    # ======================================================

    if frame_count == 0:

        raise RuntimeError(
            "No video frames were analyzed."
        )

    # ======================================================
    # CALCULATE VIDEO ACTIVITY
    # ======================================================

    if frame_activity_scores:

        activity = sum(
            frame_activity_scores
        ) / len(
            frame_activity_scores
        )

    else:

        activity = 0

    activity = int(
        round(
            activity
        )
    )

    # ======================================================
    # LIMIT ACTIVITY
    # ======================================================

    activity = max(
        0,
        min(
            activity,
            80
        )
    )

    # ======================================================
    # FIND YOLO OUTPUT VIDEO
    # ======================================================

    possible_files = []

    for ext in [

        ".mp4",
        ".avi",
        ".mov",
        ".mkv"

    ]:

        possible_files.extend(

            glob.glob(

                os.path.join(

                    results_folder,

                    name + ext

                )

            )

        )

    # ------------------------------------------------------
    # SEARCH ALL VIDEOS IF EXACT NAME NOT FOUND
    # ------------------------------------------------------

    if not possible_files:

        for pattern in [

            "*.mp4",
            "*.avi",
            "*.mov",
            "*.mkv"

        ]:

            possible_files.extend(

                glob.glob(

                    os.path.join(

                        results_folder,

                        pattern

                    )

                )

            )

    # ======================================================
    # CHECK YOLO OUTPUT
    # ======================================================

    if not possible_files:

        raise FileNotFoundError(

            "YOLO tracked video was not created in: "

            + results_folder

        )

    # ======================================================
    # GET LATEST YOLO VIDEO
    # ======================================================

    yolo_output = max(

        possible_files,

        key=os.path.getmtime

    )

    print()

    print(
        "YOLO output:"
    )

    print(
        yolo_output
    )

    # ======================================================
    # FIND FFMPEG
    # ======================================================

    ffmpeg = find_ffmpeg()

    if not ffmpeg:

        raise FileNotFoundError(

            "FFmpeg was not found. "

            "Please make sure FFmpeg is installed."

        )

    print()

    print(
        "FFmpeg found:"
    )

    print(
        ffmpeg
    )

    # ======================================================
    # MP4 OUTPUT
    # ======================================================

    mp4_output = os.path.join(

        results_folder,

        name + "_tracked.mp4"

    )

    # ======================================================
    # CONVERT TO MP4
    # ======================================================

    if not yolo_output.lower().endswith(
        ".mp4"
    ):

        print()

        print(
            "Converting tracked video to MP4..."
        )

        command = [

            ffmpeg,

            "-y",

            "-i",

            yolo_output,

            "-c:v",

            "libx264",

            "-preset",

            "fast",

            "-crf",

            "23",

            "-pix_fmt",

            "yuv420p",

            "-movflags",

            "+faststart",

            "-an",

            mp4_output

        ]

        print()

        print(
            "Running FFmpeg:"
        )

        print(
            " ".join(command)
        )

        subprocess.run(

            command,

            check=True

        )

    else:

        # --------------------------------------------------
        # YOLO ALREADY CREATED MP4
        # --------------------------------------------------

        if yolo_output != mp4_output:

            shutil.copy2(

                yolo_output,

                mp4_output

            )

    # ======================================================
    # CHECK MP4
    # ======================================================

    if not os.path.exists(
        mp4_output
    ):

        raise FileNotFoundError(

            "Final MP4 was not created: "

            + mp4_output

        )

    # ======================================================
    # PRINT FINAL RESULTS
    # ======================================================

    print()

    print("=" * 60)

    print(
        "VIDEO AI RESULT"
    )

    print("=" * 60)

    print(
        "Frames analyzed:",
        frame_count
    )

    print()

    print(
        "Detected objects:"
    )

    print(
        object_counts
    )

    print()

    print(
        "Average construction activity:",
        activity,
        "%"
    )

    print()

    print(
        "Tracked MP4:"
    )

    print(
        mp4_output
    )

    print(
        "File size:",
        os.path.getsize(
            mp4_output
        ),
        "bytes"
    )

    print("=" * 60)

    # ======================================================
    # RETURN RESULT
    # ======================================================

    return {

        "video_path":
            mp4_output,

        "activity":
            activity,

        "object_counts":
            object_counts,

        "frames":
            frame_count

    }