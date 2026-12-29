-- =====================================================================
-- Task Tracker schema
-- Target: PostgreSQL 18 (uses the built-in uuidv7() function)
--
-- Run this script in DBeaver's SQL editor (Execute Script, Alt+X)
-- while connected to the task_tracker database.
--
-- Entities
--   users            people who use the tracker
--   projects         a group of tasks, owned by one user
--   project_members  which users belong to which project (many-to-many)
--   tasks            units of work; a task may have a parent (subtasks)
--   comments         discussion on a task
--   labels           per-project tags such as "bug" or "frontend"
--   task_labels      which labels are attached to which task (many-to-many)
--
-- Conventions
--   * Primary keys are UUIDv7: globally unique and time-ordered.
--   * Every table has created_at; mutable tables also have updated_at,
--     kept current by a trigger.
--   * Soft delete: rows are hidden by setting deleted_at instead of
--     being removed. Queries filter on "deleted_at IS NULL".
-- =====================================================================

-- PostgreSQL DDL is transactional: if any statement fails, nothing is created.
BEGIN;

-- ---------------------------------------------------------------------
-- Enumerated types
-- ---------------------------------------------------------------------
CREATE TYPE task_status AS ENUM ('todo', 'in_progress', 'in_review', 'done', 'cancelled');
CREATE TYPE task_priority AS ENUM ('low', 'medium', 'high', 'urgent');
CREATE TYPE project_role AS ENUM ('owner', 'admin', 'member', 'viewer');

-- ---------------------------------------------------------------------
-- Trigger function: keep updated_at current on every UPDATE
-- ---------------------------------------------------------------------
CREATE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------
-- users
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id          uuid        PRIMARY KEY DEFAULT uuidv7(),
    email       text        NOT NULL,
    full_name   text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,

    CONSTRAINT users_email_format CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    CONSTRAINT users_full_name_not_blank CHECK (length(btrim(full_name)) > 0)
);

-- An email may be used by only one active user (case-insensitive).
-- Partial + expression unique index: soft-deleted users do not block re-registration.
CREATE UNIQUE INDEX users_email_active_uq
    ON users (lower(email))
    WHERE deleted_at IS NULL;

-- ---------------------------------------------------------------------
-- projects
-- ---------------------------------------------------------------------
CREATE TABLE projects (
    id          uuid        PRIMARY KEY DEFAULT uuidv7(),
    code        text        NOT NULL,
    name        text        NOT NULL,
    description text,
    owner_id    uuid        NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,

    -- Short uppercase code used in task references, e.g. "API" or "WEB2".
    CONSTRAINT projects_code_format CHECK (code ~ '^[A-Z][A-Z0-9]{1,9}$'),
    CONSTRAINT projects_name_not_blank CHECK (length(btrim(name)) > 0)
);

CREATE UNIQUE INDEX projects_code_active_uq
    ON projects (code)
    WHERE deleted_at IS NULL;

CREATE INDEX projects_owner_id_idx ON projects (owner_id);

-- ---------------------------------------------------------------------
-- project_members (junction table: users <-> projects)
-- ---------------------------------------------------------------------
CREATE TABLE project_members (
    project_id  uuid         NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    user_id     uuid         NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role        project_role NOT NULL DEFAULT 'member',
    joined_at   timestamptz  NOT NULL DEFAULT now(),

    PRIMARY KEY (project_id, user_id)
);

-- The primary key covers lookups by project_id; this index covers "projects of a user".
CREATE INDEX project_members_user_id_idx ON project_members (user_id);

-- ---------------------------------------------------------------------
-- tasks
-- ---------------------------------------------------------------------
CREATE TABLE tasks (
    id             uuid          PRIMARY KEY DEFAULT uuidv7(),
    project_id     uuid          NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    parent_task_id uuid          REFERENCES tasks (id) ON DELETE CASCADE,
    title          text          NOT NULL,
    description    text,
    status         task_status   NOT NULL DEFAULT 'todo',
    priority       task_priority NOT NULL DEFAULT 'medium',
    reporter_id    uuid          NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    assignee_id    uuid          REFERENCES users (id) ON DELETE SET NULL,
    due_date       date,
    completed_at   timestamptz,
    created_at     timestamptz   NOT NULL DEFAULT now(),
    updated_at     timestamptz   NOT NULL DEFAULT now(),
    deleted_at     timestamptz,

    CONSTRAINT tasks_title_length CHECK (length(btrim(title)) BETWEEN 1 AND 200),
    CONSTRAINT tasks_not_own_parent CHECK (parent_task_id <> id),
    -- completed_at is set exactly when the task is done.
    CONSTRAINT tasks_completed_at_matches_status
        CHECK ((status = 'done') = (completed_at IS NOT NULL))
);

