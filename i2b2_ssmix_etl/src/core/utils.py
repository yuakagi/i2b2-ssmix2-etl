"""General utils"""

import os
import re
import gc
import sys
import json
import hashlib
from typing import Callable, Iterator
from datetime import datetime
import psycopg
from psycopg import sql
import pandas as pd
import numpy as np


class LogRedirector:
    """Context manager to redirect standard output and error logs to a text file."""

    def __init__(self, log_dir: str = None, file_name: str = None) -> None:
        """
        Initializes the LogRedirector with an optional log file path.

        Args:
            log_dir (str, optional): Path to the directory where the log file will be saved.
                If None, no redirection occurs.
            file_name (str, optional): Name of the log file.
                If not specified, the file name will be 'logfile_<current time>.txt'.
        """
        self.redirect = log_dir is not None
        if self.redirect:
            if file_name is None:
                # Generate a file name based on the current time if not provided
                dt_str = datetime.now().strftime("%Y%m%d%H%M%S")
                file_name = f"logfile_{dt_str}.txt"

            # If file_name is an absolute path, skip joining it with log_dir
            if not os.path.isabs(file_name):
                log_file = os.path.join(log_dir, file_name)
            else:
                log_file = file_name

            self.log_file = os.path.abspath(log_file)
        else:
            self.log_file = None
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        self.writer = None

    def __enter__(self):
        """Enters the context manager, redirecting stdout and stderr to the log file."""
        if self.redirect:
            try:
                print(f"Standard outputs and errors are redirected to {self.log_file}")
                print("See the file for details.")
                self.writer = open(self.log_file, "a", encoding="utf-8")
                sys.stdout = self.writer
                sys.stderr = self.writer
            except Exception as e:
                # Restore the original stdout and stderr in case of failure
                sys.stdout = self.original_stdout
                sys.stderr = self.original_stderr
                print(f"Failed to redirect logs: {e}")
                raise

    def __exit__(self, exception_type, exception_value, traceback):
        """
        Exits the context manager, restoring stdout and stderr.

        Args:
            exception_type, exception_value, traceback: Exception information if raised during the block.
        """
        if self.redirect:
            try:
                sys.stdout = self.original_stdout
                sys.stderr = self.original_stderr
            finally:
                # Ensure the file is closed properly even if an exception occurs
                if self.writer:
                    self.writer.close()


def hash_patient_id(patient_id: str, salt: str = "") -> str:
    """
    Hash a patient ID using SHA-256.

    Args:
        patient_id (str): The patient identifier (string).
        salt (str, optional): An additional salt string to make hashes more secure.
                              Use a fixed, secret salt for consistency.

    Returns:
        str: Hexadecimal SHA-256 hash.
    """
    # Combine salt and ID
    input_str = (salt + patient_id).encode("utf-8")
    # Compute SHA-256
    hashed = hashlib.sha256(input_str).hexdigest()
    return hashed


def _parse_tree(
    current_level: int, target_level: int, abs_path: bool, current_path: str
) -> Iterator[str]:
    """Helper function for 'parse_tree'.

    This function recursively yields all paths in the target level.
    """
    if current_level > target_level:
        return

    with os.scandir(current_path) as it:
        for entry in it:
            new_path = os.path.join(current_path, entry.name)
            if current_level == target_level:
                yield new_path if abs_path else entry.name
            else:
                yield from _parse_tree(
                    current_level + 1, target_level, abs_path, new_path
                )


def parse_tree(
    ssmixroot: str,
    start_dir: str,
    target_level: int,
    abs_path: bool = False,
) -> Iterator[str]:
    """Yields paths existing in the given directory tree level in an SS-MIX2 storage.

    The tree levels:
    1: 1st to 3rd characters of patient IDs.
    2: 4th to 6th characters of patient IDs.
    3: Full patient IDs. (If you want to extract patient IDs, this is the level.)
    4: Date folders or "-" folders. (Date folders store time-variable data, whereas "-" folders store static data.)
    5: Data type folders.
    6: Data files.

    Args:
        ssmixroot (str): Root directory of the SS-MIX2 storage. Must be an absolute path.
        start_dir (str): Directory to start parsing the directory tree from.
            This path must be an absolute path.
        target_level(int, from 1 to 6): Level of interest.

        abs_path (bool): If true, this function returns absolute paths. If false, it returns only the base names.
    Yields:
            str : Path in the target level.
    """
    if not 1 <= target_level <= 6:
        raise ValueError("target_level must be an integer between 1 and 6.")
    # Ensure paths are absolute
    start_dir = os.path.abspath(start_dir)
    # Determine the current level
    start_level = start_dir.count("/") - ssmixroot.count("/")

    return _parse_tree(start_level + 1, target_level, abs_path, start_dir)


def patient_id_to_path(patient_id: str, ssmixroot: str) -> str:
    """Converts a patient ID into the path to the patient's directory in an SS-MIX2 storage.

    Args:
        patient_id (str): Patient ID. Must be a string of 6 or more alphanumeric characters.
        ssmixroot (str): Root directory of the SS-MIX2 storage. Must be an absolute path.
    """

    patient_path = os.path.join(
        ssmixroot,
        patient_id[0:3],
        patient_id[3:6],
        patient_id,
    )
    return patient_path


def upsert_df(df: pd.DataFrame, table: str, pk_cols: list[str], dsn:str) -> int:
    """Upserts a pandas DataFrame into a PostgreSQL table."""
    if df.empty:
        return 0
    if not pk_cols:
        raise ValueError("pk_cols must be non-empty")

    cols = list(df.columns)
    rows = [tuple(None if pd.isna(x) else x for x in r)
            for r in df.itertuples(index=False, name=None)]

    # Safe identifiers
    if "." in table:
        schema, tbl = table.split(".", 1)
        tbl_ident = sql.SQL("{}.{}").format(sql.Identifier(schema), sql.Identifier(tbl))
    else:
        tbl_ident = sql.Identifier(table)

    col_list = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    pk_list  = sql.SQL(", ").join(sql.Identifier(c) for c in pk_cols)
    non_pk   = [c for c in cols if c not in pk_cols]

    if non_pk:
        set_pairs = sql.SQL(", ").join(
            sql.SQL("{} = EXCLUDED.{}").format(sql.Identifier(c), sql.Identifier(c))
            for c in non_pk
        )
        on_conflict = sql.SQL("ON CONFLICT ({}) DO UPDATE SET {}").format(pk_list, set_pairs)
    else:
        on_conflict = sql.SQL("ON CONFLICT ({}) DO NOTHING").format(pk_list)

    # Build placeholder string for VALUES
    placeholders = sql.SQL(", ").join(sql.Placeholder() * len(cols))
    insert_stmt = sql.SQL("INSERT INTO {} ({}) VALUES ({}) {}").format(
        tbl_ident, col_list, placeholders, on_conflict
    )

    # Transactional upsert
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.executemany(insert_stmt, rows)

    return len(rows)
