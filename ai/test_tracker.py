from ai.tracker import track_objects


video_path = "uploads/construction.mp4"


print("=" * 50)
print("AI CONSTRUCTION VIDEO TRACKING")
print("=" * 50)


try:

    output = track_objects(
        video_path
    )

    print()
    print("SUCCESS!")
    print("Tracked video processing completed.")
    print()
    print("Output folder:")
    print("uploads/tracked/results")

except Exception as e:

    print()
    print("ERROR!")
    print(e)