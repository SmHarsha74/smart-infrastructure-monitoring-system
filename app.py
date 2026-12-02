from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    send_from_directory,
    flash,
    g,
    Response
)

import os
import io
import csv
import json
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename
import re
from werkzeug.security import check_password_hash, generate_password_hash

# ==========================================================
# AI
# ==========================================================

from ai.detector import detect_objects
from ai.tracker import track_objects


# ==========================================================
# DATABASE
# ==========================================================

from database import (
    create_database,
    create_user,
    get_user,
    verify_user,
    create_project as db_create_project,
    get_user_projects,
    get_user_project,
    save_media,
    get_project_media,
    update_project,
    get_user_settings,
    update_user_settings,
    reset_user_settings,
    USER_SETTINGS_DEFAULTS
)


# ==========================================================
# APP CONFIGURATION
# ==========================================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SMARTINFRA_SECRET_KEY",
    "smartinfra_secret_key_2026"
)

# Limit uploads to 512 MB to protect the server from oversized requests.
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024


# ==========================================================
# BASE DIRECTORY
# ==========================================================

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)


# ==========================================================
# DATABASE PATH
# ==========================================================

DATABASE = os.path.join(
    BASE_DIR,
    "smartinfra.db"
)


# ==========================================================
# UPLOAD FOLDER
# ==========================================================

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "uploads"
)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)


# ==========================================================
# AI FOLDERS
# ==========================================================

DETECTED_FOLDER = os.path.join(
    UPLOAD_FOLDER,
    "detected",
    "results"
)

TRACKED_FOLDER = os.path.join(
    UPLOAD_FOLDER,
    "tracked",
    "results"
)

os.makedirs(
    DETECTED_FOLDER,
    exist_ok=True
)

os.makedirs(
    TRACKED_FOLDER,
    exist_ok=True
)


# ==========================================================
# DATABASE
# ==========================================================

create_database()


# ==========================================================
# ALLOWED FILE TYPES
# ==========================================================

ALLOWED_EXTENSIONS = {
    "jpg",
    "jpeg",
    "png",
    "mp4",
    "avi",
    "mov",
    "mkv"
}


# ==========================================================
# CHECK ALLOWED FILE
# ==========================================================

def allowed_file(filename):

    return (
        "." in filename
        and
        filename.rsplit(
            ".",
            1
        )[1].lower()
        in ALLOWED_EXTENSIONS
    )


# ==========================================================
# CALCULATE PROJECT STATUS
# ==========================================================

def calculate_status(progress):

    if progress < 40:

        return "Delayed"

    elif progress < 70:

        return "At Risk"

    else:

        return "On Track"


# ==========================================================
# DISPLAY NAME FOR UPLOADED MEDIA
# ==========================================================

TIMESTAMP_SUFFIX = re.compile(
    r"_\d{8}_\d{6}_\d{6}$"
)


def media_display_name(filename):
    """Turn 'site_photo_20260101_120000_000000.jpg' into 'site photo'."""

    if not filename:
        return "Untitled media"

    name, extension = os.path.splitext(filename)

    name = TIMESTAMP_SUFFIX.sub("", name)
    name = name.replace("_", " ").replace("-", " ").strip()

    if not name:
        name = "Untitled media"

    return f"{name}{extension.lower()}"


# ==========================================================
# SETTINGS VALIDATION OPTIONS
# ==========================================================

SETTINGS_ACCENTS = {"teal", "blue", "violet", "amber", "rose"}

SETTINGS_DENSITIES = {"comfortable", "compact"}

SETTINGS_START_PAGES = {
    "dashboard": "dashboard",
    "projects": "projects_page",
    "ai-analysis": "ai_analysis",
    "alerts": "alerts",
    "reports": "reports",
}

SETTINGS_DATE_FORMATS = {
    "DD MMM YYYY": "%d %b %Y",
    "MMM DD, YYYY": "%b %d, %Y",
    "YYYY-MM-DD": "%Y-%m-%d",
    "DD/MM/YYYY": "%d/%m/%Y",
}


# ==========================================================
# LOAD USER PREFERENCES FOR EVERY REQUEST
# ==========================================================

@app.before_request
def load_user_preferences():

    if request.endpoint == "static":
        return

    g.user_settings = dict(USER_SETTINGS_DEFAULTS)

    if session.get("logged_in") and session.get("user_id"):

        try:

            g.user_settings = get_user_settings(
                session["user_id"]
            )

        except Exception:

            app.logger.exception(
                "Unable to load user preferences."
            )


# ==========================================================
# DATE FORMATTING FILTER
# ==========================================================

@app.template_filter("datefmt")
def datefmt(value, include_time=False):

    if value is None:
        return ""

    text = str(value).strip()

    if not text:
        return ""

    try:

        parsed = datetime.fromisoformat(text)

    except (TypeError, ValueError):

        return text

    user_settings = getattr(g, "user_settings", {}) or {}

    date_format = user_settings.get(
        "date_format",
        "DD MMM YYYY"
    )

    pattern = SETTINGS_DATE_FORMATS.get(
        date_format,
        "%d %b %Y"
    )

    formatted = parsed.strftime(pattern)

    if include_time:

        formatted += " · " + parsed.strftime("%H:%M")

    return formatted


# ==========================================================
# SHARED TEMPLATE CONTEXT
# ==========================================================

@app.context_processor
def inject_shared_context():

    alert_count = 0

    if session.get("logged_in") and session.get("user_id"):

        try:

            projects = get_user_projects(session["user_id"])

            alert_count = sum(
                1
                for project in projects
                if project["status"] in ("At Risk", "Delayed")
            )

        except Exception:

            alert_count = 0

    user_settings = getattr(
        g,
        "user_settings",
        dict(USER_SETTINGS_DEFAULTS)
    )

    return {
        "alert_count": alert_count,
        "current_year": datetime.now().year,
        "user_settings": user_settings,
        "start_endpoint": SETTINGS_START_PAGES.get(
            user_settings.get("start_page"),
            "dashboard"
        )
    }


# ==========================================================
# ERROR PAGES
# ==========================================================

@app.errorhandler(404)
def page_not_found(error):

    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_error(error):

    return render_template("500.html"), 500


# ==========================================================
# LOGIN
# ==========================================================

@app.route(
    "/",
    methods=["GET", "POST"]
)

@app.route(
    "/login",
    methods=["GET", "POST"]
)

