-- Invalidate cached MVTs when OSM administrative relations or their
-- membership/tags change. Apply only to the isolated openmap_osm database,
-- after 002_vector_tile_cache.sql.

DROP TRIGGER IF EXISTS openmap_tile_cache_relations_changed
    ON public.current_relations;
CREATE TRIGGER openmap_tile_cache_relations_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_relations
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_relation_members_changed
    ON public.current_relation_members;
CREATE TRIGGER openmap_tile_cache_relation_members_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_relation_members
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_relation_tags_changed
    ON public.current_relation_tags;
CREATE TRIGGER openmap_tile_cache_relation_tags_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_relation_tags
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();

DROP TRIGGER IF EXISTS openmap_tile_cache_node_tags_changed
    ON public.current_node_tags;
CREATE TRIGGER openmap_tile_cache_node_tags_changed
AFTER INSERT OR UPDATE OR DELETE ON public.current_node_tags
FOR EACH STATEMENT
EXECUTE FUNCTION public.bump_openmap_vector_tile_cache_revision();
