-- Persistent Neon-backed cache for OpenMap MVT tiles.
-- Apply only to the isolated OpenMap Rails database (openmap_osm).

CREATE TABLE IF NOT EXISTS public.openmap_vector_tile_cache_state (
    id smallint PRIMARY KEY CHECK (id = 1),
    revision bigint NOT NULL DEFAULT 1
);

INSERT INTO public.openmap_vector_tile_cache_state (id, revision)
VALUES (1, 1)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.openmap_vector_tile_cache (
    z smallint NOT NULL CHECK (z BETWEEN 0 AND 22),
    x integer NOT NULL CHECK (x >= 0),
    y integer NOT NULL CHECK (y >= 0),
    revision bigint NOT NULL,
    tile bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (z, x, y, revision)
);

CREATE INDEX IF NOT EXISTS openmap_vector_tile_cache_created_at_idx
    ON public.openmap_vector_tile_cache (created_at);

CREATE OR REPLACE FUNCTION public.bump_openmap_vector_tile_cache_revision()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE public.openmap_vector_tile_cache_state
       SET revision = revision + 1
     WHERE id = 1;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS openmap_tile_cache_nodes_changed ON public.current_nodes;
CREATE TRIGGER openmap_tile_cache_nodes_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_nodes
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_ways_changed ON public.current_ways;
CREATE TRIGGER openmap_tile_cache_ways_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_ways
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_way_nodes_changed ON public.current_way_nodes;
CREATE TRIGGER openmap_tile_cache_way_nodes_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_way_nodes
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_way_tags_changed ON public.current_way_tags;
CREATE TRIGGER openmap_tile_cache_way_tags_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_way_tags
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();