def login():

    if request.method == "POST":

        gmail = request.form.get(
            "gmail",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        user = verify_user(
            gmail,
            password
        )

        if user:

            session["logged_in"] = True

            session["user_id"] = user["id"]

            session["user_name"] = user["name"]

            session["gmail"] = user["email"]

            flash(
                f"Welcome back, {user['name']}.",
                "success"
            )

            # Send the user to their preferred start page.
            preferences = get_user_settings(user["id"])

            start_endpoint = SETTINGS_START_PAGES.get(
                preferences.get("start_page"),
                "dashboard"
            )

            return redirect(
                url_for(start_endpoint)
            )

        return render_template(

            "login.html",

            error="Invalid Gmail or password."

        )

    return render_template(
        "login.html"
    )


# ==========================================================
# REGISTER
# ==========================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)

def register():

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        if not name:

            return render_template(
                "register.html",
                error="Please enter your full name."
            )

        if not email:

            return render_template(
                "register.html",
                error="Please enter your Gmail address."
            )

        if not email.endswith("@gmail.com"):

            return render_template(
                "register.html",
                error="Please use a valid Gmail address."
            )

        if len(password) < 6:

            return render_template(
                "register.html",
                error=(
                    "Password must contain at least "
                    "6 characters."
                )
            )

        if password != confirm_password:

            return render_template(
                "register.html",
                error="Passwords do not match."
            )

        existing_user = get_user(
            email
        )

        if existing_user:

            return render_template(
                "register.html",
                error=(
                    "An account with this Gmail "
                    "already exists."
                )
            )

        user_id = create_user(
            name,
            email,
            password
        )

        if user_id is None:

            return render_template(
                "register.html",
                error=(
                    "Unable to create account. "
                    "Please try again."
                )
            )

        flash(
            "Account created successfully. Please sign in.",
            "success"
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html"
    )


# ==========================================================
# LOGOUT
# ==========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("login")
    )



# ==========================================================
# DASHBOARD + ANALYTICS
# ==========================================================

@app.route("/dashboard")
def dashboard():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    # Load only the logged-in user's projects
    projects = get_user_projects(session["user_id"])

    total_projects = len(projects)

    on_track = 0
    at_risk = 0
    delayed = 0
    total_progress = 0

    for project in projects:

        status = project["status"]

        if status == "On Track":
            on_track += 1
        elif status == "At Risk":
            at_risk += 1
        elif status == "Delayed":
            delayed += 1

        # Safely read and limit progress to 0-100
        try:
            progress = float(project["progress"] or 0)
        except (TypeError, ValueError):
            progress = 0

        progress = max(0, min(100, progress))
        total_progress += progress

    # Average progress across all projects
    if total_projects > 0:
        avg_progress = round(total_progress / total_projects)
    else:
        avg_progress = 0

    # Status distribution percentages
    if total_projects > 0:
        on_track_percent = round(
            on_track / total_projects * 100
        )
        at_risk_percent = round(
            at_risk / total_projects * 100
        )
        delayed_percent = round(
            delayed / total_projects * 100
        )
    else:
        on_track_percent = 0
        at_risk_percent = 0
        delayed_percent = 0

    # Portfolio health index: status mix weighted with average completion.
    if total_projects > 0:
        health_score = round(
            (on_track_percent * 0.6) + (avg_progress * 0.4)
        )
    else:
        health_score = 0

    if health_score >= 75:
        health_label = "Healthy"
        health_tone = "success"
    elif health_score >= 50:
        health_label = "Needs attention"
        health_tone = "warning"
    else:
        health_label = "Critical"
        health_tone = "danger"

    flagged_count = at_risk + delayed

    return render_template(
        "dashboard.html",
        projects=projects,
        total_projects=total_projects,
        on_track=on_track,
        at_risk=at_risk,
        delayed=delayed,
        flagged_count=flagged_count,
        avg_progress=avg_progress,
        health_score=health_score,
        health_label=health_label,
        health_tone=health_tone,
        on_track_percent=on_track_percent,
        at_risk_percent=at_risk_percent,
        delayed_percent=delayed_percent,
        user_name=session.get("user_name"),
        gmail=session.get("gmail")
    )



# ==========================================================
# PROJECTS PAGE
# ==========================================================

@app.route("/projects")
def projects_page():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    projects = get_user_projects(
        session["user_id"]
    )

    total_progress = 0

    for project in projects:

        try:
            value = float(project["progress"] or 0)
        except (TypeError, ValueError):
            value = 0

        total_progress += max(0, min(100, value))

    avg_progress = (
        round(total_progress / len(projects))
        if projects
        else 0
    )

    return render_template(

        "projects.html",

        projects=projects,

        avg_progress=avg_progress

    )
    
    
# ==========================================================
# PROJECT MONITORING
# ==========================================================

@app.route("/project-monitoring/<int:project_id>")
def project_monitoring(project_id):

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    # Only allow access to the logged-in user's project
    project = get_user_project(
        project_id,
        session["user_id"]
    )

    if project is None:
        return redirect(url_for("projects_page"))

    # Load media belonging to this project
    media_rows = get_project_media(project_id)

    media_files = []

    for media in media_rows:
        media_files.append({
            "filename": media["filename"],
            "display_name": media_display_name(media["filename"]),
            "file_type": media["file_type"],
            "uploaded_at": media["uploaded_at"]
        })

    # Newest uploads first
    media_files.reverse()

    return render_template(
        "project-monitoring.html",
        project=project,
        media_files=media_files
    )


# ==========================================================
# CREATE PROJECT
# ==========================================================

@app.route(
    "/create-project",
    methods=["GET", "POST"]
)

def create_project():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    if request.method == "GET":

        return redirect(
            url_for("projects_page")
        )

    name = request.form.get(
        "name",
        ""
    ).strip()

    location = request.form.get(
        "location",
        ""
    ).strip()

    description = request.form.get(
        "description",
        ""
    ).strip()

    progress = request.form.get(
        "progress",
        "0"
    )

    try:

        progress = int(
            progress
        )

    except (
        ValueError,
        TypeError
    ):

        progress = 0

    progress = max(
        0,
        min(
            progress,
            100
        )
    )

    if not name or not location:

        projects = get_user_projects(
            session["user_id"]
        )

        return render_template(

            "projects.html",

            projects=projects,

            error=(
                "Please enter project name "
                "and location."
            )

        )

    status = calculate_status(
        progress
    )

    project_id = db_create_project(

        session["user_id"],

        name,

        location,

        description

    )

    if project_id:

        update_project(

            project_id,

            progress,

            status

        )

        flash(
            f'Project "{name}" created successfully.',
            "success"
        )

    else:

        flash(
            "Unable to create the project. Please try again.",
            "error"
        )

    return redirect(
        url_for("projects_page")
    )
    

