import os
from i2b2_ssmix_etl.src.core import hash_patient_id, parse_tree, upsert_df
import psycopg
from psycopg import sql
import numpy as np
import pandas as pd


def upsert_patient_mapping(
        ssmixroot: str, 
        project_id: str,
        patient_ide_source: str,
        source_system_cd: str, 
        upload_id: int, 
        dsn: str,
        schema: str,
    ):
    """Upserts patient mapping data from SS-MIX2 storage into the patient_mapping table in PostgreSQL.

    Workflow:
        1. Scan the SS-MIX2 storage directory tree to find patient directories 
        2. For each patient ID, hash it to create patient_ide
        3. Check existing patient_mapping entries in the database to avoid duplicates
        4. Assign new patient_num values for new patients
        5. Upsert the data into the patient_mapping table

    Args:
        ssmixroot (str): Root directory of the SS-MIX2 storage. Must be an absolute path.
        project_id (str): Project ID for the i2b2 project.
        patient_ide_source (str): Source system code for the patient ID (e.g., hospital code).
        source_system_cd (str): Source system code for the data (e.g., hospital code).
        upload_id (int): Upload ID for the data load session.
        dsn (str): Data Source Name for connecting to PostgreSQL.
        schema (str): Schema name in the PostgreSQL database where the patient_mapping table resides.

    """
    # NOTE: ⚠️ You should run this for a single process run. Otherwise, there may be conflicts.
    # NOTE: PKs are patient_ide and patient_ide_source 
    # TODO: Current implementation does not map different IDs from different sites to the same patient.
    #       This should be improved in the future.
    # Patient_mappingは本来的には複数の施設の患者を一意のIDに紐づけるためのテーブルであるが、
    # 実際のID -> patient_numにマッピングするにあたり、何らかそれを保持する必要がある。
    # そのため、patient_mappingテーブルをその目的で使っている。
    # ただし、現状ではSS-MIX2の患者IDは施設ごとに異なるため、同じ患者が異なる施設で異なるIDを持つ場合に
    # それらを同じpatient_numにマッピングすることができない。
    # これは将来的に改善する必要がある。

    # Load all existing patient mappings from the database
    existing_mappings = pd.DataFrame()
    with psycopg.connect(dsn) as conn:
        q = sql.SQL("SELECT * FROM {}.patient_mapping WHERE patient_ide_source=%s AND project_id=%s")\
            .format(sql.Identifier(schema))
        existing_mappings = pd.read_sql(q.as_string(conn), conn, params=(patient_ide_source, project_id))
    # Collect new patient mapping data
    patient_mapping_data = []
    for patient_path in parse_tree(ssmixroot=ssmixroot, start_dir=ssmixroot, target_level=3, abs_path=True):
        # Get Patient ID from path
        patient_id = os.path.basename(patient_path)
        # IDのハッシュ化 (PATIENT_IDE)
        patient_ide = hash_patient_id(patient_id)
        # Patient mapping のためのオブジェクトを作成
        patient_mapping_row = {
            "patient_ide": patient_ide,
            "patient_ide_source": patient_ide_source,
            "patient_num": np.nan,  # Will be filled later
            "patient_ide_status": "A",
            "project_id": project_id,
            "update_date": "",
            "download_date": "",
            "import_date": "",
            "sourcesystem_cd": source_system_cd,
            "upload_id": upload_id, # int
        }
        patient_mapping_data.append(patient_mapping_row)
    new_mappings = pd.DataFrame(patient_mapping_data)

    # Add missing patient_num from existing mappings
    if not existing_mappings.empty:
        merged = pd.merge(
            new_mappings,
            existing_mappings[['patient_ide', 'patient_ide_source', 'project_id', 'patient_num']],
            on=['patient_ide', 'patient_ide_source', 'project_id'],
            how='left',
            suffixes=('', '_existing')
        )
        merged['patient_num'] = merged['patient_num'].combine_first(merged['patient_num_existing'])
        new_mappings = merged.drop(columns=['patient_num_existing'])
    # Find available patient_num from `patient_dimension` table (not patient_mapping table)
    # NOTE: patient_num should be globally unique in the entire i2b2 database, not just in the patient_mapping table.
    # Therefore, it is safer to find the max patient_num from the patient_dimension table.
    with psycopg.connect(dsn) as conn:
        q = sql.SQL("SELECT MAX(patient_num) AS max_patient_num FROM {}.patient_dimension")\
            .format(sql.Identifier(schema))
        result = conn.execute(q).fetchone()
        max_patient_num = result[0] if result and result[0] is not None else -1
    # Ensure new patient_num starts from max of both tables
    if existing_mappings['patient_num'].max() is not None:
        if existing_mappings['patient_num'].max() > max_patient_num:
            raise ValueError("Inconsistent patient_num between patient_mapping and patient_dimension tables.")
    # Assign new patient_num to those without one
    needs_id = new_mappings['patient_num'].isna()
    n_missing = int(needs_id.sum())
    if n_missing:
        start = max_patient_num + 1
        new_ids = pd.RangeIndex(start, start + n_missing)  # contiguous ints
        new_mappings.loc[needs_id, 'patient_num'] = new_ids
    new_mappings['patient_num'] = new_mappings['patient_num'].astype(int) # Should not have nan
    # Fill date fields with current timestamp
    now = pd.Timestamp.now().to_pydatetime().replace(tzinfo=None)
    for c in ['update_date', 'download_date', 'import_date']:
        new_mappings[c] = now

    # Upsert into the database
    upsert_df(new_mappings, 
              f"{schema}.patient_mapping", 
              # PK columns (They must have constraint in the DB)
              ['patient_ide', 'patient_ide_source', 'project_id'], 
              dsn)
    
    print(f"Upserted {len(new_mappings)} records into {schema}.patient_mapping")
    
