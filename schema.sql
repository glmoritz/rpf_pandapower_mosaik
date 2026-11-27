--
-- PostgreSQL database dump
--

\restrict dglEAbRfDMMbQus7KO66tkoYLHwtfjenrivdAPcI61KIc6a6WHizUCTI5faIW0r

-- Dumped from database version 17.11 (Ubuntu 17.11-1.pgdg22.04+2)
-- Dumped by pg_dump version 18.6 (Ubuntu 18.6-1.pgdg24.04+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: building_power; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA building_power;


--
-- Name: generate_sequential_string(); Type: FUNCTION; Schema: building_power; Owner: -
--

CREATE FUNCTION building_power.generate_sequential_string() RETURNS text
    LANGUAGE plpgsql
    AS $$
DECLARE
    seq_num INT;
BEGIN
    SELECT nextval('grid_name_seq') INTO seq_num;
    RETURN 'GRID_' || LPAD(seq_num::TEXT, 5, '0'); -- Example: "PREFIX_00001"
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: building_power; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.building_power (
    sample_time timestamp with time zone NOT NULL,
    electricity_ceiling_fan_energy_consumption double precision,
    electricity_clothes_dryer_energy_consumption double precision,
    electricity_clothes_washer_energy_consumption double precision,
    electricity_cooling_energy_consumption double precision,
    electricity_cooling_fans_pumps_energy_consumption double precision,
    electricity_dishwasher_energy_consumption double precision,
    electricity_freezer_energy_consumption double precision,
    electricity_heating_energy_consumption double precision,
    electricity_heating_fans_pumps_energy_consumption double precision,
    electricity_heating_hp_bkup_energy_consumption double precision,
    electricity_heating_hp_bkup_fa_energy_consumption double precision,
    electricity_hot_water_energy_consumption double precision,
    electricity_lighting_exterior_energy_consumption double precision,
    electricity_lighting_garage_energy_consumption double precision,
    electricity_lighting_interior_energy_consumption double precision,
    electricity_mech_vent_energy_consumption double precision,
    electricity_net_energy_consumption double precision,
    electricity_permanent_spa_heat_energy_consumption double precision,
    electricity_permanent_spa_pump_energy_consumption double precision,
    electricity_plug_loads_energy_consumption double precision,
    electricity_pool_heater_energy_consumption double precision,
    electricity_pool_pump_energy_consumption double precision,
    electricity_pv_energy_consumption double precision,
    electricity_range_oven_energy_consumption double precision,
    electricity_refrigerator_energy_consumption double precision,
    electricity_total_energy_consumption double precision,
    electricity_well_pump_energy_consumption double precision,
    site_energy_net_energy_consumption double precision,
    site_energy_total_energy_consumption double precision,
    load_cooling_energy_delivered_kbtu double precision,
    load_heating_energy_delivered_kbtu double precision,
    load_hot_water_energy_delivered_kbtu double precision,
    outdoor_air_dryblub_temp_c double precision,
    zone_mean_air_temp_air_source_heat_pump_airloop_ret_air_zone_c double precision,
    zone_mean_air_temp_attic_unvented_c double precision,
    zone_mean_air_temp_attic_vented_c double precision,
    zone_mean_air_temp_basement_unconditioned_c double precision,
    zone_mean_air_temp_central_ac_airloop_ret_air_zone_c double precision,
    zone_mean_air_temp_central_ac_and_furnace_airloop_ret_air_zone_ double precision,
    zone_mean_air_temp_conditioned_space_c double precision,
    zone_mean_air_temp_crawlspace_unvented_c double precision,
    zone_mean_air_temp_crawlspace_vented_c double precision,
    zone_mean_air_temp_furnace_airloop_ret_air_zone_c double precision,
    zone_mean_air_temp_garage_c double precision,
    zone_mean_air_temp_ground_source_heat_pump_airloop_ret_air_zone double precision,
    bldg_id bigint NOT NULL,
    source_file text
);


--
-- Name: output_timeseries; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.output_timeseries (
    variable_id integer NOT NULL,
    ts timestamp with time zone NOT NULL,
    quantity double precision NOT NULL,
    step_index bigint NOT NULL
);


--
-- Name: variable; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.variable (
    variable_id integer NOT NULL,
    simulation_output_id integer NOT NULL,
    variable_name text NOT NULL,
    unit text,
    extra_info jsonb
);


--
-- Name: bus; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.bus (
    grid_id bigint,
    bus_id bigint,
    name character varying,
    vn_kv double precision,
    type character varying,
    zone character varying,
    in_service boolean,
    lat double precision,
    lon double precision,
    description character varying,
    substat character varying,
    folder_id character varying,
    sernum character varying,
    for_name character varying,
    chr_name character varying,
    pf_converged boolean,
    pf_name character varying
);


--
-- Name: bus_geodata; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.bus_geodata (
    grid_id bigint,
    bus_geodata_id bigint,
    x character varying,
    y character varying,
    coords character varying
);


--
-- Name: bus_power_profile_assignments_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.bus_power_profile_assignments_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: bus_power_profile_assignments; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.bus_power_profile_assignments (
    bus_profile_assignment_id integer DEFAULT nextval('building_power.bus_power_profile_assignments_id_seq'::regclass) NOT NULL,
    pandapower_grid_id integer NOT NULL,
    pandapower_bus_index integer NOT NULL,
    power_profile_id integer NOT NULL,
    node_data jsonb NOT NULL,
    created_at timestamp without time zone DEFAULT now()
);


--
-- Name: daily_energy; Type: VIEW; Schema: building_power; Owner: -
--

CREATE VIEW building_power.daily_energy AS
 SELECT bldg_id,
    day,
    electricity_net_energy_consumption,
    electricity_pv_energy_consumption,
    electricity_total_energy_consumption,
    site_energy_net_energy_consumption,
    site_energy_total_energy_consumption
   FROM _timescaledb_internal._materialized_hypertable_5;


--
-- Name: dtypes; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.dtypes (
    grid_id bigint,
    dtypes_id bigint,
    element character varying,
    "column" character varying,
    dtype character varying
);


--
-- Name: ext_grid; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.ext_grid (
    grid_id bigint,
    ext_grid_id bigint,
    name character varying,
    bus bigint,
    vm_pu double precision,
    va_degree double precision,
    slack_weight double precision,
    in_service boolean,
    s_sc_max_mva double precision,
    s_sc_min_mva double precision,
    rx_min double precision,
    rx_max double precision,
    r0x0_max double precision,
    x0x_max double precision,
    r0x0_min double precision,
    x0x_min double precision,
    description character varying
);


--
-- Name: fuse_std_types; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.fuse_std_types (
    grid_id bigint,
    fuse_std_types_id character varying,
    fuse_type character varying,
    i_rated_a double precision,
    t_avg character varying,
    t_min character varying,
    t_total character varying,
    x_avg character varying,
    x_min character varying,
    x_total character varying
);


--
-- Name: grid_name_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.grid_name_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: grid_tables; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.grid_tables (
    grid_id bigint,
    grid_tables_id bigint,
    "table" character varying
);


--
-- Name: line; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.line (
    grid_id bigint,
    line_id bigint,
    name character varying,
    std_type character varying,
    from_bus bigint,
    to_bus bigint,
    length_km double precision,
    r_ohm_per_km double precision,
    x_ohm_per_km double precision,
    c_nf_per_km double precision,
    g_us_per_km double precision,
    max_i_ka double precision,
    df double precision,
    parallel bigint,
    type character varying,
    in_service boolean,
    r0_ohm_per_km double precision,
    x0_ohm_per_km double precision,
    c0_nf_per_km double precision,
    alpha double precision,
    temperature_degree_celsius double precision,
    description character varying,
    line_idx double precision,
    folder_id character varying,
    section_idx bigint,
    pf_name character varying
);


--
-- Name: line_geodata; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.line_geodata (
    grid_id bigint,
    line_geodata_id bigint,
    x0 double precision,
    y0 double precision,
    x1 double precision,
    y1 double precision
);


--
-- Name: line_std_types; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.line_std_types (
    grid_id bigint,
    line_std_types_id character varying,
    c_nf_per_km character varying,
    r_ohm_per_km character varying,
    x_ohm_per_km character varying,
    max_i_ka character varying,
    type character varying,
    q_mm2 character varying,
    alpha character varying,
    voltage_rating character varying,
    endtemp_degree character varying,
    r0_ohm_per_km character varying,
    x0_ohm_per_km character varying,
    c0_nf_per_km character varying
);


--
-- Name: network_edges; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.network_edges (
    network_edge_id integer NOT NULL,
    pandapower_grid_id integer NOT NULL,
    source_pandapower_bus_index integer NOT NULL,
    target_pandapower_bus_index integer NOT NULL,
    directed boolean DEFAULT true NOT NULL,
    edge_metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: network_edges_network_edge_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.network_edges_network_edge_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: network_edges_network_edge_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.network_edges_network_edge_id_seq OWNED BY building_power.network_edges.network_edge_id;


--
-- Name: network_vertices; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.network_vertices (
    network_vertix_id integer NOT NULL,
    pandapower_grid_id integer NOT NULL,
    pandapower_bus_index integer NOT NULL,
    vertix_label text,
    vertix_metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: network_vertices_network_vertix_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.network_vertices_network_vertix_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: network_vertices_network_vertix_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.network_vertices_network_vertix_id_seq OWNED BY building_power.network_vertices.network_vertix_id;


--
-- Name: pandapower_grids; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.pandapower_grids (
    grid_id bigint NOT NULL,
    "timestamp" timestamp with time zone DEFAULT now(),
    grid_name text DEFAULT building_power.generate_sequential_string() NOT NULL,
    grid_description text,
    created_at timestamp with time zone DEFAULT now(),
    grid_metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: pandapower_grids_grid_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.pandapower_grids_grid_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: pandapower_grids_grid_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.pandapower_grids_grid_id_seq OWNED BY building_power.pandapower_grids.grid_id;


--
-- Name: parameters; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.parameters (
    grid_id bigint,
    parameters_id bigint,
    version character varying,
    format_version character varying,
    converged boolean,
    "OPF_converged" boolean,
    name character varying,
    f_hz double precision,
    sn_mva bigint
);


--
-- Name: power_15min_by_variable; Type: VIEW; Schema: building_power; Owner: -
--

CREATE VIEW building_power.power_15min_by_variable AS
 SELECT bucket,
    simulation_output_id,
    variable_id,
    sum_quantity
   FROM _timescaledb_internal._materialized_hypertable_9;


--
-- Name: power_profiles_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.power_profiles_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: power_profiles; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.power_profiles (
    power_profile_id integer DEFAULT nextval('building_power.power_profiles_id_seq'::regclass) NOT NULL,
    power_profile_name text NOT NULL,
    created_at timestamp without time zone DEFAULT now(),
    pandapower_grid_id integer NOT NULL
);


--
-- Name: power_profiles_assignments_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.power_profiles_assignments_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: processed_files; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.processed_files (
    filename text NOT NULL,
    processed_at timestamp with time zone DEFAULT now() NOT NULL,
    rows_processed integer
);


--
-- Name: simulation_data; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.simulation_data (
    simulation_id integer NOT NULL,
    bucket timestamp with time zone NOT NULL,
    element_type text NOT NULL,
    element_index text,
    variable_name text NOT NULL,
    value double precision NOT NULL,
    unit text
);


--
-- Name: simulation_outputs; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.simulation_outputs (
    simulation_output_id integer NOT NULL,
    started_at timestamp with time zone DEFAULT now(),
    parameters jsonb NOT NULL,
    pandapower_grid_id bigint,
    finished_at timestamp with time zone,
    converged boolean DEFAULT false,
    bucket_size_seconds integer DEFAULT 900
);


--
-- Name: simulation_outputs_simulation_output_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.simulation_outputs_simulation_output_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: simulation_outputs_simulation_output_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.simulation_outputs_simulation_output_id_seq OWNED BY building_power.simulation_outputs.simulation_output_id;


--
-- Name: simulation_timeseries; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.simulation_timeseries (
    variable_id integer NOT NULL,
    bucket timestamp with time zone NOT NULL,
    value double precision NOT NULL
);


--
-- Name: simulation_variable; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.simulation_variable (
    variable_id integer NOT NULL,
    simulation_id integer NOT NULL,
    element_type text NOT NULL,
    element_index text DEFAULT ''::text NOT NULL,
    variable_name text NOT NULL,
    unit text
);


--
-- Name: simulation_variable_variable_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.simulation_variable_variable_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: simulation_variable_variable_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.simulation_variable_variable_id_seq OWNED BY building_power.simulation_variable.variable_id;


--
-- Name: trafo; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.trafo (
    grid_id bigint,
    trafo_id bigint,
    name character varying,
    std_type character varying,
    hv_bus bigint,
    lv_bus bigint,
    sn_mva double precision,
    vn_hv_kv double precision,
    vn_lv_kv double precision,
    vk_percent double precision,
    vkr_percent double precision,
    pfe_kw double precision,
    i0_percent double precision,
    shift_degree double precision,
    tap_side character varying,
    tap_neutral double precision,
    tap_min double precision,
    tap_max double precision,
    tap_step_percent double precision,
    tap_step_degree double precision,
    tap_pos double precision,
    tap_phase_shifter boolean,
    parallel bigint,
    df double precision,
    in_service boolean,
    vector_group character varying,
    vk0_percent double precision,
    mag0_percent bigint,
    mag0_rx bigint,
    si0_hv_partial double precision,
    vkr0_percent double precision,
    tap_set_vm_pu double precision,
    description character varying,
    equipment character varying
);


--
-- Name: trafo3w_std_types; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.trafo3w_std_types (
    grid_id bigint,
    trafo3w_std_types_id character varying,
    sn_hv_mva character varying,
    sn_mv_mva character varying,
    sn_lv_mva character varying,
    vn_hv_kv character varying,
    vn_mv_kv character varying,
    vn_lv_kv character varying,
    vk_hv_percent character varying,
    vk_mv_percent character varying,
    vk_lv_percent character varying,
    vkr_hv_percent character varying,
    vkr_mv_percent character varying,
    vkr_lv_percent character varying,
    pfe_kw character varying,
    i0_percent character varying,
    shift_mv_degree character varying,
    shift_lv_degree character varying,
    vector_group character varying,
    tap_side character varying,
    tap_neutral character varying,
    tap_min character varying,
    tap_max character varying,
    tap_step_percent character varying
);


--
-- Name: trafo_std_types; Type: TABLE; Schema: building_power; Owner: -
--

CREATE TABLE building_power.trafo_std_types (
    grid_id bigint,
    trafo_std_types_id character varying,
    i0_percent character varying,
    pfe_kw character varying,
    vkr_percent character varying,
    sn_mva character varying,
    vn_lv_kv character varying,
    vn_hv_kv character varying,
    vk_percent character varying,
    shift_degree character varying,
    vector_group character varying,
    tap_side character varying,
    tap_neutral character varying,
    tap_min character varying,
    tap_max character varying,
    tap_step_degree character varying,
    tap_step_percent character varying,
    tap_phase_shifter character varying,
    vk0_percent character varying,
    vkr0_percent character varying,
    mag0_percent character varying,
    mag0_rx character varying,
    si0_hv_partial character varying
);


--
-- Name: variable_variable_id_seq; Type: SEQUENCE; Schema: building_power; Owner: -
--

CREATE SEQUENCE building_power.variable_variable_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: variable_variable_id_seq; Type: SEQUENCE OWNED BY; Schema: building_power; Owner: -
--

ALTER SEQUENCE building_power.variable_variable_id_seq OWNED BY building_power.variable.variable_id;


--
-- Name: network_edges network_edge_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_edges ALTER COLUMN network_edge_id SET DEFAULT nextval('building_power.network_edges_network_edge_id_seq'::regclass);


--
-- Name: network_vertices network_vertix_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_vertices ALTER COLUMN network_vertix_id SET DEFAULT nextval('building_power.network_vertices_network_vertix_id_seq'::regclass);


--
-- Name: pandapower_grids grid_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.pandapower_grids ALTER COLUMN grid_id SET DEFAULT nextval('building_power.pandapower_grids_grid_id_seq'::regclass);


--
-- Name: simulation_outputs simulation_output_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_outputs ALTER COLUMN simulation_output_id SET DEFAULT nextval('building_power.simulation_outputs_simulation_output_id_seq'::regclass);


--
-- Name: simulation_variable variable_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_variable ALTER COLUMN variable_id SET DEFAULT nextval('building_power.simulation_variable_variable_id_seq'::regclass);


--
-- Name: variable variable_id; Type: DEFAULT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.variable ALTER COLUMN variable_id SET DEFAULT nextval('building_power.variable_variable_id_seq'::regclass);


--
-- Name: building_power building_power_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.building_power
    ADD CONSTRAINT building_power_pkey PRIMARY KEY (sample_time, bldg_id);


--
-- Name: bus_power_profile_assignments bus_distributed_metadata_pandapower_grid_id_pandapower_bus__key; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.bus_power_profile_assignments
    ADD CONSTRAINT bus_distributed_metadata_pandapower_grid_id_pandapower_bus__key UNIQUE (pandapower_grid_id, pandapower_bus_index, power_profile_id);


--
-- Name: bus_power_profile_assignments bus_distributed_metadata_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.bus_power_profile_assignments
    ADD CONSTRAINT bus_distributed_metadata_pkey PRIMARY KEY (bus_profile_assignment_id);


--
-- Name: pandapower_grids grid_name_key; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.pandapower_grids
    ADD CONSTRAINT grid_name_key UNIQUE (grid_name);


--
-- Name: network_edges network_edges_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_edges
    ADD CONSTRAINT network_edges_pkey PRIMARY KEY (network_edge_id);


--
-- Name: network_vertices network_vertices_pandapower_grid_id_pandapower_bus_index_key; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_vertices
    ADD CONSTRAINT network_vertices_pandapower_grid_id_pandapower_bus_index_key UNIQUE (pandapower_grid_id, pandapower_bus_index);


--
-- Name: network_vertices network_vertices_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_vertices
    ADD CONSTRAINT network_vertices_pkey PRIMARY KEY (network_vertix_id);


--
-- Name: pandapower_grids pandapower_grids_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.pandapower_grids
    ADD CONSTRAINT pandapower_grids_pkey PRIMARY KEY (grid_id);


--
-- Name: power_profiles power_profiles_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.power_profiles
    ADD CONSTRAINT power_profiles_pkey PRIMARY KEY (power_profile_id);


--
-- Name: processed_files processed_files_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.processed_files
    ADD CONSTRAINT processed_files_pkey PRIMARY KEY (filename);


--
-- Name: simulation_outputs simulation_outputs_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_outputs
    ADD CONSTRAINT simulation_outputs_pkey PRIMARY KEY (simulation_output_id);


--
-- Name: simulation_timeseries simulation_timeseries_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_timeseries
    ADD CONSTRAINT simulation_timeseries_pkey PRIMARY KEY (variable_id, bucket);


--
-- Name: simulation_variable simulation_variable_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_variable
    ADD CONSTRAINT simulation_variable_pkey PRIMARY KEY (variable_id);


--
-- Name: simulation_variable simulation_variable_simulation_id_element_type_element_inde_key; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_variable
    ADD CONSTRAINT simulation_variable_simulation_id_element_type_element_inde_key UNIQUE (simulation_id, element_type, element_index, variable_name);


--
-- Name: power_profiles unique_grid_profile_name; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.power_profiles
    ADD CONSTRAINT unique_grid_profile_name UNIQUE (pandapower_grid_id, power_profile_name);


--
-- Name: variable variable_pkey; Type: CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.variable
    ADD CONSTRAINT variable_pkey PRIMARY KEY (variable_id);


--
-- Name: building_power_sample_time_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX building_power_sample_time_idx ON building_power.building_power USING btree (sample_time DESC);


--
-- Name: idx_building_power_building_id; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_building_power_building_id ON building_power.building_power USING btree (bldg_id);


--
-- Name: idx_building_power_source_file; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_building_power_source_file ON building_power.building_power USING btree (source_file);


--
-- Name: idx_building_power_time; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_building_power_time ON building_power.building_power USING btree (sample_time);


--
-- Name: idx_edges_network; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_edges_network ON building_power.network_edges USING btree (pandapower_grid_id);


--
-- Name: idx_edges_source; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_edges_source ON building_power.network_edges USING btree (pandapower_grid_id, source_pandapower_bus_index);


--
-- Name: idx_edges_target; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_edges_target ON building_power.network_edges USING btree (pandapower_grid_id, target_pandapower_bus_index);


--
-- Name: idx_grid_metadata; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_grid_metadata ON building_power.pandapower_grids USING gin (grid_metadata jsonb_path_ops);


--
-- Name: idx_grid_name; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_grid_name ON building_power.pandapower_grids USING btree (grid_name);


--
-- Name: idx_pandapower_grids_grid_id; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_pandapower_grids_grid_id ON building_power.pandapower_grids USING btree (grid_id);


--
-- Name: idx_simulation_data_element; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_data_element ON building_power.simulation_data USING btree (simulation_id, element_type, element_index);


--
-- Name: idx_simulation_data_sim_bucket; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_data_sim_bucket ON building_power.simulation_data USING btree (simulation_id, bucket);


--
-- Name: idx_simulation_data_variable; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_data_variable ON building_power.simulation_data USING btree (simulation_id, variable_name);


--
-- Name: idx_simulation_outputs_metadata; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_outputs_metadata ON building_power.simulation_outputs USING gin (parameters jsonb_path_ops);


--
-- Name: idx_simulation_timeseries_bucket; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_timeseries_bucket ON building_power.simulation_timeseries USING btree (bucket);


--
-- Name: idx_simulation_variable_element; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_variable_element ON building_power.simulation_variable USING btree (simulation_id, element_type, element_index);


--
-- Name: idx_simulation_variable_sim; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_simulation_variable_sim ON building_power.simulation_variable USING btree (simulation_id);


--
-- Name: idx_vertices_metadata; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_vertices_metadata ON building_power.network_vertices USING gin (vertix_metadata jsonb_path_ops);


--
-- Name: idx_vertices_network; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX idx_vertices_network ON building_power.network_vertices USING btree (network_vertix_id);


--
-- Name: output_timeseries_step_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_step_idx ON building_power.output_timeseries USING btree (step_index);


--
-- Name: output_timeseries_ts_brin_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_ts_brin_idx ON building_power.output_timeseries USING brin (ts);


--
-- Name: output_timeseries_ts_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_ts_idx ON building_power.output_timeseries USING btree (ts DESC);


--
-- Name: output_timeseries_var_step_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_var_step_idx ON building_power.output_timeseries USING btree (variable_id, step_index);


--
-- Name: output_timeseries_var_ts_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_var_ts_idx ON building_power.output_timeseries USING btree (variable_id, ts);


--
-- Name: output_timeseries_variable_id_ts_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX output_timeseries_variable_id_ts_idx ON building_power.output_timeseries USING btree (variable_id, ts DESC);


--
-- Name: power_profiles_power_profile_id_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE UNIQUE INDEX power_profiles_power_profile_id_idx ON building_power.power_profiles USING btree (power_profile_id);


--
-- Name: uniq_output_timeseries; Type: INDEX; Schema: building_power; Owner: -
--

CREATE UNIQUE INDEX uniq_output_timeseries ON building_power.output_timeseries USING btree (variable_id, ts);


--
-- Name: variable_simulation_output_id_variable_name_idx; Type: INDEX; Schema: building_power; Owner: -
--

CREATE INDEX variable_simulation_output_id_variable_name_idx ON building_power.variable USING btree (simulation_output_id, variable_name);


--
-- Name: building_power ts_cagg_invalidation_trigger; Type: TRIGGER; Schema: building_power; Owner: -
--

CREATE TRIGGER ts_cagg_invalidation_trigger AFTER INSERT OR DELETE OR UPDATE ON building_power.building_power FOR EACH ROW EXECUTE FUNCTION _timescaledb_functions.continuous_agg_invalidation_trigger('4');


--
-- Name: output_timeseries ts_cagg_invalidation_trigger; Type: TRIGGER; Schema: building_power; Owner: -
--

CREATE TRIGGER ts_cagg_invalidation_trigger AFTER INSERT OR DELETE OR UPDATE ON building_power.output_timeseries FOR EACH ROW EXECUTE FUNCTION _timescaledb_functions.continuous_agg_invalidation_trigger('6');


--
-- Name: building_power ts_insert_blocker; Type: TRIGGER; Schema: building_power; Owner: -
--

CREATE TRIGGER ts_insert_blocker BEFORE INSERT ON building_power.building_power FOR EACH ROW EXECUTE FUNCTION _timescaledb_functions.insert_blocker();


--
-- Name: output_timeseries ts_insert_blocker; Type: TRIGGER; Schema: building_power; Owner: -
--

CREATE TRIGGER ts_insert_blocker BEFORE INSERT ON building_power.output_timeseries FOR EACH ROW EXECUTE FUNCTION _timescaledb_functions.insert_blocker();


--
-- Name: bus_geodata bus_geodata_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.bus_geodata
    ADD CONSTRAINT bus_geodata_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: bus bus_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.bus
    ADD CONSTRAINT bus_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: bus_power_profile_assignments bus_power_profile_assignments_power_profiles_fk; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.bus_power_profile_assignments
    ADD CONSTRAINT bus_power_profile_assignments_power_profiles_fk FOREIGN KEY (power_profile_id) REFERENCES building_power.power_profiles(power_profile_id);


--
-- Name: dtypes dtypes_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.dtypes
    ADD CONSTRAINT dtypes_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: ext_grid ext_grid_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.ext_grid
    ADD CONSTRAINT ext_grid_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: fuse_std_types fuse_std_types_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.fuse_std_types
    ADD CONSTRAINT fuse_std_types_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: grid_tables grid_tables_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.grid_tables
    ADD CONSTRAINT grid_tables_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: line_geodata line_geodata_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.line_geodata
    ADD CONSTRAINT line_geodata_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: line line_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.line
    ADD CONSTRAINT line_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: line_std_types line_std_types_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.line_std_types
    ADD CONSTRAINT line_std_types_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: network_edges network_edges_pandapower_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_edges
    ADD CONSTRAINT network_edges_pandapower_grid_id_fkey FOREIGN KEY (pandapower_grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: network_edges network_edges_pandapower_grid_id_source_pandapower_bus_ind_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_edges
    ADD CONSTRAINT network_edges_pandapower_grid_id_source_pandapower_bus_ind_fkey FOREIGN KEY (pandapower_grid_id, source_pandapower_bus_index) REFERENCES building_power.network_vertices(pandapower_grid_id, pandapower_bus_index) ON DELETE CASCADE;


--
-- Name: network_edges network_edges_pandapower_grid_id_target_pandapower_bus_ind_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_edges
    ADD CONSTRAINT network_edges_pandapower_grid_id_target_pandapower_bus_ind_fkey FOREIGN KEY (pandapower_grid_id, target_pandapower_bus_index) REFERENCES building_power.network_vertices(pandapower_grid_id, pandapower_bus_index) ON DELETE CASCADE;


--
-- Name: network_vertices network_vertices_network_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_vertices
    ADD CONSTRAINT network_vertices_network_id_fkey FOREIGN KEY (pandapower_grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: network_vertices network_vertices_pandapower_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.network_vertices
    ADD CONSTRAINT network_vertices_pandapower_grid_id_fkey FOREIGN KEY (pandapower_grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: output_timeseries output_timeseries_variable_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.output_timeseries
    ADD CONSTRAINT output_timeseries_variable_id_fkey FOREIGN KEY (variable_id) REFERENCES building_power.variable(variable_id) ON DELETE CASCADE;


--
-- Name: parameters parameters_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.parameters
    ADD CONSTRAINT parameters_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: power_profiles power_profiles_pandapower_grids_fk; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.power_profiles
    ADD CONSTRAINT power_profiles_pandapower_grids_fk FOREIGN KEY (pandapower_grid_id) REFERENCES building_power.pandapower_grids(grid_id);


--
-- Name: simulation_outputs simulation_outputs_pandapower_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_outputs
    ADD CONSTRAINT simulation_outputs_pandapower_grid_id_fkey FOREIGN KEY (pandapower_grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE SET NULL;


--
-- Name: simulation_timeseries simulation_timeseries_variable_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.simulation_timeseries
    ADD CONSTRAINT simulation_timeseries_variable_id_fkey FOREIGN KEY (variable_id) REFERENCES building_power.simulation_variable(variable_id);


--
-- Name: trafo3w_std_types trafo3w_std_types_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.trafo3w_std_types
    ADD CONSTRAINT trafo3w_std_types_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: trafo trafo_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.trafo
    ADD CONSTRAINT trafo_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- Name: trafo_std_types trafo_std_types_grid_id_fkey; Type: FK CONSTRAINT; Schema: building_power; Owner: -
--

ALTER TABLE ONLY building_power.trafo_std_types
    ADD CONSTRAINT trafo_std_types_grid_id_fkey FOREIGN KEY (grid_id) REFERENCES building_power.pandapower_grids(grid_id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict dglEAbRfDMMbQus7KO66tkoYLHwtfjenrivdAPcI61KIc6a6WHizUCTI5faIW0r