@app.route("/delete-project/<int:project_id>", methods=["POST"])
def delete_project(project_id):
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    connection = None
    filenames = []
    deleted = False

    try:
        connection = sqlite3.connect(DATABASE)
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()

        # Verify that this project belongs to the logged-in user
        cursor.execute("""
            SELECT id FROM projects
            WHERE id = ? AND user_id = ?
        """, (project_id, user_id))

        project = cursor.fetchone()

        if project is None:
            return redirect(url_for("projects_page"))

        # Get uploaded filenames before deleting media records
        cursor.execute("""
            SELECT filename FROM media
            WHERE project_id = ?
        """, (project_id,))

        filenames = [row["filename"] for row in cursor.fetchall()]

        # Delete associated media records first
        cursor.execute("""
            DELETE FROM media WHERE project_id = ?
        """, (project_id,))

        # Delete the project
        cursor.execute("""
            DELETE FROM projects
            WHERE id = ? AND user_id = ?
        """, (project_id, user_id))

        connection.commit()

        deleted = True

    except Exception as e:
        if connection:
            connection.rollback()
        print("PROJECT DELETE ERROR:", e)

    finally:
        if connection:
            connection.close()

    # Delete the original uploaded files
    for filename in filenames:
        safe_name = os.path.basename(filename)
        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"], safe_name
        )

        if os.path.isfile(file_path):
            try:
                os.remove(file_path)
            except OSError as e:
                print("FILE DELETE ERROR:", e)

    if deleted:
        flash("Project deleted successfully.", "success")
    else:
        flash("The project could not be deleted.", "error")

    return redirect(url_for("projects_page"))



# ==========================================================
# UPLOAD PAGE
# ==========================================================

@app.route("/upload")
def upload():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    projects = get_user_projects(
        session["user_id"]
    )

    return render_template(

        "upload.html",

        projects=projects,

        selected_project_id=request.args.get("project_id")

    )


# ==========================================================
# UPLOAD MEDIA + AI
# ==========================================================

@app.route(
    "/upload-media",
    methods=["POST"]
)

