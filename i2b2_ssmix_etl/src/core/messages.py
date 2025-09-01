
import os
import re
from typing  import Optional, Iterator
from . import config
from .segments import Hl7Segment

def read_message_lines(
    file_path: str, encoding: Optional[str] = None
) -> Iterator[Hl7Segment]:
    """
    Reads HL7 message lines from a file and yields Hl7Segment objects.
    """
    # Set encoding
    if encoding is None:
        encoding = config.HL7_ENCODING # iso2022_jp
    # If no specific segments are passed, parse all segments.
    if segments_parsed is None:
        segments_parsed = ()

    # Convert segments_parsed to a tuple for faster lookups in startswith().
    if not isinstance(segments_parsed, tuple):
        segments_parsed = tuple(segments_parsed)

    with open(file_path, encoding=encoding) as f:
        # Iterate through lines (line = segment in string)
        for segment_str in f:
            segment = Hl7Segment(segment_str)
            yield segment


def _get_segment_names_from_structure(structure: dict) -> set[str]:
    """Recursively extract segment names from a message structure dictionary."""
    regex = r"^[A-Z]{2}[A-Z0-9]$"
    segment_names = set()
    for key, value in structure.items():
        if isinstance(key, str) and re.match(regex, key):
            segment_names.add(key)
        if isinstance(value, dict):  # recurse into nested dicts
            segment_names.update(_get_segment_names_from_structure(value))
    return segment_names

class ADT00:
    """ADT-00 message as a pyhton object.

    On instantiation, the message string is parsed and segments are stored as attributes.
    
    Example:

       ```
       # Instantiate from a message string
       adt00 = ADT00(message_str)

       # Access segments
       patient_location = adt00.pv1._3  # Patient location from PV1-3

       # etc
        
       ```
    """

    # Mesage structure
    structure = {
        "ENV":None,
        "PID":None,
        "NK1":[],
        "PV1":None,
        "DB1":[],
        "OBX":[],
        "AL1":[],
        "IN1":[],
    }
    used_segments = _get_segment_names_from_structure(structure)
    segment_groups = None

    def __init__(self, message_str: str):
        # Collect all segments in the message in the exact order.
        segment_pool = []
        for segment in read_message_lines(message_str):
            if segment.name in self.used_segments:
                segment_pool.append(segment)
        # Seggregate segments into groups based on the structure.
                

