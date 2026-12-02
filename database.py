
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime


DATABASE = "smartinfra.db"


# ==========================================================
# DEFAULT USER PREFERENCES
# ==========================================================

USER_SETTINGS_DEFAULTS = {
    "accent": "teal",
    "density": "comfortable",
    "reduce_motion": 0,
    "show_email": 1,
    "show_alert_badge": 1,
    "start_page": "dashboard",
    "confirm_delete": 1,
    "show_project_descriptions": 1,
    "email_alerts": 1,
    "deadline_reminders": 1,
    "weekly_digest": 0,
    "date_format": "DD MMM YYYY",
}

USER_SETTINGS_COLUMNS = {
    "accent": "TEXT DEFAULT 'teal'",
    "density": "TEXT DEFAULT 'comfortable'",
    "reduce_motion": "INTEGER DEFAULT 0",
    "show_email": "INTEGER DEFAULT 1",
    "show_alert_badge": "INTEGER DEFAULT 1",
    "start_page": "TEXT DEFAULT 'dashboard'",
    "confirm_delete": "INTEGER DEFAULT 1",
    "show_project_descriptions": "INTEGER DEFAULT 1",
    "email_alerts": "INTEGER DEFAULT 1",
    "deadline_reminders": "INTEGER DEFAULT 1",
    "weekly_digest": "INTEGER DEFAULT 0",
    "date_format": "TEXT DEFAULT 'DD MMM YYYY'",
}


# ==========================================================
# DATABASE CONNECTION
# ==========================================================

def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ==========================================================
# CREATE / UPDATE DATABASE
# ==========================================================

def create_database():

    connection = get_connection()
    cursor = connection.cursor()

    # ------------------------------------------------------
    # USERS TABLE
    # ------------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT
        )
    """)

    # ------------------------------------------------------
    # USER SETTINGS TABLE
    # ------------------------------------------------------

    settings_columns_sql = ",\n            ".join(
        f"{column_name} {column_type}"
        for column_name, column_type in USER_SETTINGS_COLUMNS.items()
    )

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS user_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            {settings_columns_sql},
            updated_at TEXT
        )
    """)

    # Add any preference columns introduced after the table was created.
    cursor.execute("PRAGMA table_info(user_settings)")
    existing_setting_columns = [
        row["name"]
        for row in cursor.fetchall()
    ]

    for column_name, column_type in USER_SETTINGS_COLUMNS.items():
        if column_name not in existing_setting_columns:
            cursor.execute(
                f"ALTER TABLE user_settings ADD COLUMN "
                f"{column_name} {column_type}"
            )

    # ------------------------------------------------------
    # PROJECTS TABLE
    # ------------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            description TEXT DEFAULT '',
            progress INTEGER DEFAULT 0,
            status TEXT DEFAULT 'On Track',
            created_at TEXT
        )
    """)

    # ------------------------------------------------------
    # IMPORTANT DATABASE MIGRATION
    # ------------------------------------------------------
    # Your old database was created without some columns.
    # These checks add missing columns without deleting data.

    cursor.execute("PRAGMA table_info(projects)")
    project_columns = [
        row["name"]
        for row in cursor.fetchall()
    ]

    if "user_id" not in project_columns:
        cursor.execute(
            "ALTER TABLE projects ADD COLUMN user_id INTEGER"
        )

    if "description" not in project_columns:
        cursor.execute(
            "ALTER TABLE projects ADD COLUMN description TEXT DEFAULT ''"
        )

    if "progress" not in project_columns:
        cursor.execute(
            "ALTER TABLE projects ADD COLUMN progress INTEGER DEFAULT 0"
        )

    if "status" not in project_columns:
        cursor.execute(
            "ALTER TABLE projects ADD COLUMN status TEXT DEFAULT 'On Track'"
        )

    if "created_at" not in project_columns:
        cursor.execute(
            "ALTER TABLE projects ADD COLUMN created_at TEXT"
        )

    # ------------------------------------------------------
    # MEDIA TABLE
    # ------------------------------------------------------

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS media (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            file_type TEXT NOT NULL,
            uploaded_at TEXT
        )
    """)

    connection.commit()
    connection.close()


# ==========================================================
# USER FUNCTIONS
# ==========================================================

def create_user(name, email, password):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        hashed_password = generate_password_hash(password)

        cursor.execute("""
            INSERT INTO users
            (name, email, password, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            name,
            email,
            hashed_password,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        connection.commit()

        user_id = cursor.lastrowid

        connection.close()

        return user_id

    except sqlite3.IntegrityError:

        connection.close()

        return None

    except Exception as e:

        print("CREATE USER ERROR:", e)

        connection.close()

        return None


def get_user(email):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM users
        WHERE email = ?
    """, (email,))

    user = cursor.fetchone()

    connection.close()

    return user


def verify_user(email, password):

    user = get_user(email)

    if user is None:
        return None

    try:

        if check_password_hash(
            user["password"],
            password
        ):
            return user

    except Exception as e:

        print("LOGIN ERROR:", e)

    return None


# ==========================================================
# USER SETTINGS FUNCTIONS
# ==========================================================