-- PostgreSQL does not index foreign key columns automatically.
-- These indexes serve both common queries and FK checks on parent deletes.
CREATE INDEX tasks_project_id_status_idx  ON tasks (project_id, status);
CREATE INDEX tasks_assignee_id_status_idx ON tasks (assignee_id, status);
CREATE INDEX tasks_reporter_id_idx        ON tasks (reporter_id);
CREATE INDEX tasks_parent_task_id_idx     ON tasks (parent_task_id);

-- Partial index: only open, non-deleted tasks with a due date (for "overdue" queries).
CREATE INDEX tasks_open_due_date_idx
    ON tasks (due_date)
    WHERE deleted_at IS NULL
      AND status NOT IN ('done', 'cancelled');

-- ---------------------------------------------------------------------
-- comments
-- ---------------------------------------------------------------------
CREATE TABLE comments (
    id          uuid        PRIMARY KEY DEFAULT uuidv7(),
    task_id     uuid        NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    author_id   uuid        NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    body        text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,

    CONSTRAINT comments_body_not_blank CHECK (length(btrim(body)) > 0)
);

-- Comments of a task in chronological order.
CREATE INDEX comments_task_id_created_at_idx ON comments (task_id, created_at);
CREATE INDEX comments_author_id_idx          ON comments (author_id);

-- ---------------------------------------------------------------------
-- labels
-- ---------------------------------------------------------------------
CREATE TABLE labels (
    id          uuid        PRIMARY KEY DEFAULT uuidv7(),
    project_id  uuid        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    name        text        NOT NULL,
    color       text        NOT NULL DEFAULT '#808080',
    created_at  timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT labels_project_name_uq UNIQUE (project_id, name),
    CONSTRAINT labels_name_length CHECK (length(btrim(name)) BETWEEN 1 AND 50),
    CONSTRAINT labels_color_hex CHECK (color ~ '^#[0-9A-Fa-f]{6}$')
);

-- ---------------------------------------------------------------------
-- task_labels (junction table: tasks <-> labels)
-- ---------------------------------------------------------------------
CREATE TABLE task_labels (
    task_id   uuid        NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    label_id  uuid        NOT NULL REFERENCES labels (id) ON DELETE CASCADE,
    added_at  timestamptz NOT NULL DEFAULT now(),

    PRIMARY KEY (task_id, label_id)
);

CREATE INDEX task_labels_label_id_idx ON task_labels (label_id);

-- ---------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------
CREATE TRIGGER users_set_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER projects_set_updated_at
    BEFORE UPDATE ON projects
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER tasks_set_updated_at
    BEFORE UPDATE ON tasks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER comments_set_updated_at
    BEFORE UPDATE ON comments
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------
-- Documentation stored in the database (visible in DBeaver and \d+)
-- ---------------------------------------------------------------------
COMMENT ON TABLE users IS 'People who use the task tracker.';
COMMENT ON TABLE projects IS 'A group of tasks owned by one user.';
COMMENT ON TABLE project_members IS 'Membership of users in projects, with a role.';
COMMENT ON TABLE tasks IS 'Units of work. parent_task_id links a subtask to its parent.';
COMMENT ON TABLE comments IS 'Discussion messages on a task.';
COMMENT ON TABLE labels IS 'Per-project tags that can be attached to tasks.';
COMMENT ON TABLE task_labels IS 'Labels attached to tasks.';
COMMENT ON COLUMN tasks.completed_at IS 'Set when status becomes done; NULL otherwise.';
COMMENT ON COLUMN users.deleted_at IS 'Soft delete marker. NULL means the row is active.';

COMMIT;
