from contextlib import contextmanager, ExitStack
import stat
import hashlib
import hmac
import zipfile
import zlib
import gzip
import bz2
import lzma
import codecs
import unicodedata
import io
import csv
import tempfile
import os
from pathlib import Path
import math

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

REQUIRED_COLUMNS = {"month", "sales"}
MAX_SAFE_MONTH_INDEX = 2**53 - 1
MAX_FORECAST_PERIODS = 1200  # Bound memory use to at most 100 years of monthly output.


def _snapshot_csv_input(csv_file, max_bytes, encoding):
    """Snapshot bounded decompressed CSV bytes without consuming caller streams."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= 64 * 1024 * 1024:
        raise ValueError("max_bytes must be an integer from 1 to 67108864.")
    def read_complete(source):
        buffer = io.BytesIO()
        units = 0
        kind = None
        encoder = None
        while units <= max_bytes:
            size = min(65536, max_bytes + 1 - units)
            chunk = source.read(size)
            if not isinstance(chunk, (str, bytes)):
                raise ValueError("CSV stream read must return bytes or text.")
            if len(chunk) > size:
                raise ValueError("CSV snapshot exceeded the requested block size.")
            if kind is not None and type(chunk) is not kind:
                raise ValueError("CSV stream read type must be consistent.")
            if kind is None:
                kind = type(chunk)
                if isinstance(chunk, str):
                    encoder = codecs.getincrementalencoder(encoding)()
            if not chunk:
                break
            encoded = encoder.encode(chunk, final=False) if encoder is not None else chunk
            # CP932 maps several distinct Unicode characters to the same bytes.
            if encoder is not None and encoding == "cp932" and encoded.decode(encoding) != chunk:
                raise ValueError("CSV text cannot round-trip through cp932. Use UTF-8 or original bytes.")
            units += len(encoded)
            if units > max_bytes:
                raise ValueError("CSV input exceeds the configured decompressed byte limit.")
            buffer.write(encoded)
        if encoder is not None:
            tail = encoder.encode("", final=True)
            units += len(tail)
            buffer.write(tail)
        if units > max_bytes:
            raise ValueError("CSV input exceeds the configured decompressed byte limit.")
        buffer.seek(0)
        return buffer
    if isinstance(csv_file, (str, os.PathLike)):
        path = Path(csv_file)
        if not path.is_file():
            raise ValueError("Bounded CSV input must be a local regular file or seekable stream.")
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(path.suffix.lower(), open)
        try:
            with opener(path, "rb") as source:
                raw = read_complete(source)
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error) as exc:
            raise ValueError("CSV input is corrupt or incomplete.") from exc
    else:
        if not all(hasattr(csv_file, name) for name in ("read", "seek", "tell")) or (hasattr(csv_file, "seekable") and not csv_file.seekable()):
            raise ValueError("Bounded CSV streams must be seekable.")
        position = csv_file.tell()
        try:
            raw = read_complete(csv_file)
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error) as exc:
            raise ValueError("CSV input is corrupt or incomplete.") from exc
        finally:
            csv_file.seek(position)
    return raw


@contextmanager
def _local_csv_source(source, compression="infer", zip_member=None, member_limit=None):
    if compression not in ("infer", "none", "gzip", "bz2", "xz", "zip", "detect", None):
        raise ValueError("compression must be infer, none, gzip, bz2, xz, zip or detect.")
    if zip_member is not None:
        if not isinstance(zip_member, str) or not zip_member or "\x00" in zip_member:
            raise ValueError("zip_member must be a nonempty ZIP member name without NUL.")
        if not isinstance(source, (str, os.PathLike)) or (isinstance(source, str) and "://" in source):
            raise ValueError("zip_member requires a local ZIP path.")
    if compression is None:
        compression = "none"
    if not isinstance(source, (str, os.PathLike)) or (isinstance(source, str) and "://" in source):
        if compression != "infer" and (isinstance(source, str) or compression != "none"):
            raise ValueError("Explicit compression requires a local file path.")
        yield source
        return
    source = os.path.expanduser(os.fsdecode(source))
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with ExitStack() as stack:
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise ValueError("CSV input must be a regular file.")
            raw = stack.enter_context(os.fdopen(descriptor, "rb"))
            descriptor = None
        finally:
            if descriptor is not None:
                os.close(descriptor)
        if compression == "detect":
            magic = raw.read(10)
            # BZh can also begin a column name. Check the level and
            # first block marker (or end marker for an empty stream).
            is_bzip2 = (
                magic.startswith(b"BZh") and b"1" <= magic[3:4] <= b"9"
                and magic[4:10] in (bytes.fromhex("314159265359"), bytes.fromhex("177245385090"))
            )
            raw.seek(0)
            suffix = (".gz" if magic.startswith(b"\x1f\x8b") else ".bz2" if is_bzip2 else ".xz" if magic.startswith(b"\xfd7zXZ\x00") else ".zip" if magic[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08") else "")
        else:
            suffix = Path(source).suffix.lower() if compression == "infer" else {"none": "", "gzip": ".gz", "bz2": ".bz2", "xz": ".xz", "zip": ".zip"}[compression]
        if zip_member is not None and suffix != ".zip":
            raise ValueError("zip_member requires ZIP compression.")
        if suffix == ".gz":
            raw = stack.enter_context(gzip.GzipFile(fileobj=raw))
        elif suffix == ".bz2":
            raw = stack.enter_context(bz2.BZ2File(raw))
        elif suffix == ".xz":
            raw = stack.enter_context(lzma.LZMAFile(raw))
        elif suffix == ".zip":
            try:
                archive = stack.enter_context(zipfile.ZipFile(raw))
                # Scan every original name, even after a match. ZipInfo
                # truncates at NUL and is_dir can fail on an empty name.
                selected = None
                matches = 0
                for candidate in archive.infolist():
                    if not candidate.orig_filename or "\x00" in candidate.orig_filename:
                        raise ValueError("ZIP member names must be nonempty and free of NUL.")
                    if candidate.is_dir():
                        continue
                    if zip_member is None or candidate.orig_filename == zip_member:
                        matches += 1
                        selected = candidate
                if matches != 1:
                    if zip_member is not None:
                        raise ValueError("zip_member must match exactly one non-directory entry.")
                    raise ValueError("ZIP CSV input must contain exactly one regular member.")
                member_type = stat.S_IFMT(selected.external_attr >> 16) if selected.create_system == 3 else 0
                # is_dir() only checks for a trailing slash. The DOS
                # directory and volume-label bits can also mark non-files.
                non_file = selected.external_attr & (0x10 | 0x08)
                if non_file or member_type not in (0, stat.S_IFREG):
                    raise ValueError("ZIP CSV input member must be a regular file, not a symlink or special file.")
                if selected.flag_bits & 1:
                    raise ValueError("Encrypted ZIP CSV input is not supported.")
                # A fast rejection only. The downstream snapshot still
                # enforces the limit on bytes actually read.
                if member_limit is not None and selected.file_size > member_limit:
                    raise ValueError("CSV input exceeds the configured decompressed byte limit.")
                raw = stack.enter_context(archive.open(selected))
            except (zipfile.BadZipFile, NotImplementedError) as exc:
                raise ValueError("ZIP CSV input is corrupt or uses unsupported compression.") from exc
        try:
            yield raw
        except OSError as exc:
            # BZ2Decompressor reports format errors without an errno.
            # Keep actual filesystem errors available to callers.
            if suffix != ".bz2" or exc.errno is not None or str(exc) != "Invalid data stream":
                raise
            raise ValueError("CSV input is corrupt or incomplete (bzip2).") from exc
        except zipfile.BadZipFile as exc:
            raise ValueError("ZIP CSV input is corrupt or incomplete.") from exc


def _validate_column_map(column_map):
    if column_map is None:
        return {}
    if not isinstance(column_map, dict) or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip() for k, v in column_map.items()):
        raise ValueError("column_map must map non-empty source names to non-empty destination names.")
    if any("\x00" in name for pair in column_map.items() for name in pair):
        raise ValueError("Column mapping names must not contain NUL characters.")
    if len(set(column_map.values())) != len(column_map):
        raise ValueError("Column mapping destinations must be unique.")
    return dict(column_map)


def _source_column(name, column_map):
    return next((source for source, target in column_map.items() if target == name), name)


def _rename_input_columns(frame, column_map):
    if not column_map:
        return frame
    if set(column_map).difference(frame.columns):
        raise ValueError("A mapped source column was not found.")
    frame = frame.rename(columns=column_map)
    if not frame.columns.is_unique:
        raise ValueError("Column mapping would create duplicate output columns.")
    return frame


def _validate_expected_columns(expected_columns):
    if expected_columns is None:
        return None
    if not isinstance(expected_columns, (list, tuple)) or not 1 <= len(expected_columns) <= 10000:
        raise ValueError("expected_columns must be an ordered list or tuple of 1..10000 column names.")
    if any(not isinstance(name, str) or not name.strip() or "\x00" in name for name in expected_columns):
        raise ValueError("expected_columns must contain non-empty names without NUL characters.")
    if len(set(expected_columns)) != len(expected_columns):
        raise ValueError("expected_columns must contain unique names.")
    return list(expected_columns)


def _detect_csv_encoding(source):
    """Inspect a bounded binary prefix and restore the caller position."""
    if not all(hasattr(source, name) for name in ("read", "seek", "tell")) or (hasattr(source, "seekable") and not source.seekable()):
        raise ValueError("Encoding detection requires a seekable binary input, not a URL or text stream.")
    position = source.tell()
    prefix = bytearray()
    try:
        while len(prefix) < 4:
            chunk = source.read(4 - len(prefix))
            if not isinstance(chunk, bytes):
                raise ValueError("Encoding detection requires a seekable binary input, not a URL or text stream.")
            if len(chunk) > 4 - len(prefix):
                raise ValueError("CSV stream read exceeded the requested prefix size.")
            if not chunk:
                break
            prefix.extend(chunk)
    except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error) as exc:
        raise ValueError("CSV input is corrupt or incomplete during encoding detection.") from exc
    finally:
        try:
            source.seek(position)
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error) as exc:
            raise ValueError("CSV input is corrupt or incomplete during encoding detection.") from exc
    prefix = bytes(prefix)
    if prefix.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        raise ValueError("UTF-32 CSV input is not supported; select a supported encoding explicitly.")
    if prefix.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if prefix.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    return "utf-8"


def _read_csv_input(csv_file, delimiter=",", max_rows=None, encoding="utf-8", max_bytes=None, expected_sha256=None, skip_initial_space=False, column_map=None, quotechar=chr(34), decimal=".", strip_headers=False, compression="infer", max_columns=None, expected_columns=None, max_header_chars=None, keep_na_text=False, normalize_headers=False, na_values=None, max_record_chars=None, casefold_headers=False, input_columns=None, thousands=None, max_field_chars=None, escapechar=None, max_records=None, require_record_terminator=False, max_decoded_chars=None, expected_records=None, zip_member=None, required_columns=None, reject_blank_records=False, single_line_records=False, reject_bare_quotes=False, allowed_columns=None, min_rows=None, unique_by=None, text_columns=None, sorted_by=None, nonblank_columns=None, single_line_header=False, reject_controls=False, round_trip_floats=False, finite_columns=None, grouped_by=None, iso_dates=None, within_group_order=None, offset_timestamps=None, max_group_rows=None, **options):
    # The source context ends here and all downstream checks need a frame.
    if max_group_rows is not None:
        if grouped_by is None:
            raise ValueError("max_group_rows requires grouped_by.")
        if isinstance(max_group_rows, bool) or not isinstance(max_group_rows, int) or max_group_rows < 1:
            raise ValueError("max_group_rows must be a positive integer.")
    if offset_timestamps is not None:
        offset_timestamps = _validate_expected_columns(offset_timestamps)
    if within_group_order is not None:
        within_group_order = _validate_expected_columns(within_group_order)
        if grouped_by is None:
            raise ValueError("within_group_order requires grouped_by.")
    if iso_dates is not None:
        iso_dates = _validate_expected_columns(iso_dates)
    if grouped_by is not None:
        grouped_by = _validate_expected_columns(grouped_by)
    if finite_columns is not None:
        finite_columns = _validate_expected_columns(finite_columns)
    if not isinstance(round_trip_floats, bool):
        raise ValueError("round_trip_floats must be a boolean.")
    if round_trip_floats and ("float_precision" in options or options.get("engine") not in (None, "c")):
        raise ValueError("round_trip_floats requires the C parser and controls float_precision.")
    if not isinstance(reject_controls, bool):
        raise ValueError("reject_controls must be a boolean.")
    if not isinstance(single_line_header, bool):
        raise ValueError("single_line_header must be a boolean.")
    if nonblank_columns is not None:
        nonblank_columns = _validate_expected_columns(nonblank_columns)
    if sorted_by is not None:
        sorted_by = _validate_expected_columns(sorted_by)
    if text_columns is not None:
        text_columns = _validate_expected_columns(text_columns)
    if unique_by is not None:
        try:
            unique_by = list(_validate_expected_columns(unique_by))
        except ValueError as exc:
            raise ValueError("unique_by requires distinct nonblank column names.") from exc
    if min_rows is not None:
        if type(min_rows) is not int or min_rows < 0:
            raise ValueError("min_rows must be a nonnegative integer.")
        if type(max_rows) is int and min_rows > max_rows:
            raise ValueError("min_rows cannot exceed max_rows.")
    if allowed_columns is not None:
        try:
            allowed_columns = frozenset(_validate_expected_columns(allowed_columns))
        except ValueError as exc:
            raise ValueError("allowed_columns requires 1..10000 distinct nonblank names without NUL.") from exc
    if not isinstance(reject_bare_quotes, bool):
        raise ValueError("reject_bare_quotes must be a boolean.")
    if options.get("chunksize") is not None or options.get("iterator"):
        raise ValueError("CSV input requires eager reading. Remove chunksize and iterator=True.")
    if not isinstance(single_line_records, bool):
        raise ValueError("single_line_records must be a boolean.")
    if not isinstance(reject_blank_records, bool):
        raise ValueError("reject_blank_records must be a boolean.")
    if required_columns is not None:
        try:
            required_columns = _validate_expected_columns(required_columns)
        except ValueError as exc:
            raise ValueError("required_columns must contain 1..10000 unique nonblank names without NUL.") from exc
    if expected_records is not None and (type(expected_records) is not int or expected_records < 0):
        raise ValueError("expected_records must be an integer of at least 0.")
    if max_decoded_chars is not None and (type(max_decoded_chars) is not int or max_decoded_chars < 1):
        raise ValueError("max_decoded_chars must be an integer of at least 1.")
    if not isinstance(require_record_terminator, bool):
        raise ValueError("require_record_terminator must be a boolean.")
    if max_records is not None and (isinstance(max_records, bool) or not isinstance(max_records, int) or not 1 <= max_records <= 10000000):
        raise ValueError("max_records must be an integer from 1 to 10000000.")
    if escapechar is not None and escapechar != chr(92):
        raise ValueError("escapechar must be a backslash or None.")
    if max_field_chars is not None and (isinstance(max_field_chars, bool) or not isinstance(max_field_chars, int) or not 1 <= max_field_chars <= 16777216):
        raise ValueError("max_field_chars must be an integer from 1 to 16777216.")
    if thousands is not None and (not isinstance(thousands, str) or thousands not in (",", ".", " ", "'")):
        raise ValueError("thousands must be a comma, dot, space or apostrophe.")
    if thousands is not None and thousands == decimal:
        raise ValueError("thousands and decimal separators must differ.")
    if input_columns is not None and (not isinstance(input_columns, (list, tuple)) or not 1 <= len(input_columns) <= 10000 or any(not isinstance(name, str) or not name.strip() or "\x00" in name for name in input_columns)):
        raise ValueError("input_columns must contain 1..10000 non-empty source column names without NUL.")
    if input_columns is not None and len(set(input_columns)) != len(input_columns):
        raise ValueError("input_columns must contain unique names.")
    input_columns = list(input_columns) if input_columns is not None else None
    if input_columns is not None and any(key in options for key in ("header", "names")):
        raise ValueError("input_columns controls header and names options.")
    if input_columns is not None and "usecols" in options:
        raise ValueError("input_columns controls the pandas usecols option.")
    if not isinstance(casefold_headers, bool):
        raise ValueError("casefold_headers must be a boolean.")
    if max_record_chars is not None and (isinstance(max_record_chars, bool) or not isinstance(max_record_chars, int) or not 1 <= max_record_chars <= 16777216):
        raise ValueError("max_record_chars must be an integer from 1 to 16777216.")
    if na_values is not None and (not isinstance(na_values, (list, tuple)) or not 1 <= len(na_values) <= 100 or any(not isinstance(value, str) or not 1 <= len(value) <= 256 or "\x00" in value for value in na_values)):
        raise ValueError("na_values must contain 1..100 non-empty text tokens of at most 256 characters without NUL.")
    na_values = list(na_values) if na_values is not None else None
    if not isinstance(normalize_headers, bool):
        raise ValueError("normalize_headers must be a boolean.")
    if not isinstance(keep_na_text, bool):
        raise ValueError("keep_na_text must be a boolean.")
    if max_header_chars is not None and (isinstance(max_header_chars, bool) or not isinstance(max_header_chars, int) or not 1 <= max_header_chars <= 16777216):
        raise ValueError("max_header_chars must be an integer from 1 to 16777216.")
    expected_columns = _validate_expected_columns(expected_columns)
    if max_columns is not None and (isinstance(max_columns, bool) or not isinstance(max_columns, int) or not 1 <= max_columns <= 10000):
        raise ValueError("max_columns must be an integer from 1 to 10000.")
    if compression not in ("infer", "none", "gzip", "bz2", "xz", "zip", "detect", None):
        raise ValueError("compression must be infer, none, gzip, bz2, xz, zip or detect.")
    if not isinstance(strip_headers, bool):
        raise ValueError("strip_headers must be a boolean.")
    if (strip_headers or normalize_headers or casefold_headers) and any(key in options for key in ("header", "names")):
        raise ValueError("Header transforms control header and names options.")
    if decimal not in (".", ","):
        raise ValueError("decimal must be a dot or comma.")
    if quotechar not in (chr(34), chr(39)):
        raise ValueError("quotechar must be a single or double quote.")
    column_map = _validate_column_map(column_map)
    if column_map:
        options = dict(options)
        sources = {target: source for source, target in column_map.items()}
        for key in ("dtype", "converters"):
            if isinstance(options.get(key), dict):
                remapped = {}
                for name, value in options[key].items():
                    source_name = sources.get(name, name)
                    if source_name in remapped:
                        raise ValueError(f"Conflicting {key} entries for one mapped source column.")
                    remapped[source_name] = value
                options[key] = remapped
    if not isinstance(skip_initial_space, bool):
        raise ValueError("skip_initial_space must be a boolean.")
    if encoding not in ("utf-8", "utf-8-sig", "cp1252", "cp932", "gb18030", "latin-1", "utf-16", "utf-16-le", "utf-16-be", "detect"):
        raise ValueError("Unsupported input encoding.")
    if max_rows is not None and (isinstance(max_rows, bool) or not isinstance(max_rows, int) or not 1 <= max_rows <= 10_000_000):
        raise ValueError("max_rows must be an integer from 1 to 10000000.")
    if delimiter not in (",", ";", "\t", "|"):
        raise ValueError("Unsupported input delimiter.")
    if max_rows is not None:
        if "nrows" in options:
            raise ValueError("Do not combine nrows and max_rows.")
        options["nrows"] = max_rows + 1
    if max_bytes is not None and (isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= 64 * 1024 * 1024):
        raise ValueError("max_bytes must be an integer from 1 to 67108864.")
    if expected_sha256 is not None and (not isinstance(expected_sha256, str) or len(expected_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256)):
        raise ValueError("expected_sha256 must be a 64-character hexadecimal digest.")
    member_limit = max_bytes
    if member_limit is None and expected_sha256 is not None:
        member_limit = 64 * 1024 * 1024
    with _local_csv_source(csv_file, **({"member_limit": member_limit} if member_limit is not None else {}), **({"zip_member": zip_member} if zip_member is not None else {}), **({"compression": compression} if compression != "infer" else {})) as csv_file:
        if encoding == "detect":
            encoding = _detect_csv_encoding(csv_file)
        if expected_sha256 is not None:
            if not isinstance(expected_sha256, str) or len(expected_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256):
                raise ValueError("expected_sha256 must be a 64-character hexadecimal digest.")
            csv_file = _snapshot_csv_input(csv_file, max_bytes if max_bytes is not None else 64 * 1024 * 1024, encoding)
            actual = hashlib.sha256(csv_file.getbuffer()).hexdigest()
            if not hmac.compare_digest(actual, expected_sha256.lower()):
                raise ValueError("CSV input SHA-256 does not match the expected digest.")
        elif max_bytes is not None:
            csv_file = _snapshot_csv_input(csv_file, max_bytes, encoding)
        input_headers = _reject_duplicate_headers(csv_file, delimiter, encoding=encoding, skip_initial_space=skip_initial_space, max_rows=max_rows, quotechar=quotechar, max_columns=max_columns, expected_columns=expected_columns, max_header_chars=max_header_chars, max_record_chars=max_record_chars, max_field_chars=max_field_chars, escapechar=escapechar, max_records=max_records, require_record_terminator=require_record_terminator, max_decoded_chars=max_decoded_chars, expected_records=expected_records, required_columns=required_columns, reject_blank_records=reject_blank_records, single_line_records=single_line_records, reject_bare_quotes=reject_bare_quotes, allowed_columns=allowed_columns, single_line_header=single_line_header, reject_controls=reject_controls)
        if max_records is not None and input_headers is None:
            raise ValueError("Source record admission requires a local path or seekable stream, not a URL.")
        if max_decoded_chars is not None and input_headers is None:
            raise ValueError("max_decoded_chars requires a local file or seekable stream.")
        if expected_records is not None and input_headers is None:
            raise ValueError("expected_records requires a local file or seekable stream.")
        if require_record_terminator and input_headers is None:
            raise ValueError("Source record admission requires a local path or seekable stream, not a URL.")
        if max_field_chars is not None and input_headers is None:
            raise ValueError("Field character admission requires a local path or seekable stream, not a URL.")
        if max_record_chars is not None and input_headers is None:
            raise ValueError("Record character admission requires a local path or seekable stream, not a URL.")
        if max_header_chars is not None and input_headers is None:
            raise ValueError("Header character admission requires a local path or seekable stream, not a URL.")
        if reject_bare_quotes and input_headers is None:
            raise ValueError("Bare quote checks require a local path or seekable stream.")
        if reject_controls and input_headers is None:
            raise ValueError("Control checks require a local path or seekable stream.")
        if single_line_header and input_headers is None:
            raise ValueError("Single-line headers require a local path or seekable stream.")
        if single_line_records and input_headers is None:
            raise ValueError("Single-line record checks require a local path or seekable stream.")
        if reject_blank_records and input_headers is None:
            raise ValueError("Blank record checks require a local path or seekable stream.")
        if allowed_columns is not None and input_headers is None:
            raise ValueError("Allowed columns require a local path or seekable stream.")
        if required_columns is not None and input_headers is None:
            raise ValueError("Required columns need a local path or seekable stream.")
        if expected_columns is not None and input_headers is None:
            raise ValueError("Expected schema admission requires a local path or seekable stream, not a URL.")
        if max_columns is not None and input_headers is None:
            raise ValueError("Column admission requires a local path or seekable stream, not a URL.")
        if strip_headers:
            if input_headers is None:
                raise ValueError("Header stripping requires a local path or seekable input stream, not a URL.")
            input_headers = [name.strip() for name in input_headers]
            if len(set(input_headers)) != len(input_headers):
                raise ValueError("Stripping input headers would create duplicate column names.")
        if casefold_headers:
            if input_headers is None:
                raise ValueError("Header case folding requires a local path or seekable stream, not a URL.")
            input_headers = [name.casefold() for name in input_headers]
            if len(set(input_headers)) != len(input_headers):
                raise ValueError("Case folding input headers would create duplicate column names.")
        if normalize_headers:
            if input_headers is None:
                raise ValueError("Header normalization requires a local path or seekable stream, not a URL.")
            input_headers = [unicodedata.normalize("NFC", name) for name in input_headers]
            if len(set(input_headers)) != len(input_headers):
                raise ValueError("Normalizing input headers would create duplicate column names.")
        if input_columns is not None:
            if input_headers is None:
                raise ValueError("Column projection requires a local path or seekable stream, not a URL.")
            if set(input_columns).difference(input_headers):
                raise ValueError("A selected input column was not found after header transforms.")
        # Only known layout-preserving pandas kwargs permit safe early admission.
        # Keep late validation for all other/unknown pandas options.
        if (offset_timestamps or finite_columns or grouped_by or within_group_order or iso_dates or column_map or nonblank_columns or sorted_by or text_columns or unique_by) and input_headers is not None and set(options).issubset({"dtype", "converters", "nrows"}):
            # Keep source order while avoiding a scan of the entire
            # projection for each input header.
            selected = set(input_columns) if input_columns is not None else None
            materialized_headers = [name for name in input_headers if selected is None or name in selected]
            if set(column_map).difference(materialized_headers):
                raise ValueError("A mapped source column was not found.")
            mapped_headers = [column_map.get(name, name) for name in materialized_headers]
            if len(set(mapped_headers)) != len(mapped_headers):
                raise ValueError("Column mapping would create duplicate output columns.")
            if offset_timestamps and set(offset_timestamps).difference(mapped_headers):
                raise ValueError("Timestamp columns must be present after mapping.")
            if iso_dates and set(iso_dates).difference(mapped_headers):
                raise ValueError("iso_dates columns must be present after mapping.")
            if within_group_order and set(within_group_order).difference(mapped_headers):
                raise ValueError("within_group_order columns must be present after mapping.")
            if finite_columns and set(finite_columns).difference(mapped_headers):
                raise ValueError("Numeric columns must be present after mapping.")
            if grouped_by and set(grouped_by).difference(mapped_headers):
                raise ValueError("Grouping columns must be present after mapping.")
            if nonblank_columns and set(nonblank_columns).difference(mapped_headers):
                raise ValueError("Nonblank columns must be present after mapping.")
            if sorted_by and set(sorted_by).difference(mapped_headers):
                raise ValueError("Sort columns must be present after mapping.")
            if unique_by and set(unique_by).difference(mapped_headers):
                raise ValueError("CSV key columns must be present after mapping.")
        if text_columns:
            if set(options).difference({"dtype", "converters", "nrows"}):
                raise ValueError("Text columns require layout-preserving CSV options.")
            if input_headers is None or set(text_columns).difference(mapped_headers):
                raise ValueError("Text columns must be present after mapping.")
            targets = set(text_columns)
            sources = [name for name in materialized_headers if column_map.get(name, name) in targets]
            types = options.get("dtype") or {}
            converters = options.get("converters") or {}
            if (not isinstance(types, dict) or not isinstance(converters, dict)
                    or any(not isinstance(key, str) for key in (*types, *converters))
                    or set(sources).intersection(set(types) | set(converters))):
                raise ValueError("Text columns conflict with supplied types or converters.")
            options["dtype"] = {**types, **dict.fromkeys(sources, str)}
        try:
            frame = pd.read_csv(csv_file, **({"float_precision": "round_trip"} if round_trip_floats else {}), **({"escapechar": escapechar} if escapechar is not None else {}), **({"thousands": thousands} if thousands is not None else {}), **({"usecols": input_columns} if input_columns is not None else {}), **({"na_values": na_values} if na_values is not None else {}), **({"keep_default_na": False} if keep_na_text else {}), **({"header": 0, "names": input_headers} if strip_headers or normalize_headers or casefold_headers else {}), **({"decimal": decimal} if decimal != "." else {}), **({"quotechar": quotechar} if quotechar != chr(34) else {}), **({"skipinitialspace": True} if skip_initial_space else {}), **({"encoding": encoding} if encoding != "utf-8" else {}), **options, **({"sep": delimiter} if delimiter != "," else {}))
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error, csv.Error) as exc:
            raise ValueError("CSV input is corrupt or incomplete, or its header exceeds parser limits.") from exc
        frame = _rename_input_columns(frame, column_map)
        if nonblank_columns or unique_by or sorted_by or finite_columns or grouped_by or iso_dates or offset_timestamps:
            checked = set()

            def require_values(names, absent, blank):
                if set(names).difference(frame.columns):
                    raise ValueError(absent)
                for name in names:
                    if name in checked:
                        continue
                    column = frame[name]
                    if column.isna().any():
                        raise ValueError(blank)
                    # Numeric columns cannot contain whitespace-only strings.
                    if not pd.api.types.is_numeric_dtype(column.dtype):
                        if any(isinstance(v, str) and not v.strip() for v in column):
                            raise ValueError(blank)
                    checked.add(name)

            if offset_timestamps:
                from datetime import datetime as event_time
                from re import compile as compile_pattern
                require_values(offset_timestamps, "Timestamp columns must be present after mapping.",
                               "A required timestamp is blank.")
                pattern = compile_pattern(
                    r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
                    r"(?:\.([0-9]{1,6}))?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
                )
                for name in offset_timestamps:
                    for row, value in enumerate(frame[name], 1):
                        match = pattern.fullmatch(value) if isinstance(value, str) else None
                        try:
                            if not match:
                                raise ValueError
                            event_time.fromisoformat(match[1])
                        except ValueError as exc:
                            raise ValueError(f"Invalid offset timestamp in {name!r} at data row {row}.") from exc
            if iso_dates:
                from datetime import date as calendar_date
                require_values(iso_dates, "iso_dates columns must be present after mapping.",
                               "A required ISO date is blank.")
                for name in iso_dates:
                    for row, value in enumerate(frame[name], 1):
                        try:
                            if not isinstance(value, str) or calendar_date.fromisoformat(value).isoformat() != value:
                                raise ValueError
                        except ValueError as exc:
                            raise ValueError(f"Expected YYYY-MM-DD in {name!r} at data row {row}.") from exc
            if finite_columns:
                import math
                require_values(finite_columns, "Numeric columns must be present after mapping.",
                               "Expected finite numbers, found missing or blank values.")
                for name in finite_columns:
                    for row, value in enumerate(frame[name], 1):
                        try:
                            valid = (pd.api.types.is_scalar(value)
                                     and not pd.api.types.is_bool(value)
                                     and not pd.api.types.is_complex(value)
                                     and math.isfinite(float(value)))
                        except (TypeError, ValueError, OverflowError):
                            valid = False
                        if not valid:
                            raise ValueError(f"Expected a finite number in {name!r} at data row {row}.")
            if grouped_by:
                require_values(grouped_by, "Grouping columns must be present after mapping.",
                               "Grouping columns must contain nonblank values.")
                if within_group_order:
                    require_values(within_group_order, "within_group_order columns must be present after mapping.",
                                   "Within-group sort fields cannot be blank.")
                    order_keys = zip(*(frame[name].array for name in within_group_order))
                seen = set()
                last = None
                group_size = 0
                for row, group in enumerate(zip(*(frame[name].array for name in grouped_by)), 1):
                    if within_group_order:
                        current = next(order_keys)
                        try:
                            if group == last and current < last_order:
                                raise ValueError(f"Group out of order at data row {row}.")
                        except TypeError as exc:
                            raise ValueError(f"Incomparable group keys at data row {row}.") from exc
                        last_order = current
                    if group == last:
                        group_size += 1
                        if max_group_rows is not None and group_size > max_group_rows:
                            raise ValueError(f"CSV group exceeds its row limit at data row {row}.")
                        continue
                    group_size = 1
                    try:
                        if group in seen:
                            raise ValueError(f"Noncontiguous CSV group at data row {row}.")
                        seen.add(group)
                    except TypeError as exc:
                        raise ValueError("Grouping columns require hashable values.") from exc
                    last = group
            if nonblank_columns:
                require_values(nonblank_columns, "Nonblank columns must be present after mapping.",
                               "A required CSV field contains a missing or blank value.")
            if unique_by:
                require_values(unique_by, "CSV key columns must be present after mapping.",
                               "CSV key columns must contain nonblank values.")
                if frame.duplicated(subset=unique_by).any():
                    raise ValueError("CSV contains duplicate key combinations.")
            if sorted_by:
                require_values(sorted_by, "Sort columns must be present after mapping.",
                               "Sort columns must contain nonblank values.")
        if sorted_by:
            # Reuse the underlying arrays and retain only two key tuples.
            keys = zip(*(frame[name].array for name in sorted_by))
            previous = next(keys, None)
            for position, key in enumerate(keys, start=2):
                try:
                    reversed_pair = key < previous
                except TypeError as exc:
                    raise ValueError(f"Incomparable CSV sort values at data row {position}.") from exc
                if reversed_pair:
                    raise ValueError(f"CSV rows are out of order at data row {position}.")
                previous = key
        if min_rows is not None and len(frame) < min_rows:
            raise ValueError("CSV input falls short of the minimum row count.")
        if max_rows is not None and len(frame) > max_rows:
            raise ValueError("CSV input exceeds the configured row limit.")
        return frame


def _validate_record_width(lines, headers, max_rows, delimiter=",", skip_initial_space=False, quotechar=chr(34), max_record_chars=None, max_field_chars=None, escapechar=None, max_records=None, require_record_terminator=False, expected_records=None, reject_blank_records=False, single_line_records=False, reject_bare_quotes=False):
    # Count syntax, not field contents: csv.reader imposes a process-global
    # field-size limit that must continue to apply only to the header.
    state = "start"
    escaped = False
    fields = 1
    count = 0
    source_records = 0
    nonblank = False
    skip_lf = False
    record_chars = 0
    field_chars = 0
    def finish(terminated=False):
        nonlocal count, source_records
        if require_record_terminator and record_chars and not terminated:
            raise ValueError("CSV data records must end with a record terminator.")
        if terminated or record_chars:
            source_records += 1
            if reject_blank_records and not nonblank:
                raise ValueError(f"Blank CSV source record {source_records} is not allowed.")
        if nonblank:
            if fields != len(headers):
                raise ValueError(
                    "CSV data records must have the same number of fields as the header. "
                    f"Source record {source_records} has {fields} field(s), expected {len(headers)}."
                )
            count += 1
    for line in lines:
        for char in line:
            if skip_lf:
                skip_lf = False
                if char == "\n":
                    continue
            # After skipping the LF of a CRLF pair, even a blank line
            # starts a new record. Do not scan an unbounded excess row.
            if record_chars == 0:
                if expected_records is not None and source_records >= expected_records:
                    raise ValueError("CSV exceeds the expected record count.")
                if max_records is not None and source_records >= max_records:
                    raise ValueError("CSV input exceeds the configured source record limit.")
            if not escaped and state != "quoted" and char in "\r\n":
                finish(terminated=True)
                state, fields, nonblank = "start", 1, False
                record_chars = 0
                field_chars = 0
                skip_lf = char == "\r"
                continue
            # A whitespace-only record can still be skipped. A delimiter
            # (including a tab delimiter) always makes the row count.
            if max_rows is not None and count >= max_rows and (char == delimiter or char not in " \t"):
                raise ValueError("CSV input exceeds the configured row limit.")
            # Outside-quote terminators have already been consumed.
            if single_line_records and char in "\r\n":
                raise ValueError(f"CSV source record {source_records + 1} spans multiple lines.")
            if not escaped and state != "quoted" and char == delimiter:
                field_chars = 0
            else:
                field_chars += 1
                if max_field_chars is not None and field_chars > max_field_chars:
                    raise ValueError("CSV field exceeds the configured character limit.")
            record_chars += 1
            if max_record_chars is not None and record_chars > max_record_chars:
                raise ValueError("CSV record exceeds the configured character limit.")
            if escaped:
                escaped = False
                continue
            if escapechar is not None and char == escapechar and state != "afterquote":
                escaped = True
                nonblank = True
                if state == "start":
                    state = "unquoted"
                continue
            if reject_bare_quotes and state == "unquoted" and char == quotechar:
                raise ValueError(f"Bare quote in CSV source record {source_records + 1}, field {fields}.")
            if state == "quoted":
                if char == quotechar:
                    state = "afterquote"
                continue
            if char == delimiter or char not in " \t\r\n":
                nonblank = True
            if state == "afterquote":
                if char == quotechar:
                    state = "quoted"
                    continue
                if char != delimiter:
                    raise ValueError(f"CSV input is corrupt or incomplete at source record {source_records + 1}, field {fields}. Expected delimiter after closing quote.") from csv.Error("Expected delimiter after closing quote")
            elif state == "start":
                if skip_initial_space and char == " ":
                    continue
                if char == quotechar:
                    state = "quoted"
                    continue
            if char == delimiter:
                fields += 1
                if fields > len(headers):
                    raise ValueError(
                        "CSV data records must have the same number of fields as the header. "
                        f"Source record {source_records + 1} exceeds {len(headers)} fields."
                    )
                state = "start"
            else:
                state = "unquoted"
    if escaped:
        raise ValueError(f"CSV input is corrupt or incomplete at source record {source_records + 1}, field {fields}. Unexpected end of escaped record.") from csv.Error("Unexpected end of escaped record")
    if state == "quoted":
        raise ValueError(f"CSV input is corrupt or incomplete at source record {source_records + 1}, field {fields}. Unexpected end of quoted record.") from csv.Error("Unexpected end of quoted record")
    finish()
    if expected_records is not None and source_records != expected_records:
        raise ValueError("CSV falls short of the expected record count.")

def _admit_source_headers(headers):
    if any(not name.strip() for name in headers):
        raise ValueError("CSV column names must not be empty or whitespace-only.")
    if len(headers) != len(set(headers)):
        raise ValueError("CSV column names must be unique; duplicate headers are ambiguous.")


def _reject_duplicate_headers(csv_file, delimiter=",", encoding="utf-8", skip_initial_space=False, max_rows=None, quotechar=chr(34), max_columns=None, expected_columns=None, max_header_chars=None, max_record_chars=None, max_field_chars=None, escapechar=None, max_records=None, require_record_terminator=False, max_decoded_chars=None, expected_records=None, required_columns=None, reject_blank_records=False, single_line_records=False, reject_bare_quotes=False, allowed_columns=None, single_line_header=False, reject_controls=False):
    """Inspect original UTF-8 CSV headers without taking ownership of streams."""
    header_admitted = False
    def header_lines(source):
        # csv.reader needs physical lines even for StringIO objects whose default
        # iterator does not recognize CR-only records. Preserve quoted newlines.
        # Buffer provider reads; retain the existing character state machine so
        # CR-only records and quoted physical newlines keep identical semantics.
        decoded = 0

        def read_block(size):
            nonlocal decoded
            if max_decoded_chars is not None:
                size = min(size, max_decoded_chars - decoded + 1)
            chunk = source.read(size)
            if not isinstance(chunk, str):
                raise ValueError("CSV decoded stream must return text blocks.")
            if len(chunk) > size:
                raise ValueError("CSV decoded stream exceeded the requested block size.")
            if reject_controls:
                import re
                if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", chunk):
                    raise ValueError("CSV contains a prohibited control character.")
            decoded += len(chunk)
            if max_decoded_chars is not None and decoded > max_decoded_chars:
                raise ValueError("CSV exceeds the decoded character limit.")
            return chunk

        chunk = ""
        offset = 0
        header_chars = 0

        def read_char():
            nonlocal chunk, offset
            if offset == len(chunk):
                size = 65536
                if max_header_chars is not None:
                    size = min(size, max_header_chars - header_chars + 1)
                chunk = read_block(size)
                offset = 0
                if not chunk:
                    return ""
            char = chunk[offset]
            offset += 1
            return char

        def count_header_char():
            nonlocal header_chars
            if not header_admitted:
                header_chars += 1
                if max_header_chars is not None and header_chars > max_header_chars:
                    raise ValueError("CSV header exceeds the configured character limit.")
        pending = ""
        first = True
        started = False
        while True:
            if header_admitted:
                # Header parsing needs physical lines; body validation accepts
                # blocks and must not retain whole data lines.
                # Preserve CR lookahead without constructing a list of code points.
                block = pending + chunk[offset:]
                chunk = ""
                while True:
                    if block:
                        if "\x00" in block:
                            raise ValueError("CSV input must not contain NUL characters.")
                        yield block
                    block = read_block(65536)
                    if not block:
                        return
            # A second request from csv.reader before header admission
            # means the first logical record spans physical lines.
            if started and single_line_header:
                raise ValueError("CSV header must fit on one physical line.")
            # Keep at most one small batch of individual characters.
            parts = []
            chars = []
            while True:
                char = pending or read_char()
                pending = ""
                if not char:
                    break
                count_header_char()
                if first:
                    first = False
                    if char == "\ufeff":
                        continue
                if char == "\x00":
                    raise ValueError("CSV headers must not contain NUL characters.")
                chars.append(char)
                if len(chars) == 4096:
                    parts.append("".join(chars))
                    chars.clear()
                if char == "\r":
                    following = read_char()
                    if following == "\n":
                        count_header_char()
                        chars.append(following)
                    else:
                        pending = following
                    break
                if char == "\n":
                    break
            if chars:
                parts.append("".join(chars))
            if not parts:
                return
            line = "".join(parts)
            del parts, chars
            if not started and not line.strip(" \t\r\n") and delimiter not in line:
                continue
            started = True
            yield line

    if isinstance(csv_file, (str, os.PathLike)):
        if not Path(csv_file).is_file():
            return
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(Path(csv_file).suffix, open)
        try:
            with opener(csv_file, mode="rt", encoding=encoding, newline="") as source:
                lines = header_lines(source)
                records = csv.reader(lines, delimiter=delimiter, skipinitialspace=skip_initial_space, quotechar=quotechar, escapechar=escapechar, strict=True)
                headers = next(records, [])
                header_admitted = True
                if expected_columns is not None and headers != expected_columns:
                    raise ValueError("CSV header does not match the expected ordered source columns.")
                if max_columns is not None and len(headers) > max_columns:
                    raise ValueError("CSV input exceeds the configured column limit.")
                _admit_source_headers(headers)
                if allowed_columns is not None and not allowed_columns.issuperset(headers):
                    raise ValueError("CSV header contains a column outside the allowed source columns.")
                if required_columns is not None and set(required_columns).difference(headers):
                    raise ValueError("CSV header is missing required source columns.")
                _validate_record_width(lines, headers, max_rows, delimiter, skip_initial_space, quotechar=quotechar, max_record_chars=max_record_chars, max_field_chars=max_field_chars, escapechar=escapechar, max_records=max_records, require_record_terminator=require_record_terminator, expected_records=expected_records, reject_blank_records=reject_blank_records, single_line_records=single_line_records, reject_bare_quotes=reject_bare_quotes)
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error, csv.Error) as exc:
            raise ValueError("CSV input is corrupt or incomplete, or its header exceeds parser limits.") from exc
    else:
        if not all(hasattr(csv_file, name) for name in ("read", "seek", "tell")) or (hasattr(csv_file, "seekable") and not csv_file.seekable()):
            raise ValueError("CSV streams must be seekable for header validation.")
        position = csv_file.tell()
        wrapper = None
        try:
            probe = csv_file.read(0)
            if not isinstance(probe, (str, bytes)) or probe or csv_file.tell() != position:
                raise ValueError("CSV stream read(0) must return empty text or bytes without advancing.")
            if isinstance(probe, bytes):
                # Minimal read/seek/tell providers can still use a bounded
                # snapshot. Direct decoding needs the binary I/O protocol.
                methods = ("readable", "writable", "seekable")
                if (not all(callable(getattr(csv_file, name, None)) for name in methods)
                        or not hasattr(csv_file, "closed") or not csv_file.readable()):
                    raise ValueError("Binary CSV streams require a readable binary IO object "
                                     "or max_bytes for a bounded snapshot.")
                wrapper = io.TextIOWrapper(csv_file, encoding=encoding, newline="")
            lines = header_lines(wrapper if wrapper is not None else csv_file)
            records = csv.reader(lines, delimiter=delimiter, skipinitialspace=skip_initial_space, quotechar=quotechar, escapechar=escapechar, strict=True)
            headers = next(records, [])
            header_admitted = True
            if expected_columns is not None and headers != expected_columns:
                raise ValueError("CSV header does not match the expected ordered source columns.")
            if max_columns is not None and len(headers) > max_columns:
                raise ValueError("CSV input exceeds the configured column limit.")
            _admit_source_headers(headers)
            if allowed_columns is not None and not allowed_columns.issuperset(headers):
                raise ValueError("CSV header contains a column outside the allowed source columns.")
            if required_columns is not None and set(required_columns).difference(headers):
                raise ValueError("CSV header is missing required source columns.")
            _validate_record_width(lines, headers, max_rows, delimiter, skip_initial_space, quotechar=quotechar, max_record_chars=max_record_chars, max_field_chars=max_field_chars, escapechar=escapechar, max_records=max_records, require_record_terminator=require_record_terminator, expected_records=expected_records, reject_blank_records=reject_blank_records, single_line_records=single_line_records, reject_bare_quotes=reject_bare_quotes)
        except (gzip.BadGzipFile, EOFError, lzma.LZMAError, zlib.error, csv.Error) as exc:
            raise ValueError("CSV input is corrupt or incomplete, or its header exceeds parser limits.") from exc
        finally:
            try:
                if wrapper is not None:
                    wrapper.detach()
            finally:
                csv_file.seek(position)
    return headers


def _finite_predictions(values):
    """Do not publish invalid extrapolations even when all inputs are finite."""
    predictions = np.asarray(values, dtype=float)
    if not np.isfinite(predictions).all():
        raise ValueError("Forecast results exceed the supported numeric range.")
    return predictions


def _stable_mean(values):
    values = np.asarray(values, dtype=float)
    if not values.size or not np.isfinite(values).all():
        raise ValueError("Forecast metrics require non-empty finite values.")
    try:
        return math.fsum(float(value) for value in values) / len(values)
    except OverflowError:
        from fractions import Fraction
        return float(sum((Fraction.from_float(float(value)) for value in values), Fraction()) / len(values))


def _stable_rmse(errors):
    """Compute finite RMSE without overflowing when finite residuals are squared."""
    values = np.asarray(errors, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Forecast residuals exceed the supported numeric range.")
    scale = float(np.max(np.abs(values))) if values.size else 0.0
    if scale == 0:
        return 0.0
    return scale * float(np.sqrt(np.mean(np.square(values / scale))))


def _validate_month_index(values):
    """Require whole-number period indexes because forecasts advance by one month."""
    months = np.asarray(values, dtype=float)
    if np.any(np.abs(months) > MAX_SAFE_MONTH_INDEX):
        raise ValueError("Month indexes exceed exact floating-point integer precision.")
    if not np.equal(months, np.floor(months)).all():
        raise ValueError("Month values must be whole-number period indexes.")


def validate_history(history, minimum_rows=2):
    """Normalize every public entry point, including duplicated DataFrame indexes."""
    if not isinstance(history, pd.DataFrame) or history.columns.duplicated().any():
        raise ValueError("History must be a DataFrame with unique column names.")
    if not REQUIRED_COLUMNS.issubset(history.columns):
        raise ValueError("History must contain columns: month, sales")
    ordered = history.loc[:, ["month", "sales"]].copy()
    if ordered.apply(lambda column: column.map(lambda value: isinstance(value, (bool, np.bool_)))).any().any():
        raise ValueError("History must contain numeric values, not booleans.")
    if any(pd.api.types.is_complex_dtype(ordered[column]) for column in ordered):
        raise ValueError("History must contain real numbers, not complex values.")
    for column in ("month", "sales"):
        ordered[column] = pd.to_numeric(ordered[column], errors="coerce")
    if any(pd.api.types.is_complex_dtype(ordered[column]) for column in ordered):
        raise ValueError("History must contain real numbers, not complex values.")
    if ordered.empty or ordered.isna().any().any():
        raise ValueError("History must contain numeric month and sales values.")
    if not np.isfinite(ordered.to_numpy(dtype=float)).all():
        raise ValueError("Month and sales values must be finite numbers.")
    _validate_month_index(ordered["month"].to_numpy())
    if ordered["month"].duplicated().any():
        raise ValueError("Each month must appear only once in the sales history.")
    if len(ordered) < minimum_rows:
        raise ValueError("At least two distinct months are required for a forecast.")
    return ordered.sort_values("month").reset_index(drop=True)


def load_sales_history(csv_file, delimiter=",", max_rows=None, encoding="utf-8", max_bytes=None, expected_sha256=None, skip_initial_space=False, column_map=None, quotechar=chr(34), decimal=".", strip_headers=False, compression="infer", max_columns=None, expected_columns=None, max_header_chars=None, keep_na_text=False, normalize_headers=False, na_values=None, max_record_chars=None, casefold_headers=False, input_columns=None, thousands=None, max_field_chars=None, escapechar=None, max_records=None, require_record_terminator=False, max_decoded_chars=None, expected_records=None, zip_member=None, required_columns=None, reject_blank_records=False, single_line_records=False, reject_bare_quotes=False, allowed_columns=None, min_rows=None, unique_by=None, text_columns=None, sorted_by=None, nonblank_columns=None, single_line_header=False, reject_controls=False, round_trip_floats=False, finite_columns=None, grouped_by=None, iso_dates=None, within_group_order=None, offset_timestamps=None, max_group_rows=None):
    """Load and validate monthly sales data, returning it in month order."""
    frame = _read_csv_input(csv_file, delimiter, **({"max_group_rows": max_group_rows} if max_group_rows is not None else {}),  **({"offset_timestamps": offset_timestamps} if offset_timestamps is not None else {}),  **({"within_group_order": within_group_order} if within_group_order is not None else {}),  **({"iso_dates": iso_dates} if iso_dates is not None else {}),  **({"grouped_by": grouped_by} if grouped_by is not None else {}),  **({"finite_columns": finite_columns} if finite_columns is not None else {}),  **({"round_trip_floats": round_trip_floats} if round_trip_floats is not False else {}),  **({"reject_controls": reject_controls} if reject_controls is not False else {}),  **({"single_line_header": single_line_header} if single_line_header is not False else {}),  **({"nonblank_columns": nonblank_columns} if nonblank_columns is not None else {}),  **({"sorted_by": sorted_by} if sorted_by is not None else {}),  **({"text_columns": text_columns} if text_columns is not None else {}),  **({"unique_by": unique_by} if unique_by is not None else {}),  **({"min_rows": min_rows} if min_rows is not None else {}),  **({"allowed_columns": allowed_columns} if allowed_columns is not None else {}),  **({"reject_bare_quotes": reject_bare_quotes} if reject_bare_quotes is not False else {}),  **({"single_line_records": single_line_records} if single_line_records is not False else {}),  **({"reject_blank_records": reject_blank_records} if reject_blank_records is not False else {}),  **({"required_columns": required_columns} if required_columns is not None else {}),  **({"zip_member": zip_member} if zip_member is not None else {}),  **({"expected_records": expected_records} if expected_records is not None else {}),  **({"max_decoded_chars": max_decoded_chars} if max_decoded_chars is not None else {}),  **({"require_record_terminator": require_record_terminator} if require_record_terminator is not False else {}),  **({"max_records": max_records} if max_records is not None else {}),  **({"escapechar": escapechar} if escapechar is not None else {}),  **({"max_field_chars": max_field_chars} if max_field_chars is not None else {}),  **({"thousands": thousands} if thousands is not None else {}),  **({"input_columns": input_columns} if input_columns is not None else {}),  **({"casefold_headers": casefold_headers} if casefold_headers is not False else {}),  **({"max_record_chars": max_record_chars} if max_record_chars is not None else {}),  **({"na_values": na_values} if na_values is not None else {}),  **({"normalize_headers": normalize_headers} if normalize_headers is not False else {}),  **({"keep_na_text": keep_na_text} if keep_na_text is not False else {}),  **({"max_header_chars": max_header_chars} if max_header_chars is not None else {}),  **({"expected_columns": expected_columns} if expected_columns is not None else {}),  **({"max_columns": max_columns} if max_columns is not None else {}),  **({"compression": compression} if compression != "infer" else {}),  **({"strip_headers": strip_headers} if strip_headers is not False else {}), **({"decimal": decimal} if decimal != "." else {}), **({"quotechar": quotechar} if quotechar != chr(34) else {}), **({"column_map": column_map} if column_map is not None else {}), **({"skip_initial_space": skip_initial_space} if skip_initial_space is not False else {}), **({"expected_sha256": expected_sha256} if expected_sha256 is not None else {}), **({"max_bytes": max_bytes} if max_bytes is not None else {}), **({"encoding": encoding} if encoding != "utf-8" else {}), **({"max_rows": max_rows} if max_rows is not None else {}))
    return validate_history(frame)


def _fit_scaled_trend(model, months, sales):
    scale = float(np.max(np.abs(sales))) or 1.0
    model.fit(months, sales / scale)
    model._forecast_target_scale = scale


def _predict_scaled_trend(model, months):
    return _finite_predictions(model.predict(months) * model._forecast_target_scale)


def predict_next_sales(df, non_negative=False):
    """Fit a linear trend and predict the period after the latest observed month."""
    if not isinstance(non_negative, bool):
        raise ValueError("non_negative must be a boolean.")
    ordered = validate_history(df)
    model = LinearRegression()
    origin = float(ordered["month"].iloc[0])
    _fit_scaled_trend(model, ordered[["month"]] - origin, ordered["sales"])
    if float(ordered["month"].iloc[-1]) >= MAX_SAFE_MONTH_INDEX:
        raise ValueError("Next month exceeds exact floating-point integer precision.")
    next_month = float(ordered["month"].iloc[-1]) + 1
    value = float(_finite_predictions(_predict_scaled_trend(model, pd.DataFrame({"month": [next_month - origin]})))[0])
    return max(0.0, value) if non_negative else value


def predict_sales_horizon(history, periods=1, non_negative=False):
    """Predict one or more future monthly sales values from the fitted trend."""
    if not isinstance(non_negative, bool):
        raise ValueError("non_negative must be a boolean.")
    if not isinstance(periods, int) or isinstance(periods, bool) or periods < 1:
        raise ValueError("periods must be a positive integer.")
    if periods > MAX_FORECAST_PERIODS:
        raise ValueError(f"Forecast horizon cannot exceed {MAX_FORECAST_PERIODS} months.")
    ordered = validate_history(history)
    model = LinearRegression()
    origin = float(ordered["month"].iloc[0])
    _fit_scaled_trend(model, ordered[["month"]] - origin, ordered["sales"])
    if int(ordered["month"].iloc[-1]) + periods > MAX_SAFE_MONTH_INDEX:
        raise ValueError("Forecast horizon exceeds exact floating-point integer precision.")
    first_future_month = int(ordered["month"].iloc[-1]) + 1
    future_months = np.array([first_future_month + offset for offset in range(periods)], dtype=float)
    predictions = _finite_predictions(_predict_scaled_trend(model, pd.DataFrame({"month": future_months - origin})))
    if non_negative:
        predictions = np.maximum(predictions, 0)
    return pd.DataFrame({"month": future_months, "predicted_sales": predictions.astype(float)})


def backtest_forecast(history, max_periods=1000, non_negative=False):
    """Evaluate one-period-ahead predictions using expanding historical windows.

    At least three observations are required so that the first evaluation has
    two training periods and one held-out period. The function never trains on
    the observation it evaluates. Validate inputs here as callers may invoke
    backtesting directly without going through load_sales_history().
    """
    if not isinstance(non_negative, bool):
        raise ValueError("non_negative must be a boolean.")
    if not isinstance(max_periods, int) or isinstance(max_periods, bool) or max_periods < 1:
        raise ValueError("max_periods must be a positive integer.")
    ordered = validate_history(history, minimum_rows=1)
    if len(ordered) < 3:
        return None

    errors = []
    naive_errors = []
    naive_scale = float(np.max(np.abs(ordered["sales"]))) or 1.0
    first_split = max(2, len(ordered) - max_periods)
    for split_index in range(first_split, len(ordered)):
        training = ordered.iloc[:split_index]
        held_out = ordered.iloc[split_index]
        model = LinearRegression()
        origin = float(training["month"].iloc[0])
        _fit_scaled_trend(model, training[["month"]] - origin, training["sales"])
        prediction = float(
            _finite_predictions(_predict_scaled_trend(model, pd.DataFrame({"month": [float(held_out["month"]) - origin]})))[0]
        )
        if non_negative:
            prediction = max(0.0, prediction)
        errors.append(float(held_out["sales"]) - prediction)
        naive_errors.append(float(held_out["sales"]) / naive_scale - float(training["sales"].iloc[-1]) / naive_scale)

    absolute_errors = np.abs(np.asarray(errors, dtype=float))
    naive_mae = _stable_mean(np.abs(naive_errors)) * naive_scale
    naive_rmse = _stable_rmse(naive_errors) * naive_scale
    naive_mae = naive_mae if math.isfinite(naive_mae) else None
    naive_rmse = naive_rmse if math.isfinite(naive_rmse) else None
    skill = 100 * (1 - _stable_mean(absolute_errors) / naive_mae) if naive_mae is not None and naive_mae > 0 else None
    skill = skill if skill is not None and math.isfinite(skill) else None
    return {
        "backtest_periods": len(errors),
        "backtest_available_periods": len(ordered) - 2,
        "backtest_start_month": float(ordered["month"].iloc[first_split]),
        "backtest_mae": _stable_mean(absolute_errors),
        "backtest_naive_mae": naive_mae,
        "backtest_naive_rmse": naive_rmse,
        "backtest_mae_skill_percent": skill,
        "backtest_rmse": _stable_rmse(errors),
    }


def summarize_forecast(history, predicted_sales, backtest_periods=1000, non_negative=False):
    """Return transparent context and out-of-sample backtest metrics when possible."""
    if not isinstance(non_negative, bool):
        raise ValueError("non_negative must be a boolean.")
    history = validate_history(history)
    predicted_sales = float(_finite_predictions([predicted_sales])[0])
    if non_negative:
        predicted_sales = max(0.0, predicted_sales)
    latest_month = int(history["month"].max())
    if latest_month >= MAX_SAFE_MONTH_INDEX:
        raise ValueError("Next month exceeds exact floating-point integer precision.")
    latest_sales = float(history.loc[history["month"].idxmax(), "sales"])

    # These are in-sample fit diagnostics, not a guarantee of future forecast accuracy.
    fit_model = LinearRegression()
    centered_months = history[["month"]] - float(history["month"].min())
    _fit_scaled_trend(fit_model, centered_months, history["sales"])
    slope = float(fit_model.coef_[0]) * fit_model._forecast_target_scale
    if not math.isfinite(slope):
        raise ValueError("Fitted monthly sales slope exceeds the supported numeric range.")
    residuals = history["sales"].to_numpy(dtype=float) - _predict_scaled_trend(fit_model, centered_months)
    fit_mae = _stable_mean(np.abs(residuals))
    fit_rmse = _stable_rmse(residuals)

    if predicted_sales > latest_sales:
        trend = "increasing"
    elif predicted_sales < latest_sales:
        trend = "decreasing"
    else:
        trend = "stable"
    period_span = int(history["month"].max()) - int(history["month"].min()) + 1
    summary = {
        "next_month": latest_month + 1,
        "history_period_span": period_span,
        "missing_history_periods": period_span - len(history),
        "historical_average": _stable_mean(history["sales"].to_numpy(dtype=float)),
        "predicted_sales": float(predicted_sales),
        "trend": trend,
        "monthly_trend_slope": slope,
        "historical_fit_mae": fit_mae,
        "historical_fit_rmse": fit_rmse,
    }
    if non_negative:
        summary["forecast_policy"] = "non_negative"
    backtest = backtest_forecast(history, **({"non_negative": True} if non_negative else {}), **({"max_periods": backtest_periods} if backtest_periods != 1000 else {}))
    if backtest is not None:
        summary.update(backtest)
    return summary


def select_history_window(history, lookback_periods=None):
    history = validate_history(history)
    available = len(history)
    if lookback_periods is not None:
        if not isinstance(lookback_periods, int) or isinstance(lookback_periods, bool) or lookback_periods < 2:
            raise ValueError("lookback_periods must be an integer of at least two.")
        history = history.tail(min(lookback_periods, available)).reset_index(drop=True)
    return history, available


def forecast_sales(csv_file, horizon=1, delimiter=",", lookback_periods=None, backtest_periods=1000, max_rows=None, non_negative=False, encoding="utf-8", max_bytes=None, expected_sha256=None, skip_initial_space=False, column_map=None, quotechar=chr(34), decimal=".", strip_headers=False, compression="infer", max_columns=None, expected_columns=None, max_header_chars=None, keep_na_text=False, normalize_headers=False, na_values=None, max_record_chars=None, casefold_headers=False, input_columns=None, thousands=None, max_field_chars=None, escapechar=None, max_records=None, require_record_terminator=False, max_decoded_chars=None, expected_records=None, zip_member=None, required_columns=None, reject_blank_records=False, single_line_records=False, reject_bare_quotes=False, allowed_columns=None, min_rows=None, unique_by=None, text_columns=None, sorted_by=None, nonblank_columns=None, single_line_header=False, reject_controls=False, round_trip_floats=False, finite_columns=None, grouped_by=None, iso_dates=None, within_group_order=None, offset_timestamps=None, max_group_rows=None):
    if not isinstance(non_negative, bool):
        raise ValueError("non_negative must be a boolean.")
    try:
        history = load_sales_history(csv_file, **({"max_group_rows": max_group_rows} if max_group_rows is not None else {}),  **({"offset_timestamps": offset_timestamps} if offset_timestamps is not None else {}),  **({"within_group_order": within_group_order} if within_group_order is not None else {}),  **({"iso_dates": iso_dates} if iso_dates is not None else {}),  **({"grouped_by": grouped_by} if grouped_by is not None else {}),  **({"finite_columns": finite_columns} if finite_columns is not None else {}),  **({"round_trip_floats": round_trip_floats} if round_trip_floats is not False else {}),  **({"reject_controls": reject_controls} if reject_controls is not False else {}),  **({"single_line_header": single_line_header} if single_line_header is not False else {}),  **({"nonblank_columns": nonblank_columns} if nonblank_columns is not None else {}),  **({"sorted_by": sorted_by} if sorted_by is not None else {}),  **({"text_columns": text_columns} if text_columns is not None else {}),  **({"unique_by": unique_by} if unique_by is not None else {}),  **({"min_rows": min_rows} if min_rows is not None else {}),  **({"allowed_columns": allowed_columns} if allowed_columns is not None else {}),  **({"reject_bare_quotes": reject_bare_quotes} if reject_bare_quotes is not False else {}),  **({"single_line_records": single_line_records} if single_line_records is not False else {}),  **({"reject_blank_records": reject_blank_records} if reject_blank_records is not False else {}),  **({"required_columns": required_columns} if required_columns is not None else {}),  **({"zip_member": zip_member} if zip_member is not None else {}),  **({"expected_records": expected_records} if expected_records is not None else {}),  **({"max_decoded_chars": max_decoded_chars} if max_decoded_chars is not None else {}),  **({"require_record_terminator": require_record_terminator} if require_record_terminator is not False else {}),  **({"max_records": max_records} if max_records is not None else {}),  **({"escapechar": escapechar} if escapechar is not None else {}),  **({"max_field_chars": max_field_chars} if max_field_chars is not None else {}),  **({"thousands": thousands} if thousands is not None else {}),  **({"input_columns": input_columns} if input_columns is not None else {}),  **({"casefold_headers": casefold_headers} if casefold_headers is not False else {}),  **({"max_record_chars": max_record_chars} if max_record_chars is not None else {}),  **({"na_values": na_values} if na_values is not None else {}),  **({"normalize_headers": normalize_headers} if normalize_headers is not False else {}),  **({"keep_na_text": keep_na_text} if keep_na_text is not False else {}),  **({"max_header_chars": max_header_chars} if max_header_chars is not None else {}),  **({"expected_columns": expected_columns} if expected_columns is not None else {}),  **({"max_columns": max_columns} if max_columns is not None else {}),  **({"compression": compression} if compression != "infer" else {}),  **({"strip_headers": strip_headers} if strip_headers is not False else {}), **({"decimal": decimal} if decimal != "." else {}), **({"quotechar": quotechar} if quotechar != chr(34) else {}), **({"column_map": column_map} if column_map is not None else {}), **({"skip_initial_space": skip_initial_space} if skip_initial_space is not False else {}), **({"expected_sha256": expected_sha256} if expected_sha256 is not None else {}), **({"max_bytes": max_bytes} if max_bytes is not None else {}), **({"encoding": encoding} if encoding != "utf-8" else {}), **({"max_rows": max_rows} if max_rows is not None else {}), **({"delimiter": delimiter} if delimiter != "," else {}))
        history, available = select_history_window(history, lookback_periods)
        forecast = predict_sales_horizon(history, periods=horizon, **({"non_negative": True} if non_negative else {}))
        predicted_sales = float(forecast["predicted_sales"].iloc[0])
        print("\n📈 Sales Forecasting AI")
        print("-----------------------")
        print("Training model using historical data...")
        if len(history) < available:
            print(f"Using latest {len(history)} of {available} observed history periods.")
        summary = summarize_forecast(history, predicted_sales, **({"non_negative": True} if non_negative else {}), **({"backtest_periods": backtest_periods} if backtest_periods != 1000 else {}))
        print(f"Predicted sales for next period: ₹{predicted_sales:.2f}")
        print(f"Historical average: ₹{summary['historical_average']:.2f}")
        print(f"Trend: {summary['trend']}")
        print(f"Historical fit MAE (in-sample): ₹{summary['historical_fit_mae']:.2f}")
        print(f"Historical fit RMSE (in-sample): ₹{summary['historical_fit_rmse']:.2f}")
        if "backtest_mae" in summary:
            if summary["backtest_periods"] < summary["backtest_available_periods"]:
                print(f"Backtest covers the latest {summary['backtest_periods']} of {summary['backtest_available_periods']} eligible periods.")
            print(
                f"Rolling backtest MAE ({summary['backtest_periods']} periods): "
                f"₹{summary['backtest_mae']:.2f}"
            )
            print(f"Rolling backtest RMSE: ₹{summary['backtest_rmse']:.2f}\n")
            if summary["backtest_naive_mae"] is not None:
                print(f"Last-observation baseline backtest MAE: ₹{summary['backtest_naive_mae']:.2f}")
        else:
            print("Rolling backtest: unavailable (requires at least 3 observed periods)\n")
        if horizon > 1:
            print("Extended forecast:")
            for row in forecast.itertuples(index=False):
                print(f"Month {row.month:g}: ₹{row.predicted_sales:.2f}")
        return predicted_sales
    except (OSError, pd.errors.ParserError, ValueError) as exc:
        print(f"❌ Error: {exc}")
        return None


def export_forecast_csv(frame, output_path, source_path):
    output_path = Path(output_path).expanduser().resolve()
    source_path = Path(source_path).expanduser().resolve()
    if output_path == source_path or (output_path.exists() and output_path.samefile(source_path)):
        raise ValueError("Forecast export must differ from the source history")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output_path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            frame.to_csv(handle, index=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Forecast monthly sales from a CSV history.")
    parser.add_argument("csv_file", help="CSV containing month and sales columns")
    parser.add_argument("--horizon", type=int, default=1, help="Number of future months to forecast")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable forecast and diagnostic summary")
    parser.add_argument("--output", help="Atomically export every forecast period to a CSV different from the input")
    parser.add_argument("--delimiter", choices=(",", ";", "tab", "|"), default=",", help="Input CSV delimiter; exports remain comma-separated")
    parser.add_argument("--lookback-periods", type=int, help="Fit and diagnose only the latest N observed periods")
    parser.add_argument("--backtest-periods", type=int, default=1000, help="Maximum recent held-out periods evaluated by rolling backtesting")
    parser.add_argument("--max-input-rows", type=int, help="Reject CSV files exceeding this raw row budget (1..10000000)")
    parser.add_argument("--non-negative", action="store_true", help="Clamp future and held-out trend predictions to zero")
    parser.add_argument("--encoding", choices=("utf-8", "utf-8-sig", "cp1252", "cp932", "gb18030", "latin-1", "utf-16", "utf-16-le", "utf-16-be", "detect"), default="utf-8", help="Input CSV text encoding; output encoding remains UTF-8")
    parser.add_argument("--max-input-bytes", type=int, help="Snapshot and bound each decompressed CSV input (1..67108864 bytes)")
    parser.add_argument("--expect-input-sha256", help="Require the main CSV input to match this SHA-256 of decompressed bytes")
    parser.add_argument("--skip-initial-space", action="store_true", help="Ignore spaces after delimiters consistently in headers and data")
    parser.add_argument("--rename-column", action="append", default=[], metavar="SOURCE=TARGET", help="Map supplier column names to canonical names; repeatable")
    parser.add_argument("--quotechar", choices=(chr(34),chr(39)), default=chr(34), help="Input CSV quoting character; output dialect is unchanged")
    parser.add_argument("--decimal", choices=(".",","), default=".", help="Numeric decimal mark used by the input CSV")
    parser.add_argument("--strip-headers", action="store_true", help="Trim supplier column names before mapping and parsing; reject resulting collisions")
    parser.add_argument("--input-compression", choices=("infer","none","gzip","bz2","xz","zip","detect"), default="infer", help="Override local CSV compression when filenames lack or misstate their suffix")
    parser.add_argument("--max-input-columns", type=int, help="Reject raw source headers exceeding this column count (1..10000)")
    parser.add_argument("--expect-column", action="append", help="Require exact raw source headers in this order; repeat for each column")
    parser.add_argument("--max-header-chars", type=int, help="Bound decoded raw header plus leading blank prefix characters (1..16777216)")
    parser.add_argument("--keep-na-text", action="store_true", help="Preserve literal NA/N/A/NULL supplier text instead of pandas default missing-token conversion")
    parser.add_argument("--normalize-headers", action="store_true", help="Normalize decoded input column names to Unicode NFC before aliases; reject collisions")
    parser.add_argument("--na-value", action="append", help="Treat a supplier token as missing using pandas NA matching; repeat up to 100 times, 1..256 characters each")
    parser.add_argument("--max-record-chars", type=int, help="Bound each decoded raw data record, excluding record terminators (1..16777216)")
    parser.add_argument("--casefold-headers", action="store_true", help="Apply Unicode case folding to supplier column names before NFC/aliases; reject collisions")
    parser.add_argument("--input-column", action="append", help="Parse only selected source columns after header transforms and before aliases; repeatable")
    parser.add_argument("--thousands", choices=[",", ".", " ", "\'"], help="Grouping separator for numeric source fields; must differ from --decimal")
    parser.add_argument("--max-field-chars", type=int, help="Bound raw decoded data-field characters, including quote syntax (1..16777216)")
    parser.add_argument("--escapechar", choices=[chr(92)], help="Interpret backslash escapes consistently in source headers and data")
    parser.add_argument("--max-source-records", type=int, help="Bound all logical body records including blank records (1..10000000)")
    parser.add_argument("--require-record-terminator", action="store_true", help="Require each nonempty raw data record to end with CR/LF/CRLF")
    parser.add_argument("--max-decoded-chars", type=int, help="Limit decoded characters including the header, leading whitespace and line endings")
    parser.add_argument("--expected-records", type=int, help="Require exactly this many source body records including blanks")
    parser.add_argument("--zip-member", help="Exact member name within a local ZIP archive")
    parser.add_argument("--require-column", dest="required_columns", action="append", help="Require a raw source header (repeatable, any order)")
    parser.add_argument("--reject-blank-records", action="store_true", help="Reject blank data records before parsing")
    parser.add_argument("--single-line-records", action="store_true", help="Reject line breaks within CSV body records")
    parser.add_argument("--reject-bare-quotes", action="store_true", help="Reject unescaped quotes within unquoted data fields")
    parser.add_argument("--allow-column", dest="allowed_columns", action="append", help="Permit a raw source column (repeatable, any subset)")
    parser.add_argument("--min-rows", type=int, help="Require this many loaded data rows before filtering")
    parser.add_argument("--unique-by", action="append", help="Require a unique key after mapping (repeat for composite keys)")
    parser.add_argument("--text-column", dest="text_columns", action="append", help="Read a mapped column as text (repeatable)")
    parser.add_argument("--sorted-by", dest="sorted_by", action="append", help="Require ascending order by mapped columns (repeat in priority order)")
    parser.add_argument("--nonblank-column", dest="nonblank_columns", action="append", help="Require values in a mapped column (repeatable)")
    parser.add_argument("--single-line-header", action="store_true", help="Reject quoted or escaped newlines in CSV headers")
    parser.add_argument("--reject-controls", action="store_true", help="Reject control characters except tab and line endings")
    parser.add_argument("--round-trip-floats", dest="round_trip_floats", action="store_true", help="preserve binary64 round trips on high-precision CSV input")
    parser.add_argument("--finite-column", dest="finite_columns", action="append", help="validate mapped CSV measurements for finite numeric values")
    parser.add_argument("--grouped-by", dest="grouped_by", action="append", help="detect fragmented batches with composite CSV grouping keys")
    parser.add_argument("--iso-date", dest="iso_dates", action="append", help="validate mapped calendar dates without coercing source fields")
    parser.add_argument("--within-group-order", dest="within_group_order", action="append", help="check ordering independently inside each contiguous batch")
    parser.add_argument("--offset-timestamp", dest="offset_timestamps", action="append", help="validate offset-aware timestamps in mapped event columns")
    parser.add_argument("--max-group-rows", dest="max_group_rows", type=int, help="bound the size of individual contiguous CSV batches")
    args = parser.parse_args(argv)
    if args.max_field_chars is not None and not 1 <= args.max_field_chars <= 16777216:
        parser.error("--max-field-chars must be from 1 to 16777216")
    if args.max_record_chars is not None and not 1 <= args.max_record_chars <= 16777216:
        parser.error("--max-record-chars must be from 1 to 16777216")
    if args.max_header_chars is not None and not 1 <= args.max_header_chars <= 16777216:
        parser.error("--max-header-chars must be from 1 to 16777216")
    if args.max_input_columns is not None and not 1 <= args.max_input_columns <= 10000:
        parser.error("--max-input-columns must be from 1 to 10000")
    args.column_map = {}
    for specification in args.rename_column:
        source, separator, target = specification.partition("=")
        if not separator or not source.strip() or not target.strip() or source in args.column_map:
            parser.error("--rename-column requires unique SOURCE=TARGET mappings")
        args.column_map[source] = target
    if args.max_input_bytes is not None and not 1 <= args.max_input_bytes <= 64 * 1024 * 1024:
        parser.error("--max-input-bytes must be from 1 to 67108864")
    if args.max_input_rows is not None and not 1 <= args.max_input_rows <= 10_000_000:
        parser.error("--max-input-rows must be from 1 to 10000000")
    if args.backtest_periods < 1:
        parser.error("--backtest-periods must be positive")
    delimiter = "\t" if args.delimiter == "tab" else args.delimiter
    if args.json or args.output:
        import json
        try:
            history = load_sales_history(args.csv_file, **({"max_group_rows": args.max_group_rows} if args.max_group_rows is not None else {}),  **({"offset_timestamps": args.offset_timestamps} if args.offset_timestamps is not None else {}),  **({"within_group_order": args.within_group_order} if args.within_group_order is not None else {}),  **({"iso_dates": args.iso_dates} if args.iso_dates is not None else {}),  **({"grouped_by": args.grouped_by} if args.grouped_by is not None else {}),  **({"finite_columns": args.finite_columns} if args.finite_columns is not None else {}),  **({"round_trip_floats": args.round_trip_floats} if args.round_trip_floats is not False else {}),  **({"reject_controls": args.reject_controls} if args.reject_controls else {}),  **({"single_line_header": args.single_line_header} if args.single_line_header else {}),  **({"nonblank_columns": args.nonblank_columns} if args.nonblank_columns is not None else {}),  **({"sorted_by": args.sorted_by} if args.sorted_by is not None else {}),  **({"text_columns": args.text_columns} if args.text_columns is not None else {}),  **({"unique_by": args.unique_by} if args.unique_by is not None else {}),  **({"min_rows": args.min_rows} if args.min_rows is not None else {}),  **({"allowed_columns": args.allowed_columns} if args.allowed_columns is not None else {}),  **({"reject_bare_quotes": args.reject_bare_quotes} if args.reject_bare_quotes else {}),  **({"single_line_records": args.single_line_records} if args.single_line_records else {}),  **({"reject_blank_records": args.reject_blank_records} if args.reject_blank_records else {}),  **({"required_columns": args.required_columns} if args.required_columns is not None else {}),  **({"zip_member": args.zip_member} if args.zip_member is not None else {}),  **({"expected_records": args.expected_records} if args.expected_records is not None else {}),  **({"max_decoded_chars": args.max_decoded_chars} if args.max_decoded_chars is not None else {}),  **({"require_record_terminator": args.require_record_terminator} if args.require_record_terminator else {}),  **({"max_records": args.max_source_records} if args.max_source_records is not None else {}),  **({"escapechar": args.escapechar} if args.escapechar is not None else {}),  **({"max_field_chars": args.max_field_chars} if args.max_field_chars is not None else {}),  **({"thousands": args.thousands} if args.thousands is not None else {}),  **({"input_columns": args.input_column} if args.input_column is not None else {}),  **({"casefold_headers": args.casefold_headers} if args.casefold_headers else {}),  **({"max_record_chars": args.max_record_chars} if args.max_record_chars is not None else {}),  **({"na_values": args.na_value} if args.na_value is not None else {}),  **({"normalize_headers": args.normalize_headers} if args.normalize_headers else {}),  **({"keep_na_text": args.keep_na_text} if args.keep_na_text else {}),  **({"max_header_chars": args.max_header_chars} if args.max_header_chars is not None else {}),  **({"expected_columns": args.expect_column} if args.expect_column is not None else {}),  **({"max_columns": args.max_input_columns} if args.max_input_columns is not None else {}),  **({"compression": args.input_compression} if args.input_compression != "infer" else {}),  **({"strip_headers": True} if args.strip_headers else {}), **({"decimal": args.decimal} if args.decimal != "." else {}), **({"quotechar": args.quotechar} if args.quotechar != chr(34) else {}), **({"column_map": args.column_map} if args.column_map else {}), **({"skip_initial_space": True} if args.skip_initial_space else {}), **({"expected_sha256": args.expect_input_sha256} if args.expect_input_sha256 is not None else {}), **({"max_bytes": args.max_input_bytes} if args.max_input_bytes is not None else {}), **({"encoding": args.encoding} if args.encoding != "utf-8" else {}), **({"max_rows": args.max_input_rows} if args.max_input_rows is not None else {}), **({"delimiter": delimiter} if delimiter != "," else {}))
            history, available = select_history_window(history, args.lookback_periods)
            result = predict_sales_horizon(history, args.horizon, **({"non_negative": True} if args.non_negative else {}))
            payload = {"forecast": result.to_dict(orient="records"), "summary": summarize_forecast(history, result["predicted_sales"].iloc[0], **({"non_negative": True} if args.non_negative else {}), **({"backtest_periods": args.backtest_periods} if args.backtest_periods != 1000 else {}))}
            payload["summary"]["training_periods"] = len(history)
            payload["summary"]["available_history_periods"] = available
            if args.output:
                export_forecast_csv(result, args.output, args.csv_file)
            if args.json:
                print(json.dumps(payload, allow_nan=False))
            else:
                print(result.to_string(index=False))
            return 0
        except (OSError, pd.errors.ParserError, ValueError) as exc:
            parser.exit(1, f"Error: {exc}\n")
    return 0 if forecast_sales(args.csv_file, **({"max_group_rows": args.max_group_rows} if args.max_group_rows is not None else {}),  **({"offset_timestamps": args.offset_timestamps} if args.offset_timestamps is not None else {}),  **({"within_group_order": args.within_group_order} if args.within_group_order is not None else {}),  **({"iso_dates": args.iso_dates} if args.iso_dates is not None else {}),  **({"grouped_by": args.grouped_by} if args.grouped_by is not None else {}),  **({"finite_columns": args.finite_columns} if args.finite_columns is not None else {}),  **({"round_trip_floats": args.round_trip_floats} if args.round_trip_floats is not False else {}),  **({"reject_controls": args.reject_controls} if args.reject_controls else {}),  **({"single_line_header": args.single_line_header} if args.single_line_header else {}),  **({"nonblank_columns": args.nonblank_columns} if args.nonblank_columns is not None else {}),  **({"sorted_by": args.sorted_by} if args.sorted_by is not None else {}),  **({"text_columns": args.text_columns} if args.text_columns is not None else {}),  **({"unique_by": args.unique_by} if args.unique_by is not None else {}),  **({"min_rows": args.min_rows} if args.min_rows is not None else {}),  **({"allowed_columns": args.allowed_columns} if args.allowed_columns is not None else {}),  **({"reject_bare_quotes": args.reject_bare_quotes} if args.reject_bare_quotes else {}),  **({"single_line_records": args.single_line_records} if args.single_line_records else {}),  **({"reject_blank_records": args.reject_blank_records} if args.reject_blank_records else {}),  **({"required_columns": args.required_columns} if args.required_columns is not None else {}),  **({"zip_member": args.zip_member} if args.zip_member is not None else {}),  **({"expected_records": args.expected_records} if args.expected_records is not None else {}),  **({"max_decoded_chars": args.max_decoded_chars} if args.max_decoded_chars is not None else {}),  **({"require_record_terminator": args.require_record_terminator} if args.require_record_terminator else {}),  **({"max_records": args.max_source_records} if args.max_source_records is not None else {}),  **({"escapechar": args.escapechar} if args.escapechar is not None else {}),  **({"max_field_chars": args.max_field_chars} if args.max_field_chars is not None else {}),  **({"thousands": args.thousands} if args.thousands is not None else {}),  **({"input_columns": args.input_column} if args.input_column is not None else {}),  **({"casefold_headers": args.casefold_headers} if args.casefold_headers else {}),  **({"max_record_chars": args.max_record_chars} if args.max_record_chars is not None else {}),  **({"na_values": args.na_value} if args.na_value is not None else {}),  **({"normalize_headers": args.normalize_headers} if args.normalize_headers else {}),  **({"keep_na_text": args.keep_na_text} if args.keep_na_text else {}),  **({"max_header_chars": args.max_header_chars} if args.max_header_chars is not None else {}),  **({"expected_columns": args.expect_column} if args.expect_column is not None else {}),  **({"max_columns": args.max_input_columns} if args.max_input_columns is not None else {}),  **({"compression": args.input_compression} if args.input_compression != "infer" else {}),  **({"strip_headers": True} if args.strip_headers else {}), **({"decimal": args.decimal} if args.decimal != "." else {}), **({"quotechar": args.quotechar} if args.quotechar != chr(34) else {}), **({"column_map": args.column_map} if args.column_map else {}), **({"skip_initial_space": True} if args.skip_initial_space else {}), **({"expected_sha256": args.expect_input_sha256} if args.expect_input_sha256 is not None else {}), **({"max_bytes": args.max_input_bytes} if args.max_input_bytes is not None else {}), **({"encoding": args.encoding} if args.encoding != "utf-8" else {}), horizon=args.horizon, **({"non_negative": True} if args.non_negative else {}), **({"max_rows": args.max_input_rows} if args.max_input_rows is not None else {}), **({"delimiter": delimiter} if delimiter != "," else {}), **({"lookback_periods": args.lookback_periods} if args.lookback_periods is not None else {}), **({"backtest_periods": args.backtest_periods} if args.backtest_periods != 1000 else {})) is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
