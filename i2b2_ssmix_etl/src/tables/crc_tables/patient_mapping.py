
import os
from typing import Generator

def _parse_tree(
    current_level: int, target_level: int, abs_path: bool, current_path: str
) -> Generator[str]:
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
) -> Generator[str]:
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


def patient_id_to_path(patient_id: str, ssmixroot:str) -> str:
    """Converts a patient ID into the path to the patient's directory in an SS-MIX2 storage.
    
    Args:
        patient_id (str): Patient ID. Must be a string of 6 or more alphanumeric characters.
        ssmixroot (str): Root directory of the SS-MIX2 storage. Must be an absolute path.

    Returns:    
        str: Path to the patient's directory.
    """
    patient_path = os.path.join(
        ssmixroot,
        patient_id[0:3],
        patient_id[3:6],
        patient_id,
    )
    return patient_path