def upload_media():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    # ------------------------------------------------------
    # PROJECT
    # ------------------------------------------------------

    project_id = request.form.get(
        "project_id"
    )

    if not project_id:

        return redirect(
            url_for("upload")
        )

    # ------------------------------------------------------
    # CHECK PROJECT
    # ------------------------------------------------------

    project = get_user_project(

        project_id,

        session["user_id"]

    )

    if project is None:

        return redirect(
            url_for("upload")
        )

    # ------------------------------------------------------
    # GET FILE
    # ------------------------------------------------------

    file = request.files.get(
        "file"
    )

    if not file:

        return redirect(
            url_for("upload")
        )

    if file.filename == "":

        return redirect(
            url_for("upload")
        )

    # ------------------------------------------------------
    # CHECK FILE
    # ------------------------------------------------------

    if not allowed_file(
        file.filename
    ):

        return redirect(
            url_for("upload")
        )

    # ------------------------------------------------------
    # CREATE SAFE FILE NAME
    # ------------------------------------------------------

    filename = secure_filename(
        file.filename
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    name, extension = os.path.splitext(
        filename
    )

    final_filename = (
        f"{name}_{timestamp}{extension}"
    )

    file_path = os.path.join(

        app.config["UPLOAD_FOLDER"],

        final_filename

    )

    # ------------------------------------------------------
    # SAVE FILE
    # ------------------------------------------------------

    file.save(
        file_path
    )

    print()
    print("=" * 60)
    print("MEDIA UPLOAD")
    print("=" * 60)

    print(
        "Original file:",
        filename
    )

    print(
        "Saved file:",
        file_path
    )

    print(
        "File exists:",
        os.path.exists(file_path)
    )

    print(
        "File size:",
        os.path.getsize(file_path),
        "bytes"
    )

    print("=" * 60)

    # ------------------------------------------------------
    # MEDIA TYPE
    # ------------------------------------------------------

    extension_lower = extension.lower()

    image_extensions = {
        ".jpg",
        ".jpeg",
        ".png"
    }

    video_extensions = {
        ".mp4",
        ".avi",
        ".mov",
        ".mkv"
    }

    if extension_lower in image_extensions:

        file_type = "image"

    elif extension_lower in video_extensions:

        file_type = "video"

    else:

        return redirect(
            url_for("upload")
        )

    # ------------------------------------------------------
    # SAVE MEDIA
    # ------------------------------------------------------

    save_media(

        project_id,

        final_filename,

        file_type

    )

    # ======================================================
    # IMAGE AI DETECTION
    # ======================================================

    if file_type == "image":

        detected_objects = []

        detected_image = None

        image_progress = 0

        try:

            print()
            print("=" * 60)
            print("STARTING IMAGE AI DETECTION")
            print("=" * 60)

            (
                detected_image_path,
                detected_objects,
                image_progress

            ) = detect_objects(
                file_path
            )

            if detected_image_path:

                detected_image = os.path.basename(
                    detected_image_path
                )

            print(
                "Detected image:",
                detected_image
            )

            print(
                "Detected objects:",
                detected_objects
            )

            print(
                "Image AI progress:",
                image_progress,
                "%"
            )

            image_status = calculate_status(
                image_progress
            )

            update_project(

                project_id,

                image_progress,

                image_status

            )

            print(
                "Project status:",
                image_status
            )

            print("=" * 60)

        except Exception as e:

            print()
            print(
                "IMAGE AI DETECTION ERROR:"
            )

            print(
                str(e)
            )

            print("=" * 60)

        projects = get_user_projects(
            session["user_id"]
        )

        return render_template(

            "upload.html",

            projects=projects,

            selected_project_id=project_id,

            success=(
                "Image uploaded and "
                "analyzed successfully! "
                f"Construction Activity: "
                f"{image_progress}%"
            ),

            detected_objects=detected_objects,

            detected_image=detected_image,

            tracked_video=None,

            image_progress=image_progress,

            video_progress=None,

            video_objects={}

        )

    # ======================================================
    # VIDEO AI TRACKING
    # ======================================================

    if file_type == "video":

        tracked_video = None

        video_progress = 0

        video_objects = {}

        video_frames = 0

        try:

            print()
            print("=" * 60)
            print("STARTING VIDEO AI TRACKING")
            print("=" * 60)

            print(
                "Input video:",
                file_path
            )

            # ------------------------------------------------
            # RUN TRACKER
            # ------------------------------------------------

            tracker_result = track_objects(
                file_path
            )

            print()
            print(
                "Tracker returned:"
            )

            print(
                tracker_result
            )

            print(
                "Tracker result type:",
                type(tracker_result)
            )

            # ------------------------------------------------
            # READ TRACKER RESULT
            # ------------------------------------------------

            if isinstance(
                tracker_result,
                dict
            ):

                tracked_video_path = (
                    tracker_result.get(
                        "video_path"
                    )
                )

                video_progress = int(
                    tracker_result.get(
                        "activity",
                        0
                    )
                )

                video_objects = (
                    tracker_result.get(
                        "object_counts",
                        {}
                    )
                )

                video_frames = int(
                    tracker_result.get(
                        "frames",
                        0
                    )
                )

            else:

                tracked_video_path = None

            # ------------------------------------------------
            # CHECK VIDEO
            # ------------------------------------------------

            if (

                tracked_video_path

                and

                os.path.exists(
                    tracked_video_path
                )

            ):

                tracked_video = os.path.basename(
                    tracked_video_path
                )

                print()
                print(
                    "TRACKED VIDEO READY"
                )

                print(
                    "Filename:",
                    tracked_video
                )

                print(
                    "Full path:",
                    tracked_video_path
                )

                print(
                    "File size:",
                    os.path.getsize(
                        tracked_video_path
                    ),
                    "bytes"
                )

                print(
                    "Browser URL:"
                )

                print(
                    url_for(
                        "tracked_file",
                        filename=tracked_video
                    )
                )

                # ------------------------------------------------
                # UPDATE PROJECT PROGRESS
                # ------------------------------------------------

                video_status = calculate_status(
                    video_progress
                )

                update_project(

                    project_id,

                    video_progress,

                    video_status

                )

                print()
                print(
                    "VIDEO CONSTRUCTION ACTIVITY:",
                    video_progress,
                    "%"
                )

                print(
                    "PROJECT STATUS:",
                    video_status
                )

            else:

                print()
                print(
                    "ERROR: TRACKED MP4 NOT FOUND"
                )

            print("=" * 60)

        except Exception as e:

            print()
            print(
                "VIDEO AI TRACKING ERROR:"
            )

            print(
                str(e)
            )

            print("=" * 60)

        # --------------------------------------------------
        # GET UPDATED PROJECTS
        # --------------------------------------------------

        projects = get_user_projects(
            session["user_id"]
        )

        # --------------------------------------------------
        # SUCCESS MESSAGE
        # --------------------------------------------------

        if tracked_video:

            success_message = (

                "Construction video uploaded "
                "and analyzed successfully! "

                f"Construction Activity: "
                f"{video_progress}%"

            )

        else:

            success_message = (

                "Construction video uploaded, "
                "but the tracked result could "
                "not be displayed."

            )

        # --------------------------------------------------
        # DISPLAY RESULT
        # --------------------------------------------------

        return render_template(

            "upload.html",

            projects=projects,

            selected_project_id=project_id,

            success=success_message,

            detected_objects=[],

            detected_image=None,

            tracked_video=tracked_video,

            image_progress=None,

            video_progress=video_progress,

            video_objects=video_objects,

            video_frames=video_frames

        )

    # ======================================================
    # FALLBACK
    # ======================================================

    return redirect(
        url_for("upload")
    )


# ==========================================================
# MEDIA GALLERY
# ==========================================================

@app.route("/media")
def media_gallery():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    projects = get_user_projects(
        session["user_id"]
    )

    selected_project = request.args.get(
        "project_id"
    )

    media_files = []

    if selected_project:

        selected_project_obj = get_user_project(

            selected_project,

            session["user_id"]

        )

        if selected_project_obj is None:

            return redirect(
                url_for("media_gallery")
            )

        media_rows = get_project_media(
            selected_project
        )

    else:

        media_rows = []

        for project in projects:

            project_media = get_project_media(
                project["id"]
            )

            media_rows.extend(
                project_media
            )

    for media in media_rows:

        project = get_user_project(

            media["project_id"],

            session["user_id"]

        )

        project_name = ""

        if project:

            project_name = project["name"]

        media_files.append({

            "id":
                media["id"],

            "filename":
                media["filename"],

            "original_filename":
                media["filename"],

            "display_name":
                media_display_name(media["filename"]),

            "project_id":
                media["project_id"],

            "project_name":
                project_name,

            "file_type":
                media["file_type"],

            "uploaded_at":
                media["uploaded_at"]

        })

    return render_template(

        "media.html",

        projects=projects,

        media_files=media_files,

        selected_project=selected_project

    )


# ==========================================================
# DELETE MEDIA
# ==========================================================

@app.route(
    "/delete-media/<int:media_id>",
    methods=["POST"]
)

def delete_media_route(media_id):

    # ------------------------------------------------------
    # CHECK LOGIN
    # ------------------------------------------------------

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    user_id = session["user_id"]

    connection = None

    try:

        # --------------------------------------------------
        # CONNECT DATABASE
        # --------------------------------------------------

        connection = sqlite3.connect(
            DATABASE
        )

        connection.row_factory = sqlite3.Row

        cursor = connection.cursor()

        # --------------------------------------------------
        # FIND MEDIA + VERIFY USER OWNERSHIP
        # --------------------------------------------------

        cursor.execute("""
            SELECT
                media.id,
                media.filename,
                media.project_id,
                projects.user_id
            FROM media
            INNER JOIN projects
                ON media.project_id = projects.id
            WHERE media.id = ?
            AND projects.user_id = ?
        """, (
            media_id,
            user_id
        ))

        media = cursor.fetchone()

        # --------------------------------------------------
        # MEDIA NOT FOUND
        # --------------------------------------------------

        if media is None:

            connection.close()

            return redirect(
                url_for("media_gallery")
            )

        filename = media["filename"]

        project_id = media["project_id"]

        # --------------------------------------------------
        # DELETE DATABASE RECORD
        # --------------------------------------------------

        cursor.execute("""
            DELETE FROM media
            WHERE id = ?
        """, (
            media_id,
        ))

        connection.commit()

        connection.close()

        connection = None

        # --------------------------------------------------
        # DELETE ORIGINAL UPLOADED FILE
        # --------------------------------------------------

        file_path = os.path.join(

            app.config["UPLOAD_FOLDER"],

            filename

        )

        if os.path.exists(
            file_path
        ):

            try:

                os.remove(
                    file_path
                )

                print(
                    "Deleted uploaded file:",
                    file_path
                )

            except Exception as e:

                print(
                    "FILE DELETE ERROR:",
                    e
                )

        # --------------------------------------------------
        # OPTIONAL: DELETE DETECTED IMAGE
        # --------------------------------------------------

        filename_without_extension = os.path.splitext(
            filename
        )[0]

        detected_candidates = []

        for detected_name in os.listdir(
            DETECTED_FOLDER
        ):

            detected_without_extension = os.path.splitext(
                detected_name
            )[0]

            if (
                filename_without_extension
                in detected_without_extension
            ):

                detected_candidates.append(
                    detected_name
                )

        for detected_name in detected_candidates:

            detected_path = os.path.join(
                DETECTED_FOLDER,
                detected_name
            )

            try:

                os.remove(
                    detected_path
                )

                print(
                    "Deleted detected file:",
                    detected_path
                )

            except Exception as e:

                print(
                    "DETECTED FILE DELETE ERROR:",
                    e
                )

        # --------------------------------------------------
        # REDIRECT BACK TO GALLERY
        # --------------------------------------------------

        flash("Media file deleted successfully.", "success")

        return redirect(
            url_for(
                "media_gallery",
                project_id=project_id
            )
        )

    except Exception as e:

        print()
        print("=" * 60)
        print("DELETE MEDIA ERROR")
        print("=" * 60)
        print(
            str(e)
        )
        print("=" * 60)

        if connection:

            connection.close()

        return redirect(
            url_for("media_gallery")
        )


# ==========================================================
# SERVE UPLOADED FILES
# ==========================================================

@app.route(
    "/uploads/<path:filename>"
)

def uploaded_file(filename):

    return send_from_directory(

        app.config["UPLOAD_FOLDER"],

        filename

    )


# ==========================================================
# SERVE DETECTED IMAGES
# ==========================================================

@app.route(
    "/detected/<path:filename>"
)

def detected_file(filename):

    return send_from_directory(

        DETECTED_FOLDER,

        filename

    )


# ==========================================================
# SERVE TRACKED VIDEOS
# ==========================================================

@app.route(
    "/tracked/<path:filename>"
)

def tracked_file(filename):

    print()
    print("=" * 60)
    print("TRACKED VIDEO REQUEST")
    print("=" * 60)

    print(
        "Requested filename:",
        filename
    )

    print(
        "Tracked folder:",
        TRACKED_FOLDER
    )

    full_path = os.path.join(

        TRACKED_FOLDER,

        filename

    )

    print(
        "Full file path:",
        full_path
    )

    print(
        "File exists:",
        os.path.exists(
            full_path
        )
    )

    if os.path.exists(
        full_path
    ):

        print(
            "File size:",
            os.path.getsize(
                full_path
            ),
            "bytes"
        )

    print("=" * 60)

    if not os.path.exists(
        full_path
    ):

        return (
            "Tracked video not found.",
            404
        )

    return send_from_directory(

        TRACKED_FOLDER,

        filename,

        conditional=True

    )



# ==========================================================
# AI ANALYSIS PAGE
# ==========================================================

@app.route("/ai-analysis")
def ai_analysis():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    projects = get_user_projects(session["user_id"])

    return render_template(
        "ai-analysis.html",
        projects=projects,
        selected_project=None,
        analysis=None,
        media_results=[],
        object_summary={}
    )


# ==========================================================
# RUN AI ANALYSIS USING UPLOADED MEDIA
# ==========================================================

@app.route("/run-ai-analysis", methods=["POST"])
def run_ai_analysis():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    project_id = request.form.get("project_id", "").strip()

    # ------------------------------------------------------
    # VERIFY THAT THE PROJECT BELONGS TO THE LOGGED-IN USER
    # ------------------------------------------------------

    selected_project = get_user_project(project_id, user_id)

    if selected_project is None:
        return redirect(url_for("ai_analysis"))

    projects = get_user_projects(user_id)
    media_rows = get_project_media(project_id)

    media_results = []
    object_summary = {}
    activity_scores = []

    image_extensions = {".jpg", ".jpeg", ".png"}
    video_extensions = {".mp4", ".avi", ".mov", ".mkv"}

    # ------------------------------------------------------
    # ANALYZE EACH FILE LINKED TO THIS PROJECT
    # ------------------------------------------------------

    for media in media_rows:

        filename = media["filename"]
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        extension = os.path.splitext(filename)[1].lower()

        if extension in image_extensions:
            media_type = "Image"
        elif extension in video_extensions:
            media_type = "Video"
        else:
            media_results.append({
                "filename": filename,
                "type": "File",
                "activity": None,
                "objects": [],
                "object_counts": {},
                "result_filename": None,
                "frames": None,
                "error": "This file type is not supported for AI analysis."
            })
            continue

        # Report missing files instead of silently skipping them.
        if not os.path.isfile(file_path):
            media_results.append({
                "filename": filename,
                "type": media_type,
                "activity": None,
                "objects": [],
                "object_counts": {},
                "result_filename": None,
                "frames": None,
                "error": "The uploaded file could not be found in the uploads folder."
            })
            continue

        try:

            # --------------------------------------------------
            # IMAGE ANALYSIS
            # --------------------------------------------------

            if media_type == "Image":

                detected_path, detected_objects, activity = (
                    detect_objects(file_path)
                )

                if not isinstance(detected_objects, list):
                    detected_objects = []

                activity = int(activity or 0)
                activity = max(0, min(activity, 100))

                activity_scores.append(activity)

                image_counts = {}

                for obj in detected_objects:

                    if not isinstance(obj, dict):
                        continue

                    name = str(obj.get("name") or "unknown")

                    image_counts[name] = (
                        image_counts.get(name, 0) + 1
                    )

                    object_summary[name] = (
                        object_summary.get(name, 0) + 1
                    )

                result_filename = (
                    os.path.basename(detected_path)
                    if detected_path
                    and os.path.isfile(detected_path)
                    else None
                )

                media_results.append({
                    "filename": filename,
                    "type": "Image",
                    "activity": activity,
                    "objects": detected_objects,
                    "object_counts": image_counts,
                    "result_filename": result_filename,
                    "frames": None,
                    "error": None
                })

            # --------------------------------------------------
            # VIDEO ANALYSIS
            # --------------------------------------------------

            elif media_type == "Video":

                tracker_result = track_objects(file_path)

                if not isinstance(tracker_result, dict):
                    raise ValueError(
                        "The video tracker returned an unexpected result."
                    )

                activity = int(
                    tracker_result.get("activity", 0) or 0
                )
                activity = max(0, min(activity, 100))

                raw_counts = tracker_result.get(
                    "object_counts", {}
                )

                if not isinstance(raw_counts, dict):
                    raw_counts = {}

                video_counts = {}

                for name, count in raw_counts.items():

                    try:
                        count = max(0, int(count))
                    except (ValueError, TypeError):
                        continue

                    name = str(name)
                    video_counts[name] = count

                    object_summary[name] = (
                        object_summary.get(name, 0) + count
                    )

                tracked_path = tracker_result.get("video_path")

                result_filename = (
                    os.path.basename(tracked_path)
                    if tracked_path
                    and os.path.isfile(tracked_path)
                    else None
                )

                frames = tracker_result.get("frames", 0)

                try:
                    frames = max(0, int(frames or 0))
                except (ValueError, TypeError):
                    frames = 0

                activity_scores.append(activity)

                media_results.append({
                    "filename": filename,
                    "type": "Video",
                    "activity": activity,
                    "objects": [],
                    "object_counts": video_counts,
                    "result_filename": result_filename,
                    "frames": frames,
                    "error": (
                        "AI tracking completed, but the processed video "
                        "could not be found."
                        if result_filename is None
                        else None
                    )
                })

        except Exception as e:

            print(
                f"AI analysis failed for {filename}: {e}"
            )

            media_results.append({
                "filename": filename,
                "type": media_type,
                "activity": None,
                "objects": [],
                "object_counts": {},
                "result_filename": None,
                "frames": None,
                "error": (
                    "Analysis failed for this file. "
                    "Check the terminal for details."
                )
            })

    # ------------------------------------------------------
    # CALCULATE AVERAGE AI ACTIVITY SCORE
    # ------------------------------------------------------

    activity_score = (
        round(sum(activity_scores) / len(activity_scores))
        if activity_scores
        else None
    )

    # ------------------------------------------------------
    # KEEP SAVED PROJECT PROGRESS SEPARATE FROM AI ACTIVITY
    # ------------------------------------------------------

    try:
        project_progress = int(
            selected_project["progress"] or 0
        )
    except (ValueError, TypeError, KeyError):
        project_progress = 0

    project_progress = max(0, min(project_progress, 100))

    project_status = calculate_status(project_progress)

    # ------------------------------------------------------
    # PREPARE ANALYSIS SUMMARY
    # ------------------------------------------------------

    analyzed_media = len(activity_scores)
    total_media = len(media_rows)
    failed_media = total_media - analyzed_media

    if total_media == 0:
        issue_message = (
            "No media is linked to this project. "
            "Upload an image or video and run the analysis again."
        )
    elif analyzed_media == 0:
        issue_message = (
            "No files were analyzed successfully. "
            "Review the per-file error messages below."
        )
    elif failed_media > 0:
        issue_message = (
            f"{analyzed_media} of {total_media} files were analyzed "
            f"successfully. {failed_media} file(s) could not be analyzed. "
            "Review their error messages below."
        )
    else:
        issue_message = (
            "All linked files were analyzed successfully. "
            "Review object detections and activity scores. "
            "These results alone do not confirm construction completion."
        )

    analysis = {
        "progress": project_progress,
        "status": project_status,
        "activity_score": activity_score,
        "total_media": total_media,
        "analyzed_media": analyzed_media,
        "safety": (
            "The current object detector does not reliably confirm "
            "PPE use or overall safety compliance. "
            "A human safety inspection is still required."
        ),
        "equipment": (
            "Detected object counts are shown below. "
            "Detection depends on the model's trained classes "
            "and the quality of the uploaded media."
        ),
        "materials": (
            "The current detector does not reliably verify "
            "construction material types or quantities."
        ),
        "issue": issue_message
    }

    # ------------------------------------------------------
    # DISPLAY RESULTS
    # ------------------------------------------------------

    return render_template(
        "ai-analysis.html",
        projects=projects,
        selected_project=selected_project,
        analysis=analysis,
        media_results=media_results,
        object_summary=object_summary
    )




# ==========================================================
# REPORTS
# ==========================================================

def normalized_progress(project):
    """Return a project's progress clamped to a 0-100 integer."""

    try:
        value = float(project["progress"] or 0)
    except (TypeError, ValueError):
        value = 0

    return int(max(0, min(100, value)))


def build_report_date():
    return datetime.now()


def report_identifier(user_id):
    return (
        "SIM-"
        + datetime.now().strftime("%Y%m%d-%H%M")
        + "-"
        + str(user_id or "0").zfill(4)
    )


@app.route("/reports")
def reports():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    projects = get_user_projects(session["user_id"])

    total_projects = len(projects)
    on_track = 0
    at_risk = 0
    delayed = 0

    progress_values = []

    for project in projects:

        status = project["status"]

        if status == "On Track":
            on_track += 1
        elif status == "At Risk":
            at_risk += 1
        elif status == "Delayed":
            delayed += 1

        progress_values.append(normalized_progress(project))

    total_progress = sum(progress_values)

    avg_progress = (
        round(total_progress / total_projects)
        if total_projects
        else 0
    )

    on_track_percent = (
        round(on_track / total_projects * 100)
        if total_projects
        else 0
    )

    at_risk_percent = (
        round(at_risk / total_projects * 100)
        if total_projects
        else 0
    )

    delayed_percent = (
        round(delayed / total_projects * 100)
        if total_projects
        else 0
    )

    on_target_count = sum(
        1
        for value in progress_values
        if value >= 70
    )

    below_target_count = total_projects - on_target_count

    sorted_progress = sorted(progress_values)

    if not sorted_progress:
        median_progress = 0
    elif total_projects % 2:
        median_progress = sorted_progress[total_projects // 2]
    else:
        middle = total_projects // 2
        median_progress = round(
            (sorted_progress[middle - 1] + sorted_progress[middle]) / 2
        )

    average_gap = (
        round(
            sum(max(0, 70 - value) for value in progress_values)
            / total_projects
        )
        if total_projects
        else 0
    )

    completion_bands = []

    for label, tone, lower, upper in (
        ("75–100%", "is-success", 75, 100),
        ("50–74%", "is-warning", 50, 74),
        ("25–49%", "is-warning", 25, 49),
        ("0–24%", "is-danger", 0, 24),
    ):

        count = sum(
            1
            for value in progress_values
            if lower <= value <= upper
        )

        completion_bands.append({
            "label": label,
            "tone": tone,
            "count": count,
            "percent": (
                round(count / total_projects * 100)
                if total_projects
                else 0
            ),
        })

    health_score = (
        round((on_track_percent * 0.6) + (avg_progress * 0.4))
        if total_projects
        else 0
    )

    if health_score >= 75:
        health_label = "Healthy"
        health_tone = "success"
    elif health_score >= 50:
        health_label = "Needs attention"
        health_tone = "warning"
    else:
        health_label = "Critical"
        health_tone = "danger"

    flagged_projects = sorted(
        (
            project
            for project in projects
            if project["status"] in ("At Risk", "Delayed")
        ),
        key=normalized_progress
    )

    top_project = (
        max(projects, key=normalized_progress)
        if projects
        else None
    )

    attention_project = (
        min(projects, key=normalized_progress)
        if projects
        else None
    )

    top_project_progress = (
        normalized_progress(top_project)
        if top_project
        else 0
    )

    attention_project_progress = (
        normalized_progress(attention_project)
        if attention_project
        else 0
    )

    generated_dt = build_report_date()

    return render_template(
        "reports.html",
        projects=projects,
        total_projects=total_projects,
        on_track=on_track,
        at_risk=at_risk,
        delayed=delayed,
        flagged_count=at_risk + delayed,
        avg_progress=avg_progress,
        on_track_percent=on_track_percent,
        at_risk_percent=at_risk_percent,
        delayed_percent=delayed_percent,
        health_score=health_score,
        health_label=health_label,
        health_tone=health_tone,
        on_target_count=on_target_count,
        below_target_count=below_target_count,
        median_progress=median_progress,
        average_gap=average_gap,
        completion_bands=completion_bands,
        flagged_projects=flagged_projects,
        top_project=top_project,
        top_project_progress=top_project_progress,
        attention_project=attention_project,
        attention_project_progress=attention_project_progress,
        attention_gap=max(0, 70 - attention_project_progress),
        report_id=report_identifier(session.get("user_id")),
        generated_at=generated_dt.strftime("%d %b %Y, %H:%M"),
        generated_date=generated_dt.strftime("%d %b %Y"),
        generated_time=generated_dt.strftime("%H:%M"),
        user_name=session.get("user_name")
    )


# ==========================================================
# EXPORT REPORT AS CSV
# ==========================================================

@app.route("/reports/export.csv")
def export_reports_csv():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    projects = get_user_projects(session["user_id"])

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Project",
        "Location",
        "Status",
        "Progress (%)",
        "Target gap (pts)",
        "Created at",
        "Description",
    ])

    for project in projects:

        progress = normalized_progress(project)

        writer.writerow([
            project["name"],
            project["location"],
            project["status"],
            progress,
            max(0, 70 - progress),
            project["created_at"] or "",
            project["description"] or "",
        ])

    filename = (
        "smartinfra-report-"
        + datetime.now().strftime("%Y%m%d-%H%M")
        + ".csv"
    )

    # Prefix a UTF-8 BOM so Excel opens the file with correct encoding.
    body = "\ufeff" + output.getvalue()

    return Response(
        body,
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}"
            )
        }
    )



