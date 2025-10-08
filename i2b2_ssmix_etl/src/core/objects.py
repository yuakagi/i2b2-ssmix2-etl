
import re
from typing import Optional
import unicodedata
from . import config

 
_RE_DASHES = re.compile(r"[－\-‐−‒—–―ｰ─━ㅡـ⁻₋]") # Do NOT include 'ー' in this (The one seen in 'コード'.)
_RE_WS_NO_NL = re.compile(r"[^\S\r\n]+")           # spaces/tabs only
_RE_SEP_SP = re.compile(r"[ \t]*([|^~\-./_])[ \t]*")  # trim spaces around separators

def _fix_jp_diacritics(text: str) -> str:
    """Concatenates Japanese characters with separated diacritics (゛or ゜).
    This operation joins characters with their respective diacritics, as shown below:
        ミトメス゛ -> ミトメズ
        ハ゜クリタキセル -> パクリタキセル
    Args:
        text (str): Input Japanese text that may contain separated diacritics.

    Returns:
        str: Cleaned text with concatenated diacritics.
    """
    # Encode
    encoded_text = text.encode(encoding="utf-8")

    for param in [
        # Params for joining Japanese 'dakuten' (full-width and half-width)
        (b"\xe3\x82\x9b", b"\xe3\x82\x99"),  # ゛(full)
        (b"\xef\xbe\x9e", b"\xe3\x82\x99"),  # ゛(half)
        # Params for joining Japanese 'handakuten' (full-width and half-width)
        (b"\xe3\x82\x9c", b"\xe3\x82\x9a"),  # ゜(full)
        (b"\xef\xbe\x9f", b"\xe3\x82\x9a"),  # ゜(half)
    ]:
        encoded_text = re.sub(*param, encoded_text)

    # Decode
    text = encoded_text.decode(encoding="utf-8")

    return text

def _normalize_text(text: str) -> str:
    """Perform minimal cleaning on texts."""
    text = _fix_jp_diacritics(text)
    text = unicodedata.normalize("NFKC", text)
    text = _RE_DASHES.sub("-", text)
    text = text.strip(" \t")                 # don't strip newlines
    text = _RE_WS_NO_NL.sub(" ", text)       # collapse spaces/tabs, not newlines
    text = _RE_SEP_SP.sub(r"\1", text)
    return text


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

class Hl7Segment:
    """HL7 segment as a python object."""

    def __init__(self, segment_str: str):
        # split by '|'
        fields = segment_str.split("|")
        # Segment ID (first field)
        self.id = fields[0]
        is_msh = self.id == "MSH"
        if is_msh:
            fields = fields[0:1] + ["|"] + fields[1:]  # MSH-1 is a field separator "|"
        # Store fields
        for seg_no, seg_val in enumerate(fields, start=0):
            # Set attributes dynamically (like, self._0 = 'OBX')
            setattr(self, f"_{seg_no}", seg_val)
        # Length
        self.length = len(fields)
        # NOTE: For MSH, self._1 is '|'. The length includes it.

    def __getattribute__(self, name: str):
        """Override to return None for non-existing attributes starting with '_'.
        
        In HL7 v2.5, segments may contain fewer fields than the maximum defined length. 
        If a field is not present, return None instead of raising AttributeError
        """
        # If the attribute name starts with '_', return None if it does not exist.
        if name.startswith("_"):
            try:
                return super().__getattribute__(name)
            except AttributeError:
                return None
        # For other attributes, use the default behavior.
        return super().__getattribute__(name)
    
    def __len__(self):
        return self.length
    
    def __str__(self):
        return self.id
    
    def __iter__(self):
        for i in range(self.length):
            yield getattr(self, f"_{i}")

class Hl7Message:
    """HL7 message as a python object.
    
    Attributes:
        text (str): The entire HL7 message text.
        segments (tuple[Hl7Segment, ...]): Tuple of Hl7Segment objects in the message.
        segment_ids (tuple[str, ...]): Tuple of segment IDs in the message, in order.
    """

    def __init__(self, message_path: str, encoding):
        # Collect all segments in the message in the exact order.
        self.text, self.segments, self.segment_ids = self._read_message(message_path, encoding)

    def _read_message(
        self, file_path: str, encoding: Optional[str] = None
    ) -> tuple[str, tuple[Hl7Segment, ...], tuple[str, ...]]:
        """
        Read HL7 message lines from a file, normalize the entire text once,
        and yield Hl7Segment objects line by line.
        """
        if encoding is None:
            encoding = config.HL7_ENCODING  # e.g., "iso2022_jp"

        with open(file_path, encoding=encoding) as f:
            raw_text = f.read()

        # Normalize the whole text at once (preserving newlines)
        normalized_text = _normalize_text(raw_text)

        # Iterate line by line after normalization
        segments = []
        segment_ids = []
        for line in normalized_text.splitlines():
            if not line:
                continue
            segment = Hl7Segment(line)
            segments.append(segment)
            segment_ids.append(segment.id)
        # Convert to tuples for immutability
        segments = tuple(segments)
        segment_ids = tuple(segment_ids)

        return normalized_text, segments, segment_ids
    
    def __len__(self):
        return len(self.segments)

    def __iter__(self):
        return iter(self.segments)
                
    
            
class ADT00(Hl7Message):
    """ADT-00 message as a pyhton object.

    On instantiation, the message string is parsed and segments are stored as attributes.
    
    Example:

       ```
       # Instantiate from a message string
       adt00 = ADT00(message_path)

       # Access segments
       patient_location = adt00.pv1._3  # Patient location from PV1-3

       # etc
        
       ```
    """

    def __init__(self, message_path: str, encoding: Optional[str] = None):
        super().__init__(message_path, encoding)
    
    def __str__(self):
        return "ADT00"
    
                
    
                

