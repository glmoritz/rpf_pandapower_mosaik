#!/usr/bin/env python3
"""Simple script to create the new tables."""
import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

db_url = (
    f"postgresql://{os.getenv('POSTGRES_DB_USER', 'root')}:"
    f"{os.environ['POSTGRES_DB_PASSWORD']}@"
    f"{os.getenv('POSTGRES_DB_HOST', 'localhost')}:"
    f"{os.getenv('POSTGRES_DB_PORT', '5433')}/"
    f"{os.getenv('POSTGRES_DB_NAME', 'duilio')}"
)
engine = create_engine(db_url)

print("Connecting to database...")
with engine.connect() as conn:
    print("Adding bucket_size_seconds column...")
    conn.execute(text("""
        ALTER TABLE building_power.simulation_outputs 
        ADD COLUMN IF NOT EXISTS bucket_size_seconds INT DEFAULT 900;
    """))
    conn.commit()
    
    print("Creating simulation_data table...")
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS building_power.simulation_data (
            simulation_id INT NOT NULL,
            bucket TIMESTAMPTZ NOT NULL,
            element_type TEXT NOT NULL,
            element_index TEXT,
            variable_name TEXT NOT NULL,
            value FLOAT8 NOT NULL,
            unit TEXT
        );
    """))
    conn.commit()
    
    print("Creating indexes...")
    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_simulation_data_sim_bucket 
            ON building_power.simulation_data(simulation_id, bucket);
    """))
    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_simulation_data_element 
            ON building_power.simulation_data(simulation_id, element_type, element_index);
    """))
    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_simulation_data_variable 
            ON building_power.simulation_data(simulation_id, variable_name);
    """))
    conn.commit()
    
    print("Creating unique constraint...")
    conn.execute(text("""
        CREATE UNIQUE INDEX IF NOT EXISTS uniq_simulation_data 
            ON building_power.simulation_data(
                simulation_id, 
                bucket, 
                element_type, 
                COALESCE(element_index, ''), 
                variable_name
            );
    """))
    conn.commit()
    
    print("Done! Verifying...")
    result = conn.execute(text("SELECT COUNT(*) FROM building_power.simulation_data")).fetchone()
    print(f"simulation_data table has {result[0]} rows")

print("Migration complete!")