# ==========================================================
# ALERTS
# ==========================================================

@app.route("/alerts")
def alerts():

    if not session.get("logged_in"):

        return redirect(
            url_for("login")
        )

    projects = get_user_projects(
        session["user_id"]
    )

    alert_projects = [

        project

        for project in projects

        if project["status"]
        in [
            "At Risk",
            "Delayed"
        ]

    ]

    delayed_projects = [
        project
        for project in alert_projects
        if project["status"] == "Delayed"
    ]

    risk_projects = [
        project
        for project in alert_projects
        if project["status"] == "At Risk"
    ]

    on_track_count = sum(
        1
        for project in projects
        if project["status"] == "On Track"
    )

    total_progress = 0

    for project in projects:

        try:
            value = float(project["progress"] or 0)
        except (TypeError, ValueError):
            value = 0

        total_progress += max(0, min(100, value))

    avg_progress = (
        round(total_progress / len(projects))
        if projects
        else 0
    )

    return render_template(

        "alerts.html",

        projects=projects,

        alert_projects=alert_projects,

        delayed_projects=delayed_projects,

        risk_projects=risk_projects,

        on_track_count=on_track_count,

        total_projects=len(projects),

        avg_progress=avg_progress

    )



# ==========================================================
# SETTINGS AND PROFILE MANAGEMENT
# ==========================================================

