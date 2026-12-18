# frozen_string_literal: true

require "builder"

module Api
  # Read-only road-name lookup for document generation.
  #
  # GET /api/0.6/roads?name=...
  # XML follows the OSM API's node/way representation. Road-level aggregates
  # are exposed in a namespaced OpenMap extension; JSON is also supported.
  class RoadsController < ApiController
    skip_authorization_check
    before_action :set_request_formats

    def index
      name = params[:name].to_s.strip
      raise OSM::APIBadUserInput, "The parameter name is required" if name.empty?
      raise OSM::APIBadUserInput, "The parameter name must be 120 characters or fewer" if name.length > 120

      match = params[:match].presence || "exact"
      unless %w[exact prefix contains].include?(match)
        raise OSM::APIBadUserInput, "The parameter match must be exact, prefix, or contains"
      end

      limit = Integer(params[:limit] || 100)
      raise OSM::APIBadUserInput, "The parameter limit must be between 1 and 500" unless (1..500).cover?(limit)

      roads = search_roads(name, match, limit)

      respond_to do |format|
        format.xml { render :xml => build_osm_xml(roads) }
        format.json { render :json => { :version => "0.6", :generator => "OpenMap", :roads => roads } }
      end
    rescue ArgumentError
      raise OSM::APIBadUserInput, "The parameter limit must be an integer"
    end

    private

    def search_roads(name, match, limit)
      connection = ActiveRecord::Base.connection
      quoted_name = connection.quote(name)
      name_match = case match
                   when "exact"
                     "lower(match_tag.v) = lower(#{quoted_name})"
                   when "prefix"
                     "strpos(lower(match_tag.v), lower(#{quoted_name})) = 1"
                   else
                     "strpos(lower(match_tag.v), lower(#{quoted_name})) > 0"
                   end

      sql = <<~SQL
        WITH named_ways AS (
          SELECT
            w.id,
            w.version,
            w.timestamp,
            w.changeset_id,
            COALESCE(
              MAX(t.v) FILTER (WHERE t.k = 'name:ko'),
              MAX(t.v) FILTER (WHERE t.k = 'name'),
              MAX(t.v) FILTER (WHERE t.k = 'name:en')
            ) AS road_name,
            COALESCE(
              jsonb_object_agg(t.k, t.v) FILTER (WHERE t.k IS NOT NULL),
              '{}'::jsonb
            ) AS tags
          FROM current_ways AS w
          LEFT JOIN current_way_tags AS t ON t.way_id = w.id
          WHERE w.visible = TRUE
            AND EXISTS (
              SELECT 1
              FROM current_way_tags AS match_tag
              WHERE match_tag.way_id = w.id
                AND match_tag.k IN ('name', 'name:ko', 'name:en')
                AND #{name_match}
            )
          GROUP BY w.id, w.version, w.timestamp, w.changeset_id
        ),
        limited_names AS (
          SELECT DISTINCT road_name
          FROM named_ways
          WHERE road_name IS NOT NULL AND road_name <> ''
          ORDER BY road_name
          LIMIT #{limit}
        ),
        way_geometry AS (
          SELECT
            mw.id,
            mw.version,
            mw.timestamp,
            mw.changeset_id,
            mw.road_name,
            mw.tags,
            COUNT(n.id)::integer AS node_count,
            jsonb_agg(
              jsonb_build_object(
                'id', n.id,
                'lat', n.latitude / 10000000.0,
                'lon', n.longitude / 10000000.0,
                'version', n.version,
                'timestamp', n.timestamp
              ) ORDER BY wn.sequence_id
            ) AS nodes,
            ST_MakeLine(
              ST_SetSRID(
                ST_MakePoint(n.longitude / 10000000.0, n.latitude / 10000000.0),
                4326
              ) ORDER BY wn.sequence_id
            ) AS geom
          FROM named_ways AS mw
          JOIN limited_names AS ln ON ln.road_name = mw.road_name
          JOIN current_way_nodes AS wn ON wn.way_id = mw.id
          JOIN current_nodes AS n
            ON n.id = wn.node_id
           AND n.visible = TRUE
          GROUP BY
            mw.id, mw.version, mw.timestamp, mw.changeset_id,
            mw.road_name, mw.tags
          HAVING COUNT(n.id) >= 2
        )
        SELECT
          id, version, timestamp, changeset_id, road_name, tags,
          node_count, nodes,
          ST_Length(geom::geography) AS length_m,
          ST_XMin(Box2D(geom)) AS west,
          ST_YMin(Box2D(geom)) AS south,
          ST_XMax(Box2D(geom)) AS east,
          ST_YMax(Box2D(geom)) AS north
        FROM way_geometry
        ORDER BY road_name, id
      SQL

      rows = ActiveRecord::Base.transaction do
        connection.execute("SET LOCAL statement_timeout = '20000ms'")
        connection.select_all(sql).to_a
      end

      rows.group_by { |row| row["road_name"] }.sort_by { |road_name, _| road_name }.map do |road_name, segments|
        lengths = segments.map { |segment| segment["length_m"].to_f }
        bboxes = segments.map do |segment|
          {
            :west => segment["west"].to_f,
            :south => segment["south"].to_f,
            :east => segment["east"].to_f,
            :north => segment["north"].to_f
          }
        end

        ways = segments.map do |segment|
          {
            :id => segment["id"].to_i,
            :version => segment["version"].to_i,
            :timestamp => segment["timestamp"],
            :changeset => segment["changeset_id"].to_i,
            :length_m => segment["length_m"].to_f.round(1),
            :node_count => segment["node_count"].to_i,
            :nodes => parse_json_column(segment["nodes"], []),
            :tags => parse_json_column(segment["tags"], {})
          }
        end

        ways.each do |way|
          way[:centerline] = {
            :type => "LineString",
            :coordinates => way[:nodes].map { |node| [node["lon"].to_f, node["lat"].to_f] }
          }
          way[:lane_details] = {
            :total => way[:tags]["lanes"],
            :forward => way[:tags]["lanes:forward"],
            :backward => way[:tags]["lanes:backward"],
            :turn_lanes => way[:tags]["turn:lanes"],
            :turn_lanes_forward => way[:tags]["turn:lanes:forward"],
            :turn_lanes_backward => way[:tags]["turn:lanes:backward"]
          }.compact
        end

        tag_values = ways.flat_map { |way| way[:tags].to_a }
                         .group_by(&:first)
                         .transform_values { |pairs| pairs.map(&:last).uniq.sort }

        bbox = {
          :west => bboxes.map { |item| item[:west] }.min.round(7),
          :south => bboxes.map { |item| item[:south] }.min.round(7),
          :east => bboxes.map { |item| item[:east] }.max.round(7),
          :north => bboxes.map { |item| item[:north] }.max.round(7)
        }
        center = {
          :lat => ((bbox[:south] + bbox[:north]) / 2.0).round(7),
          :lon => ((bbox[:west] + bbox[:east]) / 2.0).round(7)
        }
        span = [bbox[:north] - bbox[:south], (bbox[:east] - bbox[:west]) * Math.cos(center[:lat] * Math::PI / 180.0)].max
        zoom = span.positive? ? [[Math.log2(1080.0 / span), 0].max, 19].min.round(1) : 19.0

        road = {
          :name => road_name,
          :segment_count => ways.length,
          :total_length_m => lengths.sum.round(1),
          :total_length_km => (lengths.sum / 1000.0).round(3),
          :road_classes => tag_values["highway"] || [],
          :lanes => tag_values["lanes"] || [],
          :maxspeeds => tag_values["maxspeed"] || [],
          :surfaces => tag_values["surface"] || [],
          :oneway_values => tag_values["oneway"] || [],
          :bridge_segments => ways.count { |way| way[:tags]["bridge"].present? && way[:tags]["bridge"] != "no" },
          :tunnel_segments => ways.count { |way| way[:tags]["tunnel"].present? && way[:tags]["tunnel"] != "no" },
          :bbox => bbox,
          :center => center,
          :recommended_zoom => zoom,
          :ways => ways
        }
        road[:intersections] = find_intersections(ways, road_name)
        road
      end
    end

    # Find topological intersections: another visible highway shares an OSM node
    # with one of the selected road's ways. Geometric crossings without a shared
    # node are intentionally not treated as connected intersections.
    def find_intersections(ways, road_name)
      way_ids = ways.map { |way| way[:id].to_i }.uniq
      return [] if way_ids.empty?

      ids_sql = way_ids.join(",")
      sql = <<~SQL
        WITH target_nodes AS (
          SELECT DISTINCT node_id
          FROM current_way_nodes
          WHERE way_id IN (#{ids_sql})
        )
        SELECT
          n.id AS node_id,
          n.latitude / 10000000.0 AS lat,
          n.longitude / 10000000.0 AS lon,
          COALESCE(
            MAX(node_tag.v) FILTER (WHERE node_tag.k = 'name:ko'),
            MAX(node_tag.v) FILTER (WHERE node_tag.k = 'name'),
            MAX(node_tag.v) FILTER (WHERE node_tag.k = 'name:en')
          ) AS node_name,
          MAX(node_tag.v) FILTER (WHERE node_tag.k = 'name:ko') AS node_name_ko,
          MAX(node_tag.v) FILTER (WHERE node_tag.k = 'name:en') AS node_name_en,
          other_way.id AS way_id,
          COALESCE(
            MAX(way_tag.v) FILTER (WHERE way_tag.k = 'name:ko'),
            MAX(way_tag.v) FILTER (WHERE way_tag.k = 'name'),
            MAX(way_tag.v) FILTER (WHERE way_tag.k = 'name:en')
          ) AS way_name,
          MAX(way_tag.v) FILTER (WHERE way_tag.k = 'highway') AS highway,
          MAX(way_tag.v) FILTER (WHERE way_tag.k = 'lanes') AS lanes,
          MAX(way_tag.v) FILTER (WHERE way_tag.k = 'layer') AS layer,
          MAX(way_tag.v) FILTER (WHERE way_tag.k = 'bridge') AS bridge,
          MAX(way_tag.v) FILTER (WHERE way_tag.k = 'tunnel') AS tunnel
        FROM target_nodes AS tn
        JOIN current_nodes AS n
          ON n.id = tn.node_id
         AND n.visible = TRUE
        LEFT JOIN current_node_tags AS node_tag
          ON node_tag.node_id = n.id
        LEFT JOIN current_way_nodes AS other_nodes
          ON other_nodes.node_id = tn.node_id
        LEFT JOIN current_ways AS other_way
          ON other_way.id = other_nodes.way_id
         AND other_way.visible = TRUE
         AND other_way.id NOT IN (#{ids_sql})
        LEFT JOIN current_way_tags AS highway_tag
          ON highway_tag.way_id = other_way.id
         AND highway_tag.k = 'highway'
        LEFT JOIN current_way_tags AS way_tag
          ON way_tag.way_id = other_way.id
        WHERE other_way.id IS NULL OR highway_tag.way_id IS NOT NULL
        GROUP BY n.id, n.latitude, n.longitude, other_way.id
        ORDER BY n.id, other_way.id
      SQL

      rows = ActiveRecord::Base.connection.select_all(sql).to_a
      rows.group_by { |row| row["node_id"].to_i }.filter_map do |node_id, connected|
        connected = connected.reject { |row| row["way_name"] == road_name || row["way_id"].nil? }
        first = connected.first || rows.find { |row| row["node_id"].to_i == node_id }
        node_name = first["node_name"].to_s.strip
        next if node_name.empty? && connected.empty?

        {
          :node_id => node_id,
          :name => node_name.presence,
          :name_ko => first["node_name_ko"].presence,
          :name_en => first["node_name_en"].presence,
          :lat => first["lat"].to_f.round(7),
          :lon => first["lon"].to_f.round(7),
          :connected_ways => connected.map do |row|
            {
              :id => row["way_id"].to_i,
              :name => row["way_name"],
              :highway => row["highway"],
              :lanes => row["lanes"],
              :layer => row["layer"],
              :bridge => row["bridge"],
              :tunnel => row["tunnel"]
            }.compact
          end
        }
      end
    end

    def parse_json_column(value, fallback)
      return fallback if value.nil?

      value.is_a?(String) ? JSON.parse(value) : value
    rescue JSON::ParserError
      fallback
    end

    def build_osm_xml(roads)
      xml = ::Builder::XmlMarkup.new(:indent => 2)
      xml.instruct! :xml, :version => "1.0", :encoding => "UTF-8"
      xml.osm :version => "0.6", :generator => "OpenMap" do
        nodes = roads.flat_map { |road| road[:ways].flat_map { |way| way[:nodes] } }
                     .uniq { |node| node["id"] }
                     .sort_by { |node| node["id"].to_i }

        nodes.each do |node|
          xml.node(
            :id => node["id"],
            :lat => format("%.7f", node["lat"].to_f),
            :lon => format("%.7f", node["lon"].to_f),
            :version => node["version"],
            :timestamp => node["timestamp"],
            :visible => "true"
          )
        end

        roads.each do |road|
          road[:ways].each do |way|
            xml.way(
              :id => way[:id],
              :version => way[:version],
              :timestamp => way[:timestamp],
              :changeset => way[:changeset],
              :visible => "true"
            ) do
              way[:nodes].each { |node| xml.nd :ref => node["id"] }
              way[:tags].sort.each { |key, value| xml.tag :k => key, :v => value }
            end
          end
        end

        xml.tag!("openmap:roads", "xmlns:openmap" => "https://openmap.kro.kr/xmlns/road-metadata/1") do
          roads.each do |road|
            xml.tag!(
              "openmap:road",
              :name => road[:name],
              :segment_count => road[:segment_count],
              :length_m => road[:total_length_m],
              :length_km => road[:total_length_km]
            ) do
              xml.tag!(
                "openmap:bbox",
                :west => road[:bbox][:west],
                :south => road[:bbox][:south],
                :east => road[:bbox][:east],
                :north => road[:bbox][:north]
              )
              xml.tag!(
                "openmap:view",
                :center_lat => road[:center][:lat],
                :center_lon => road[:center][:lon],
                :recommended_zoom => road[:recommended_zoom]
              )
              road[:ways].each do |way|
                xml.tag!(
                  "openmap:way",
                  :ref => way[:id],
                  :length_m => way[:length_m],
                  :lanes => way[:lane_details][:total],
                  :lanes_forward => way[:lane_details][:forward],
                  :lanes_backward => way[:lane_details][:backward]
                )
              end
              xml.tag!("openmap:intersections") do
                road[:intersections].each do |intersection|
                  xml.tag!(
                    "openmap:intersection",
                    :node => intersection[:node_id],
                    :name => intersection[:name],
                    :lat => intersection[:lat],
                    :lon => intersection[:lon]
                  ) do
                    intersection[:connected_ways].each do |connected_way|
                      xml.tag!(
                        "openmap:connected_way",
                        :ref => connected_way[:id],
                        :name => connected_way[:name],
                        :highway => connected_way[:highway],
                        :lanes => connected_way[:lanes]
                      )
                    end
                  end
                end
              end
            end
          end
        end
      end
      xml.target!
    end
  end
end
