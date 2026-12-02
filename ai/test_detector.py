from detector import detect_objects
import os


# ==========================================================
# TEST IMAGE
# ==========================================================

image_path = "uploads/test.jpg"


# ==========================================================
# RUN AI DETECTION
# ==========================================================

output_image, objects = detect_objects(
    image_path
)


print("\n==============================")
print("AI OBJECT DETECTION RESULT")
print("==============================")


print("\nDetected Objects:")


if objects:

    for obj in objects:

        print(
            f"- {obj['name']} "
            f"({obj['confidence']}%)"
        )

else:

    print("No objects detected.")


# ==========================================================
# OUTPUT
# ==========================================================

print("\nDetected image:")

print(
    os.path.abspath(output_image)
)


if os.path.exists(output_image):

    print("\nSUCCESS!")
    print(
        "Detected image created successfully."
    )

else:

    print("\nERROR!")
    print(
        "Detected image was not created."
    )