@app.route("/settings", methods=["GET", "POST"])
def settings():

    # Check login
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session.get("user_id")

    error = None
    success = None

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        # Validate name
        if not name:
            error = "Please enter your full name."

        elif len(name) > 100:
            error = "Name cannot exceed 100 characters."

        # Validate email
        elif not email:
            error = "Please enter your Gmail address."

        elif len(email) > 254 or not email.endswith("@gmail.com"):
            error = "Please enter a valid Gmail address ending in @gmail.com."

        else:
            connection = None

            try:
                connection = sqlite3.connect(DATABASE)
                connection.row_factory = sqlite3.Row
                cursor = connection.cursor()

                # Confirm that the user exists
                cursor.execute(
                    "SELECT id FROM users WHERE id = ?",
                    (user_id,)
                )

                current_user = cursor.fetchone()

                if current_user is None:
                    error = "Your account could not be found. Please log in again."

                else:
                    # Check whether another account uses this email
                    cursor.execute(
                        """
                        SELECT id
                        FROM users
                        WHERE email = ?
                        AND id != ?
                        """,
                        (email, user_id)
                    )

                    existing_user = cursor.fetchone()

                    if existing_user:
                        error = "This Gmail address is already used by another account."

                    else:
                        # Update only the logged-in user's profile
                        cursor.execute(
                            """
                            UPDATE users
                            SET name = ?, email = ?
                            WHERE id = ?
                            """,
                            (name, email, user_id)
                        )

                        connection.commit()

                        # Update the current session
                        session["user_name"] = name
                        session["gmail"] = email

                        success = "Your profile has been updated successfully!"

            except sqlite3.Error:
                if connection:
                    connection.rollback()

                app.logger.exception("Profile update failed.")
                error = "Unable to update your profile. Please try again."

            finally:
                if connection:
                    connection.close()

    return render_template(
        "settings.html",
        error=error,
        success=success
    )