def get_user_settings(user_id):

    connection = get_connection()

    try:

        row = connection.execute(
            "SELECT * FROM user_settings WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        if row is None:

            connection.execute(
                """
                INSERT INTO user_settings (user_id, updated_at)
                VALUES (?, ?)
                """,
                (
                    user_id,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                )
            )

            connection.commit()

            row = connection.execute(
                "SELECT * FROM user_settings WHERE user_id = ?",
                (user_id,)
            ).fetchone()

        settings = dict(USER_SETTINGS_DEFAULTS)

        if row is not None:

            for key in USER_SETTINGS_DEFAULTS:

                if key in row.keys() and row[key] is not None:
                    settings[key] = row[key]

        return settings

    except Exception as e:

        print("GET USER SETTINGS ERROR:", e)

        return dict(USER_SETTINGS_DEFAULTS)

    finally:

        connection.close()


def update_user_settings(user_id, updates):

    clean_updates = {
        key: value
        for key, value in updates.items()
        if key in USER_SETTINGS_DEFAULTS
    }

    if not clean_updates:
        return get_user_settings(user_id)

    connection = get_connection()

    try:

        connection.execute(
            """
            INSERT OR IGNORE INTO user_settings (user_id, updated_at)
            VALUES (?, ?)
            """,
            (
                user_id,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
        )

        assignments = ", ".join(
            f"{key} = ?"
            for key in clean_updates
        )

        parameters = list(clean_updates.values()) + [
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            user_id
        ]

        connection.execute(
            f"""
            UPDATE user_settings
            SET {assignments}, updated_at = ?
            WHERE user_id = ?
            """,
            parameters
        )

        connection.commit()

    except Exception as e:

        connection.rollback()

        print("UPDATE USER SETTINGS ERROR:", e)

        return None

    finally:

        connection.close()

    return get_user_settings(user_id)


def reset_user_settings(user_id):

    connection = get_connection()

    try:

        connection.execute(
            """
            INSERT OR IGNORE INTO user_settings (user_id, updated_at)
            VALUES (?, ?)
            """,
            (
                user_id,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
        )

        assignments = ", ".join(
            f"{key} = ?"
            for key in USER_SETTINGS_DEFAULTS
        )

        parameters = list(USER_SETTINGS_DEFAULTS.values()) + [
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            user_id
        ]

        connection.execute(
            f"""
            UPDATE user_settings
            SET {assignments}, updated_at = ?
            WHERE user_id = ?
            """,
            parameters
        )

        connection.commit()

    except Exception as e:

        connection.rollback()

        print("RESET USER SETTINGS ERROR:", e)

        return None

    finally:

        connection.close()

    return get_user_settings(user_id)


# ==========================================================
# PROJECT FUNCTIONS
# ==========================================================

def create_project(
    user_id,
    name,
    location,
    description=""
):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            INSERT INTO projects
            (
                user_id,
                name,
                location,
                description,
                progress,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            name,
            location,
            description,
            0,
            "On Track",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        connection.commit()

        project_id = cursor.lastrowid

        connection.close()

        return project_id

    except Exception as e:

        print("CREATE PROJECT ERROR:", e)

        connection.close()

        return None


# ==========================================================
# GET ALL PROJECTS
# ==========================================================

def get_all_projects():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM projects
        ORDER BY id DESC
    """)

    projects = cursor.fetchall()

    connection.close()

    return projects


# ==========================================================
# GET USER PROJECTS
# ==========================================================

def get_user_projects(user_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM projects
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,))

    projects = cursor.fetchall()

    connection.close()

    return projects


# ==========================================================
# GET PROJECT
# ==========================================================

def get_project(project_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM projects
        WHERE id = ?
    """, (project_id,))

    project = cursor.fetchone()

    connection.close()

    return project


# ==========================================================
# GET USER PROJECT
# ==========================================================

def get_user_project(project_id, user_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM projects
        WHERE id = ?
        AND user_id = ?
    """, (
        project_id,
        user_id
    ))

    project = cursor.fetchone()

    connection.close()

    return project


# ==========================================================
# UPDATE PROJECT
# ==========================================================

def update_project(
    project_id,
    progress,
    status
):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE projects
        SET progress = ?,
            status = ?
        WHERE id = ?
    """, (
        progress,
        status,
        project_id
    ))

    connection.commit()
    connection.close()


# ==========================================================
# SAVE MEDIA
# ==========================================================

def save_media(
    project_id,
    filename,
    file_type
):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO media
        (
            project_id,
            filename,
            file_type,
            uploaded_at
        )
        VALUES (?, ?, ?, ?)
    """, (
        project_id,
        filename,
        file_type,
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    connection.commit()

    media_id = cursor.lastrowid

    connection.close()

    return media_id


# ==========================================================
# GET PROJECT MEDIA
# ==========================================================

def get_project_media(project_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM media
        WHERE project_id = ?
        ORDER BY id DESC
    """, (project_id,))

    media = cursor.fetchall()

    connection.close()

    return media


# ==========================================================
# DELETE MEDIA
# ==========================================================

def delete_media(media_id):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            DELETE FROM media
            WHERE id = ?
        """, (media_id,))

        connection.commit()

        deleted = cursor.rowcount > 0

        connection.close()

        return deleted

    except Exception as e:

        print("DELETE MEDIA ERROR:", e)

        connection.close()

        return False

# ==========================================================
# INITIALIZE DATABASE
# ==========================================================
    
create_database()