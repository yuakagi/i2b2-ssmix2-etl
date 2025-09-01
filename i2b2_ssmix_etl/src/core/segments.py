"""Core classes and functions for HL7 segments."""

import re
import unicodedata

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

def normalize_line(line: str) -> str:
    """Performs minium cleaing to a line of strings."""
    # Dashes to be normalized (all of these to -> '-')
    R_DASHES = r"－|-|‐|−|‒|—|–|―|ｰ|─|━|ㅡ|ـ|⁻|₋"  # Do NOT include 'ー' in this (The one seen in 'コード'.)

    # Clean diacritics (ハ゜クリタキセル -> パクリタキセル)
    line = _fix_jp_diacritics(line)
    # Unicodedata normalization
    line = unicodedata.normalize("NFKC", line)
    # Normalize dashes
    # NOTE: This may leads to unexpected results.
    #       However, this should be safe in Japanese texts where dashes are used indistingushably.
    line = re.sub(R_DASHES, "-", line)
    # Normalize white spaces
    line = line.strip()
    line = re.sub(r"\s+", " ", line)
    # Remove spaces adjacent to separators
    line = re.sub(r"\s*([\||\^|\~|\-|\.|\/|\_]{1})\s*", r"\1", line)

    return line


class Hl7Segment:
    """"""

    def __init__(self, segment_str: str):
        # Clean the input string
        clean_str = normalize_line(segment_str)  
        # split by '|'
        fields = clean_str.split("|")
        # Segment name
        self.name = fields[0]
        is_msh = self.name == "MSH"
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
        
        In HL7 ver 2.5, if the segment can contain fields shroter than the maximum defined length.
        Therefore, if a field is not present, it should return None instead of raising an AttributeError.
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
        return self.name
