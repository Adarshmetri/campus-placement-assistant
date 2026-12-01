PRAGMA foreign_keys = ON;

CREATE TABLE drives (
    id INTEGER PRIMARY KEY,
    company TEXT NOT NULL,
    role TEXT NOT NULL,
    location TEXT NOT NULL,
    min_cgpa REAL NOT NULL CHECK (min_cgpa BETWEEN 0 AND 10),
    deadline TEXT NOT NULL
);

CREATE TABLE drive_branches (
    drive_id INTEGER NOT NULL REFERENCES drives(id),
    branch TEXT NOT NULL,
    PRIMARY KEY (drive_id, branch)
);

CREATE INDEX drive_deadline_idx ON drives(deadline);
CREATE INDEX branch_drive_idx ON drive_branches(branch, drive_id);

CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    drive_id INTEGER NOT NULL REFERENCES drives(id),
    title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('Job description', 'Placement notice'))
);

CREATE INDEX drive_documents_idx ON documents(drive_id);

CREATE VIRTUAL TABLE passages USING fts5(
    document_id UNINDEXED,
    heading,
    body,
    tokenize = 'porter unicode61'
);
