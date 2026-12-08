CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS changesets (
    id BIGSERIAL PRIMARY KEY,
    comment TEXT NOT NULL DEFAULT '',
    editor_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS nodes (
    id BIGSERIAL PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    visible BOOLEAN NOT NULL DEFAULT TRUE,
    geom geometry(Point, 3857) NOT NULL,
    changeset_id BIGINT REFERENCES changesets(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ways (
    id BIGSERIAL PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    visible BOOLEAN NOT NULL DEFAULT TRUE,
    geom geometry(LineString, 3857) NOT NULL,
    changeset_id BIGINT REFERENCES changesets(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS way_nodes (
    way_id BIGINT NOT NULL REFERENCES ways(id) ON DELETE CASCADE,
    node_id BIGINT NOT NULL REFERENCES nodes(id),
    sequence_id INTEGER NOT NULL CHECK (sequence_id >= 0),
    PRIMARY KEY (way_id, sequence_id),
    UNIQUE (way_id, node_id, sequence_id)
);

CREATE TABLE IF NOT EXISTS relations (
    id BIGSERIAL PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    visible BOOLEAN NOT NULL DEFAULT TRUE,
    changeset_id BIGINT REFERENCES changesets(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS relation_members (
    relation_id BIGINT NOT NULL REFERENCES relations(id) ON DELETE CASCADE,
    member_type TEXT NOT NULL CHECK (member_type IN ('node', 'way', 'relation')),
    member_id BIGINT NOT NULL,
    member_role TEXT NOT NULL DEFAULT '',
    sequence_id INTEGER NOT NULL CHECK (sequence_id >= 0),
    PRIMARY KEY (relation_id, sequence_id)
);

CREATE TABLE IF NOT EXISTS object_tags (
    object_type TEXT NOT NULL CHECK (object_type IN ('node', 'way', 'relation')),
    object_id BIGINT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (object_type, object_id, key)
);

CREATE TABLE IF NOT EXISTS object_history (
    id BIGSERIAL PRIMARY KEY,
    object_type TEXT NOT NULL CHECK (object_type IN ('node', 'way', 'relation')),
    object_id BIGINT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    snapshot JSONB NOT NULL,
    changeset_id BIGINT REFERENCES changesets(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (object_type, object_id, version)
);

CREATE INDEX IF NOT EXISTS nodes_geom_gix ON nodes USING GIST (geom);
CREATE INDEX IF NOT EXISTS ways_geom_gix ON ways USING GIST (geom);
CREATE INDEX IF NOT EXISTS object_tags_lookup_idx
    ON object_tags (object_type, object_id);
CREATE INDEX IF NOT EXISTS relation_members_member_idx
    ON relation_members (member_type, member_id);
CREATE INDEX IF NOT EXISTS object_history_lookup_idx
    ON object_history (object_type, object_id, version DESC);
