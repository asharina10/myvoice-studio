"""
MyVoice Studio - Project Storage Engine
SQLite database + structured filesystem persistence across restarts.
"""

import json
import shutil
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from core.config import DATA_DIR, PROJECTS_DIR, VOICE_PROFILES_DIR

DB_PATH = DATA_DIR / "myvoice_studio.db"


def get_db_connection() -> sqlite3.Connection:
    """Creates a SQLite connection with WAL mode enabled for robustness."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Initializes the database schema if tables do not exist."""
    with get_db_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            topic TEXT NOT NULL,
            settings_json TEXT NOT NULL,
            current_stage TEXT NOT NULL DEFAULT 'topic',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS slides (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            slide_number INTEGER NOT NULL,
            title TEXT NOT NULL,
            bullet_points_json TEXT NOT NULL,
            explanation TEXT,
            example TEXT,
            definition TEXT,
            conclusion TEXT,
            references_text TEXT,
            image_path TEXT,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS narrations (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            slide_number INTEGER NOT NULL,
            original_script TEXT NOT NULL,
            current_script TEXT NOT NULL,
            is_approved INTEGER DEFAULT 0,
            audio_path TEXT,
            duration_seconds REAL DEFAULT 0.0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS script_versions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            slide_number INTEGER NOT NULL,
            version_number INTEGER NOT NULL,
            instruction TEXT NOT NULL,
            script_text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS voice_profiles (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            audio_path TEXT NOT NULL,
            sample_rate INTEGER DEFAULT 24000,
            duration_seconds REAL DEFAULT 0.0,
            quality_score REAL DEFAULT 0.0,
            is_authorized INTEGER DEFAULT 1,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS video_artifacts (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            resolution TEXT DEFAULT '1080p',
            aspect_ratio TEXT DEFAULT '16:9',
            video_path TEXT NOT NULL,
            srt_path TEXT,
            vtt_path TEXT,
            duration_seconds REAL DEFAULT 0.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        """)


# Initialize DB on module import
init_db()


class ProjectStorage:
    """High-level storage operations for projects, slides, scripts, audio and video."""

    @staticmethod
    def get_project_dir(project_id: str) -> Path:
        """Returns the dedicated directory for the given project, creating subdirs."""
        p_dir = PROJECTS_DIR / project_id
        for subdir in ("pptx", "slides_img", "audio", "subtitles", "video"):
            (p_dir / subdir).mkdir(parents=True, exist_ok=True)
        return p_dir

    @classmethod
    def create_project(cls, name: str, topic: str, settings: Dict[str, Any]) -> str:
        """Creates a new project record and filesystem layout."""
        project_id = str(uuid.uuid4())[:8]
        cls.get_project_dir(project_id)

        with get_db_connection() as conn:
            conn.execute(
                """
                INSERT INTO projects (id, name, topic, settings_json, current_stage)
                VALUES (?, ?, ?, ?, 'topic')
                """,
                (project_id, name, topic, json.dumps(settings)),
            )
        return project_id

    @staticmethod
    def get_project(project_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves project details by id."""
        with get_db_connection() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                return None
            p = dict(row)
            p["settings"] = json.loads(p["settings_json"]) if p.get("settings_json") else {}
            return p

    @staticmethod
    def list_projects() -> List[Dict[str, Any]]:
        """Lists all projects ordered by most recent update."""
        with get_db_connection() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            projects = []
            for r in rows:
                p = dict(r)
                p["settings"] = json.loads(p["settings_json"]) if p.get("settings_json") else {}
                projects.append(p)
            return projects

    @staticmethod
    def update_project_stage(project_id: str, stage: str) -> None:
        """Updates the current workflow stage of a project."""
        with get_db_connection() as conn:
            conn.execute(
                "UPDATE projects SET current_stage = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (stage, project_id),
            )

    @staticmethod
    def rename_project(project_id: str, new_name: str) -> bool:
        """Renames a project."""
        with get_db_connection() as conn:
            cur = conn.execute(
                "UPDATE projects SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (new_name, project_id),
            )
            return cur.rowcount > 0

    @staticmethod
    def delete_project(project_id: str) -> bool:
        """Deletes a project record and its associated directory and database entries."""
        with get_db_connection() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            if cur.rowcount > 0:
                p_dir = PROJECTS_DIR / project_id
                if p_dir.exists():
                    shutil.rmtree(p_dir, ignore_errors=True)
                return True
            return False

    # Slide storage
    @staticmethod
    def save_slides(project_id: str, slides_data: List[Dict[str, Any]]) -> None:
        """Overwrites or saves structured slides for a project."""
        with get_db_connection() as conn:
            conn.execute("DELETE FROM slides WHERE project_id = ?", (project_id,))
            for idx, s in enumerate(slides_data, start=1):
                conn.execute(
                    """
                    INSERT INTO slides (
                        id, project_id, slide_number, title, bullet_points_json,
                        explanation, example, definition, conclusion, references_text, image_path
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4())[:8],
                        project_id,
                        idx,
                        s.get("title", f"Slide {idx}"),
                        json.dumps(s.get("bullet_points", [])),
                        s.get("explanation", ""),
                        s.get("example", ""),
                        s.get("definition", ""),
                        s.get("conclusion", ""),
                        s.get("references", ""),
                        s.get("image_path", ""),
                    ),
                )
            conn.execute("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))

    @staticmethod
    def get_slides(project_id: str) -> List[Dict[str, Any]]:
        """Retrieves all slides for a project ordered by slide_number."""
        with get_db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM slides WHERE project_id = ? ORDER BY slide_number ASC",
                (project_id,),
            ).fetchall()
            slides = []
            for r in rows:
                d = dict(r)
                d["bullet_points"] = json.loads(d["bullet_points_json"]) if d.get("bullet_points_json") else []
                slides.append(d)
            return slides

    # Narration storage
    @staticmethod
    def save_narrations(project_id: str, narrations_data: List[Dict[str, Any]]) -> None:
        """Saves or updates slide-wise narration scripts."""
        with get_db_connection() as conn:
            for n in narrations_data:
                slide_num = n["slide_number"]
                script = n["script"]
                existing = conn.execute(
                    "SELECT id FROM narrations WHERE project_id = ? AND slide_number = ?",
                    (project_id, slide_num),
                ).fetchone()

                if existing:
                    conn.execute(
                        """
                        UPDATE narrations
                        SET current_script = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (script, existing["id"]),
                    )
                else:
                    n_id = str(uuid.uuid4())[:8]
                    conn.execute(
                        """
                        INSERT INTO narrations (
                            id, project_id, slide_number, original_script, current_script, is_approved
                        ) VALUES (?, ?, ?, ?, ?, 0)
                        """,
                        (n_id, project_id, slide_num, script, script),
                    )
                    # Record initial version 1
                    conn.execute(
                        """
                        INSERT INTO script_versions (
                            id, project_id, slide_number, version_number, instruction, script_text
                        ) VALUES (?, ?, ?, 1, 'Initial Generation', ?)
                        """,
                        (str(uuid.uuid4())[:8], project_id, slide_num, script),
                    )
            conn.execute("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))

    @staticmethod
    def update_single_narration(project_id: str, slide_number: int, new_script: str, instruction: str = "Manual Edit") -> None:
        """Updates narration for a single slide and saves a version history checkpoint."""
        with get_db_connection() as conn:
            row = conn.execute(
                "SELECT id FROM narrations WHERE project_id = ? AND slide_number = ?",
                (project_id, slide_number),
            ).fetchone()

            if row:
                conn.execute(
                    "UPDATE narrations SET current_script = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_script, row["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO narrations (id, project_id, slide_number, original_script, current_script)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4())[:8], project_id, slide_number, new_script, new_script),
                )

            # Count versions to determine next version number
            count_row = conn.execute(
                "SELECT COUNT(*) as cnt FROM script_versions WHERE project_id = ? AND slide_number = ?",
                (project_id, slide_number),
            ).fetchone()
            next_ver = (count_row["cnt"] if count_row else 0) + 1

            conn.execute(
                """
                INSERT INTO script_versions (id, project_id, slide_number, version_number, instruction, script_text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4())[:8], project_id, slide_number, next_ver, instruction, new_script),
            )
            conn.execute("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))

    @staticmethod
    def get_narrations(project_id: str) -> List[Dict[str, Any]]:
        """Retrieves all narrations for a project ordered by slide_number."""
        with get_db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM narrations WHERE project_id = ? ORDER BY slide_number ASC",
                (project_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def get_script_versions(project_id: str, slide_number: int) -> List[Dict[str, Any]]:
        """Gets version history for a specific slide's script."""
        with get_db_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM script_versions
                WHERE project_id = ? AND slide_number = ?
                ORDER BY version_number DESC
                """,
                (project_id, slide_number),
            ).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def approve_all_narrations(project_id: str) -> None:
        """Marks all narrations for the project as approved."""
        with get_db_connection() as conn:
            conn.execute(
                "UPDATE narrations SET is_approved = 1, updated_at = CURRENT_TIMESTAMP WHERE project_id = ?",
                (project_id,),
            )

    @staticmethod
    def update_slide_audio(project_id: str, slide_number: int, audio_path: str, duration: float) -> None:
        """Associates generated audio file with the slide narration record."""
        with get_db_connection() as conn:
            conn.execute(
                """
                UPDATE narrations
                SET audio_path = ?, duration_seconds = ?, updated_at = CURRENT_TIMESTAMP
                WHERE project_id = ? AND slide_number = ?
                """,
                (audio_path, duration, project_id, slide_number),
            )

    # Voice Profile Storage
    @staticmethod
    def create_voice_profile(name: str, audio_path: str, duration: float, sample_rate: int, quality: float, notes: str = "") -> str:
        """Stores a new voice profile record."""
        p_id = str(uuid.uuid4())[:8]
        with get_db_connection() as conn:
            conn.execute(
                """
                INSERT INTO voice_profiles (id, name, audio_path, sample_rate, duration_seconds, quality_score, is_authorized, notes)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (p_id, name, audio_path, sample_rate, duration, quality, notes),
            )
        return p_id

    @staticmethod
    def list_voice_profiles() -> List[Dict[str, Any]]:
        """Lists all registered personal voice profiles."""
        with get_db_connection() as conn:
            rows = conn.execute("SELECT * FROM voice_profiles ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def get_voice_profile(profile_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single voice profile by ID."""
        with get_db_connection() as conn:
            row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (profile_id,)).fetchone()
            return dict(row) if row else None

    @staticmethod
    def delete_voice_profile(profile_id: str) -> bool:
        """Deletes a voice profile."""
        with get_db_connection() as conn:
            cur = conn.execute("DELETE FROM voice_profiles WHERE id = ?", (profile_id,))
            return cur.rowcount > 0

    # Video artifact storage
    @staticmethod
    def save_video_artifact(project_id: str, video_path: str, srt_path: str, vtt_path: str, duration: float, resolution: str = "1080p") -> str:
        """Records exported video artifact metadata."""
        v_id = str(uuid.uuid4())[:8]
        with get_db_connection() as conn:
            conn.execute(
                """
                INSERT INTO video_artifacts (id, project_id, resolution, video_path, srt_path, vtt_path, duration_seconds)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (v_id, project_id, resolution, video_path, srt_path, vtt_path, duration),
            )
        return v_id

    @staticmethod
    def get_latest_video_artifact(project_id: str) -> Optional[Dict[str, Any]]:
        """Gets the most recently generated video artifact for the project."""
        with get_db_connection() as conn:
            row = conn.execute(
                "SELECT * FROM video_artifacts WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            return dict(row) if row else None
