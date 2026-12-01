import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
CAMPUS_TZ = timezone(timedelta(hours=5, minutes=30))
QUESTION_WORDS = frozenset(
    "a about am an and any are as at be by can could do does for from had has "
    "have how i if in is it me my of on or our should show tell than that the "
    "their there these they this to up us was were what when where which who "
    "why will with would you your".split()
)


def campus_today() -> date:
    return datetime.now(CAMPUS_TZ).date()


def connect(path: Path, *, read_only: bool = True) -> sqlite3.Connection:
    uri = f"{path.resolve().as_uri()}?mode=ro" if read_only else path
    connection = sqlite3.connect(uri, uri=read_only)
    connection.row_factory = sqlite3.Row
    return connection


def seed(path: Path, anchor: date) -> None:
    data = json.loads((PACKAGE / "data" / "drives.json").read_text(encoding="utf-8"))
    with closing(connect(path, read_only=False)) as connection:
        connection.executescript((PACKAGE / "schema.sql").read_text(encoding="utf-8"))
        with connection:
            for drive in data:
                deadline = anchor + timedelta(days=drive["deadline_offset"])
                drive_id = connection.execute(
                    "INSERT INTO drives (company, role, location, min_cgpa, deadline) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (drive["company"], drive["role"], drive["location"],
                     drive["min_cgpa"], deadline.isoformat()),
                ).lastrowid
                connection.executemany(
                    "INSERT INTO drive_branches (drive_id, branch) VALUES (?, ?)",
                    [(drive_id, branch) for branch in drive["branches"]],
                )
                for document in drive["documents"]:
                    document_id = connection.execute(
                        "INSERT INTO documents (drive_id, title, kind) VALUES (?, ?, ?)",
                        (drive_id, document["title"], document["kind"]),
                    ).lastrowid
                    connection.executemany(
                        "INSERT INTO passages (document_id, heading, body) VALUES (?, ?, ?)",
                        [(document_id, section["heading"], section["body"])
                         for section in document["sections"]],
                    )


def branches(connection: sqlite3.Connection) -> list[str]:
    return [row[0] for row in connection.execute(
        "SELECT DISTINCT branch FROM drive_branches ORDER BY branch"
    )]


def find_drives(
    connection: sqlite3.Connection,
    *,
    branch: str | None,
    cgpa: float | None,
    as_of: date,
    closing_by: date | None,
    include_closed: bool,
) -> list[dict]:
    rows = connection.execute(
        """
        SELECT drives.*, drives.deadline >= :as_of AS is_open,
               (SELECT group_concat(branch, ', ')
                FROM (SELECT branch FROM drive_branches
                      WHERE drive_id = drives.id ORDER BY branch)) AS branches
        FROM drives
        WHERE (:include_closed OR drives.deadline >= :as_of)
          AND (:closing_by IS NULL OR drives.deadline <= :closing_by)
          AND (:cgpa IS NULL OR drives.min_cgpa <= :cgpa)
          AND (:branch IS NULL OR EXISTS (
              SELECT 1 FROM drive_branches
              WHERE drive_id = drives.id AND branch = :branch
          ))
        ORDER BY is_open DESC, deadline ASC, company ASC
        """,
        {"branch": branch, "cgpa": cgpa, "as_of": as_of.isoformat(),
         "closing_by": closing_by.isoformat() if closing_by else None,
         "include_closed": include_closed},
    )
    return [dict(row, is_open=bool(row["is_open"]), branches=row["branches"].split(", "))
            for row in rows]


def retrieve(
    connection: sqlite3.Connection, drive_id: int, question: str, top_k: int
) -> list[dict]:
    words = re.findall(r"[^\W_]+", question.casefold(), flags=re.UNICODE)
    unique_terms = list(dict.fromkeys(word for word in words if word not in QUESTION_WORDS))
    if not unique_terms:
        return []
    # Quoting each extracted term prevents it from becoming FTS query syntax.
    match_query = " OR ".join(f'"{word}"' for word in unique_terms[:24])
    rows = connection.execute(
        """
        SELECT documents.title, documents.kind, passages.heading, passages.body
        FROM passages
        JOIN documents ON documents.id = passages.document_id
        WHERE passages MATCH ? AND documents.drive_id = ?
        ORDER BY bm25(passages, 0.0, 2.0, 1.0), passages.rowid
        LIMIT ?
        """,
        (match_query, drive_id, top_k),
    )
    return [dict(row, citation=number) for number, row in enumerate(rows, start=1)]
