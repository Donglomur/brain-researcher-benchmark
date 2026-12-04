"""Bounded EDF schema checks and fixed per-epoch features. No labels for features."""
from datetime import datetime
import re
import numpy as np
from scipy.signal import welch

CHANNELS = ("EEG Fpz-Cz", "EEG Pz-Oz", "EOG horizontal")
BANDS = ((.5, 4.5), (4.5, 8.5), (8.5, 11.5), (11.5, 15.5), (15.5, 30.))


def parse_edf_header(blob, total_file_bytes=None):
    """Strict subset of EDF/EDF+ header; unknown count/length is not accepted."""
    if len(blob) < 256:
        raise ValueError("truncated fixed header")
    def txt(a, b):
        value = blob[a:b]
        if any(c < 32 or c > 126 for c in value):
            raise ValueError("nonprintable header")
        return value.decode("ascii").strip()
    if txt(0, 8) != "0":
        raise ValueError("not supported EDF version")
    ns, size, records = int(txt(252, 256)), int(txt(184, 192)), int(txt(236, 244))
    duration = float(txt(244, 252))
    if not 1 <= ns <= 64 or size != 256 * (ns + 1) or len(blob) != size or records < 1:
        raise ValueError("header size or count")
    date, clock = txt(168, 176), txt(176, 184)
    day, month, year = map(int, date.split("."))
    year += 1900 if year >= 85 else 2000
    hour, minute, second = map(int, clock.split("."))
    start = datetime(year, month, day, hour, minute, second)
    widths = (16, 80, 8, 8, 8, 8, 8, 80, 8, 32)
    names = ("labels", "transducer", "units", "physical_min", "physical_max", "digital_min", "digital_max", "prefilter", "samples_per_record", "signal_reserved")
    out = {"n_signals": ns, "header_bytes": size, "records": records, "record_seconds": duration,
           "start_datetime": start.isoformat(), "record_start_seconds": hour * 3600 + minute * 60 + second,
           "reserved": txt(192, 236)}
    pos = 256
    for name, width in zip(names, widths):
        out[name] = [txt(pos + i * width, pos + (i + 1) * width) for i in range(ns)]
        pos += ns * width
    if len(set(out["labels"])) != ns:
        raise ValueError("duplicate channel")
    for k in ("samples_per_record", "digital_min", "digital_max"):
        out[k] = [int(x) for x in out[k]]
    for k in ("physical_min", "physical_max"):
        out[k] = [float(x) for x in out[k]]
    if not np.isfinite([duration] + out["physical_min"] + out["physical_max"]).all() or duration < 0:
        raise ValueError("invalid numeric header")
    if any(n < 1 for n in out["samples_per_record"]):
        raise ValueError("invalid sample count")
    if duration == 0 and out["labels"] != ["EDF Annotations"]:
        raise ValueError("zero-duration ordinary signal")
    for lo, hi in zip(out["digital_min"], out["digital_max"]):
        if lo < -32768 or hi > 32767 or lo >= hi:
            raise ValueError("digital range")
    if any(lo >= hi for lo, hi in zip(out["physical_min"], out["physical_max"])):
        raise ValueError("physical range")
    out["expected_file_bytes"] = size + 2 * records * sum(out["samples_per_record"])
    if total_file_bytes is not None and total_file_bytes != out["expected_file_bytes"]:
        raise ValueError("file length mismatch")
    return out


def require_psg_schema(header):
    if header["reserved"].startswith("EDF+D") or header["record_seconds"] <= 0:
        raise ValueError("continuous PSG required")
    indexes = []
    for name in CHANNELS:
        if name not in header["labels"]:
            raise ValueError("missing required channel")
        j = header["labels"].index(name)
        if header["samples_per_record"][j] / header["record_seconds"] != 100:
            raise ValueError("100Hz required")
        if header["units"][j] != "uV":
            raise ValueError("expected source microvolt unit")
        indexes.append(j)
    return indexes


def raw_channel_counts(path, header, channel_index):
    """Independent int16 EDF record deinterleaving; no interpolation."""
    if not 0 <= channel_index < header["n_signals"]:
        raise ValueError("invalid channel")
    counts = header["samples_per_record"]
    raw = np.memmap(path, mode="r", dtype="<i2", offset=header["header_bytes"],
                    shape=(header["records"], sum(counts)))
    left = sum(counts[:channel_index])
    return np.asarray(raw[:, left:left + counts[channel_index]]).reshape(-1).copy()


def parse_tal_record(payload):
    """Independent EDF+ TAL parser for one annotation record; returns events and clock onsets."""
    events, clocks = [], []
    for block in payload.split(b"\x00"):
        if not block:
            continue
        if not block.endswith(b"\x14"):
            raise ValueError("unterminated TAL")
        fields = block[:-1].split(b"\x14")
        timing = fields[0].split(b"\x15")
        if len(timing) > 2 or not re.fullmatch(rb"[+-]\d+(?:\.\d+)?", timing[0]):
            raise ValueError("invalid onset")
        onset = float(timing[0])
        duration = None
        if len(timing) == 2:
            if not re.fullmatch(rb"\d+(?:\.\d+)?", timing[1]):
                raise ValueError("invalid duration")
            duration = float(timing[1])
        annotations = [x.decode("utf-8") for x in fields[1:] if x]
        if not annotations:
            clocks.append(onset)
        for text in annotations:
            if duration is None or duration <= 0:
                raise ValueError("stage duration required")
            events.append((onset, duration, text))
    return events, clocks


def signal_features(epochs_volts):
    """[epoch,channel,3000] -> [epoch,channel,6]; five mean-relative bands + log variance.

    PSD .5--30Hz inclusive normalization; band upper edges exclusive. Constant
    signals have all-zero relative features and log(1e-24) variance. No fitted
    statistics, true sleep crop, past stages, neighboring epochs or metadata.
    """
    x = np.asarray(epochs_volts, dtype=np.float64)
    if x.ndim != 3 or x.shape[-1] != 3000 or not x.shape[0] or not x.shape[1] or not np.isfinite(x).all():
        raise ValueError("finite full 30-second epochs required")
    f, psd = welch(x, fs=100., window="hann", nperseg=400, noverlap=200, nfft=400,
                   detrend="constant", return_onesided=True, scaling="density", axis=-1, average="mean")
    keep = (f >= .5) & (f <= 30)
    f, psd = f[keep], psd[..., keep]
    total = psd.sum(axis=-1, keepdims=True)
    relative = np.divide(psd, total, out=np.zeros_like(psd), where=total > 0)
    columns = [relative[..., (f >= lo) & (f < hi)].mean(axis=-1) for lo, hi in BANDS]
    columns.append(np.log(np.maximum(np.var(x, axis=-1), 1e-24)))
    features = np.stack(columns, axis=-1)
    if not np.isfinite(features).all():
        raise ValueError("nonfinite feature")
    return features


def clock_features(epoch_start_seconds, record_start_seconds):
    starts = np.asarray(epoch_start_seconds, dtype=float)
    if starts.ndim != 1 or not len(starts) or not np.isfinite(starts).all() or np.any(starts < 0) or np.any(np.diff(starts) != 30):
        raise ValueError("full chronological epoch clock required")
    if not np.isfinite(record_start_seconds) or not 0 <= record_start_seconds < 86400:
        raise ValueError("invalid recording clock")
    angle = 2 * np.pi * (starts + record_start_seconds) / 86400
    return np.column_stack([starts / 3600, np.sin(angle), np.cos(angle)])