# ==========================================================
# CHANGE PASSWORD
# ==========================================================

@app.route("/change-password", methods=["POST"])
def change_password():

    # Only logged-in users can change their password
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    current_password = request.form.get(
        "current_password", ""
    )

    new_password = request.form.get(
        "new_password", ""
    )

    confirm_password = request.form.get(
        "confirm_password", ""
    )

    
    # Validate empty fields
    if not current_password or not new_password or not confirm_password:
        return render_template(
            "settings.html",
            password_error="Please fill in all password fields."
        )

    # Strong password validation
    if len(new_password) < 8:
        return render_template(
            "settings.html",
            password_error="Password must contain at least 8 characters."
        )

    if len(new_password) > 128:
        return render_template(
            "settings.html",
            password_error="Password cannot exceed 128 characters."
        )

    if not re.search(r"[A-Z]", new_password):
        return render_template(
            "settings.html",
            password_error="Include at least one uppercase letter (A-Z)."
        )

    if not re.search(r"[a-z]", new_password):
        return render_template(
            "settings.html",
            password_error="Include at least one lowercase letter (a-z)."
        )

    if not re.search(r"\d", new_password):
        return render_template(
            "settings.html",
            password_error="Include at least one number (0-9)."
        )

    if not re.search(r"[^A-Za-z0-9]", new_password):
        return render_template(
            "settings.html",
            password_error="Include at least one special character, such as ! or @."
        )

    if new_password != confirm_password:
        return render_template(
            "settings.html",
            password_error="New passwords do not match."
        )

    if current_password == new_password:
        return render_template(
            "settings.html",
            password_error="Your new password must differ from your current password."
        )

    user_id = session.get("user_id")

    # Use the existing SQLite database beside app.py
    database_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "smartinfra.db"
    )

    connection = None

    try:
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row

        user = connection.execute(
            "SELECT id, password FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

        if user is None:
            return render_template(
                "settings.html",
                password_error="User account not found. Please log in again."
            )

        # Verify the current password using Werkzeug hashing
        if not check_password_hash(
            user["password"],
            current_password
        ):
            return render_template(
                "settings.html",
                password_error="Your current password is incorrect."
            )

        # Store a hash, never the plain-text password
        password_hash = generate_password_hash(new_password)

        connection.execute(
            "UPDATE users SET password = ? WHERE id = ?",
            (password_hash, user_id)
        )

        connection.commit()

        return render_template(
            "settings.html",
            password_success="Password changed successfully."
        )

    except sqlite3.Error:
        if connection is not None:
            connection.rollback()

        app.logger.exception("Password update failed")

        return render_template(
            "settings.html",
            password_error="Unable to change the password. Please try again."
        )

    finally:
        if connection is not None:
            connection.close()



# ==========================================================
# UPDATE PREFERENCES
# ==========================================================

@app.route("/settings/preferences", methods=["POST"])
def update_preferences():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session.get("user_id")
    form_type = request.form.get("form_type", "").strip()

    updates = {}
    anchor = "preferences"

    if form_type == "appearance":

        accent = request.form.get("accent", "teal")
        density = request.form.get("density", "comfortable")

        updates["accent"] = (
            accent if accent in SETTINGS_ACCENTS else "teal"
        )

        updates["density"] = (
            density if density in SETTINGS_DENSITIES
            else "comfortable"
        )

        updates["reduce_motion"] = (
            1 if request.form.get("reduce_motion") else 0
        )

        updates["show_email"] = (
            1 if request.form.get("show_email") else 0
        )

        anchor = "appearance"

    elif form_type == "notifications":

        for key in (
            "email_alerts",
            "deadline_reminders",
            "weekly_digest",
            "show_alert_badge"
        ):
            updates[key] = (
                1 if request.form.get(key) else 0
            )

        anchor = "notifications"

    elif form_type == "workspace":

        start_page = request.form.get(
            "start_page",
            "dashboard"
        )

        date_format = request.form.get(
            "date_format",
            "DD MMM YYYY"
        )

        updates["start_page"] = (
            start_page if start_page in SETTINGS_START_PAGES
            else "dashboard"
        )

        updates["date_format"] = (
            date_format if date_format in SETTINGS_DATE_FORMATS
            else "DD MMM YYYY"
        )

        updates["confirm_delete"] = (
            1 if request.form.get("confirm_delete") else 0
        )

        updates["show_project_descriptions"] = (
            1 if request.form.get("show_project_descriptions")
            else 0
        )

        anchor = "workspace"

    if not updates:

        flash(
            "No preference changes were submitted.",
            "warning"
        )

        return redirect(url_for("settings"))

    saved = update_user_settings(user_id, updates)

    if saved is None:

        flash(
            "Unable to save your preferences. Please try again.",
            "error"
        )

    else:

        flash("Preferences saved.", "success")

    return redirect(
        url_for("settings") + "#" + anchor
    )


# ==========================================================
# RESET PREFERENCES
# ==========================================================

@app.route("/settings/preferences/reset", methods=["POST"])
def reset_preferences():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    reset = reset_user_settings(session.get("user_id"))

    if reset is None:

        flash(
            "Unable to reset your preferences. Please try again.",
            "error"
        )

    else:

        flash(
            "Preferences restored to their defaults.",
            "success"
        )

    return redirect(url_for("settings"))


# ==========================================================
# EXPORT USER DATA
# ==========================================================

@app.route("/settings/export")
def export_data():

    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session.get("user_id")

    connection = None

    try:

        connection = sqlite3.connect(DATABASE)
        connection.row_factory = sqlite3.Row

        user = connection.execute(
            """
            SELECT id, name, email, created_at
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

        preferences = connection.execute(
            """
            SELECT *
            FROM user_settings
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()

        projects = connection.execute(
            """
            SELECT *
            FROM projects
            WHERE user_id = ?
            ORDER BY id
            """,
            (user_id,)
        ).fetchall()

        media = connection.execute(
            """
            SELECT media.*
            FROM media
            JOIN projects ON projects.id = media.project_id
            WHERE projects.user_id = ?
            ORDER BY media.id
            """,
            (user_id,)
        ).fetchall()

        payload = {
            "application": "SmartInfra Monitor",
            "exported_at": datetime.now().isoformat(
                timespec="seconds"
            ),
            "account": dict(user) if user else {},
            "preferences": (
                dict(preferences)
                if preferences
                else get_user_settings(user_id)
            ),
            "projects": [
                dict(project)
                for project in projects
            ],
            "media": [
                dict(item)
                for item in media
            ],
        }

        body = json.dumps(
            payload,
            indent=2,
            default=str
        )

        filename = (
            "smartinfra-export-"
            + datetime.now().strftime("%Y%m%d-%H%M")
            + ".json"
        )

        return Response(
            body,
            mimetype="application/json",
            headers={
                "Content-Disposition": (
                    f"attachment; filename={filename}"
                )
            }
        )

    except sqlite3.Error:

        app.logger.exception("Data export failed")

        flash(
            "Unable to export your data. Please try again.",
            "error"
        )

        return redirect(url_for("settings"))

    finally:

        if connection is not None:
            connection.close()



# ==========================================================
# RUN APPLICATION
# ==========================================================

if __name__ == "__main__":

    app.run(

        debug=True,

        host="127.0.0.1",

        port=5000

    )