"""Complete deterministic LFP/spike pages with preselected physical axes.

Only already admitted epoch primitives enter this module. Nothing here opens
targets, source files, a provider or a model. SVG pages retain every sample and
spike; their count is an admission cost, never a reason to discard observations.
"""

import html
import math


_AXIS_KEYS = {
    "source", "lfp_min_v", "lfp_max_v", "samples_per_page",
    "units_per_page", "spikes_per_page",
}
_FIELDS = {"lfp", "lfp_region", "spike_times", "spike_offsets", "unit_region"}
_LEFT, _RIGHT, _TOP, _BOTTOM = 96.0, 1120.0, 48.0, 304.0


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _number(value):
    _need(type(value) in (int, float), "ordinary finite numerical value required")
    try:
        result = float(value)
    except (ValueError, OverflowError) as error:
        raise ValueError("finite numerical extent required") from error
    _need(math.isfinite(result), "finite numerical extent required")
    return result


def _integer(value, low, high):
    _need(type(value) is int and low <= value <= high,
          "bounded ordinary integer required")
    return value


def _primitive_number(value):
    _number(value)
    return value


def validate_axes(axes):
    """Accept axes selected before query exposure; never infer axes from data."""
    _need(type(axes) is dict and set(axes) == _AXIS_KEYS, "exact axis selection required")
    _need(axes["source"] == "preselected", "preselected axes required")
    low, high = _number(axes["lfp_min_v"]), _number(axes["lfp_max_v"])
    _need(low < high and math.isfinite(high - low), "finite increasing voltage axes required")
    return {
        "source": "preselected", "lfp_min_v": low, "lfp_max_v": high,
        "samples_per_page": _integer(axes["samples_per_page"], 1, 1000),
        # Eight rows leave at least 256/9 pixels for each label and spike mark.
        "units_per_page": _integer(axes["units_per_page"], 1, 8),
        "spikes_per_page": _integer(axes["spikes_per_page"], 1, 10000),
    }


def _list(value):
    result = value.tolist() if hasattr(value, "tolist") else value
    _need(type(result) is list, "primitive list geometry required")
    return result


def _prepared(epoch, regions):
    """Detach only the five allowed primitive fields; retain every element."""
    _need(type(epoch) is dict and set(epoch) == _FIELDS, "exact epoch primitives required")
    _need(type(regions) is list and len(regions) == 5,
          "complete five-region vocabulary required")
    _need(all(type(value) is str and value and
              not any(ord(char) < 32 or ord(char) == 127 for char in value)
              for value in regions), "ordinary anatomical vocabulary required")
    _need(len(set(regions)) == 5, "distinct anatomical vocabulary required")
    lfp = _list(epoch["lfp"])
    lfp_region = list(_list(epoch["lfp_region"]))
    spike_times = list(_list(epoch["spike_times"]))
    spike_offsets = list(_list(epoch["spike_offsets"]))
    unit_region = list(_list(epoch["unit_region"]))
    _need(len(lfp) == len(lfp_region), "complete LFP region mapping required")
    detached_lfp = []
    for row in lfp:
        row = _list(row)
        _need(len(row) == 1000, "complete 1000-sample LFP channel required")
        detached_lfp.append([_primitive_number(value) for value in row])
    # Empty ndarray shape is checked explicitly; [] is admitted only after the
    # selected primitive reader has established the absent-LFP (0,1000) shape.
    if hasattr(epoch["lfp"], "shape"):
        _need(tuple(epoch["lfp"].shape) == (len(lfp), 1000), "exact LFP geometry required")
    _need(len(spike_offsets) == len(unit_region) + 1 and spike_offsets and
          spike_offsets[0] == 0 and spike_offsets[-1] == len(spike_times),
          "complete ragged spike mapping required")
    _need(all(type(value) is int and value >= 0 for value in spike_offsets) and
          all(a <= b for a, b in zip(spike_offsets, spike_offsets[1:])),
          "ordered ordinary spike offsets required")
    _need(all(type(value) is int and 0 <= value < len(regions)
              for value in lfp_region + unit_region), "complete region indices required")
    spike_times = [_primitive_number(value) for value in spike_times]
    _need(all(0.0 <= value < 2.5 for value in spike_times), "half-open 2.5-second spikes required")
    for start, stop in zip(spike_offsets, spike_offsets[1:]):
        _need(all(a <= b for a, b in zip(spike_times[start:stop], spike_times[start + 1:stop])),
              "ordered per-unit spike times required")
    _need(detached_lfp or unit_region, "at least one complete eligible modality required")
    return {
        "lfp": detached_lfp, "lfp_region": lfp_region,
        "spike_times": spike_times, "spike_offsets": spike_offsets,
        "unit_region": unit_region,
    }


def numerical_epoch(epoch, regions):
    """Return the same complete admitted measurements as detached native lists."""
    return {
        "schema": "n041_numerical_epoch_v1", "regions": list(regions),
        "sample_rate_hz": 400, "interval_s": [0.0, 2.5],
        "lfp_shape": [len(epoch["lfp"]), 1000],
        "physical_units": {"lfp": "V", "spike_times": "s"},
        **_prepared(epoch, regions),
    }


def _format(value):
    # Seventeen digits round-trip the transformed binary64 coordinate, not
    # the original measurement. Pixel/raster/provider fidelity is unqualified.
    return format(value, ".17g")


def _time_x(value):
    return _LEFT + (_RIGHT - _LEFT) * (value / 2.5)


def _header(title, y_label):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="370" viewBox="0 0 1200 370">',
        '<rect width="1200" height="370" fill="white"/>',
        '<g fill="#111" stroke="none" font-family="sans-serif" font-size="14">',
        '<text x="96" y="24">' + html.escape(title) + '</text>',
        '<text x="12" y="42">' + html.escape(y_label) + '</text>',
        '<text x="96" y="338">0 s</text><text x="1096" y="338">2.5 s</text>',
        '<text x="510" y="360">relative maintenance time (s)</text></g>',
        '<path d="M96 48V304H1120" fill="none" stroke="#555" stroke-width="1"/>',
    ]


def _lfp_page(values, regions, axes, channel, start, stop):
    region = values["lfp_region"][channel]
    low, high = axes["lfp_min_v"], axes["lfp_max_v"]
    selected = values["lfp"][channel][start:stop]
    _need(all(low <= value <= high for value in selected),
          "complete LFP lies outside preselected axes; refuse without clipping")
    title = "LFP channel %d | %s | samples %d:%d of 1000" % (channel, regions[region], start, stop)
    body = _header(title, "LFP (V)")
    body.extend([
        '<text x="2" y="58" font-family="sans-serif" font-size="12">' + _format(high) + ' V</text>',
        '<text x="2" y="304" font-family="sans-serif" font-size="12">' + _format(low) + ' V</text>',
    ])
    points = []
    for index, value in enumerate(selected, start):
        x = _time_x(index / 400.0)
        y = _BOTTOM - (_BOTTOM - _TOP) * ((value - low) / (high - low))
        points.append(_format(x) + "," + _format(y))
    body.append('<polyline points="' + " ".join(points) +
                '" fill="none" stroke="#164e95" stroke-width="1"/>')
    # A one-sample page retains its sample mark. This graphical transform
    # does not establish source-value invertibility or pixel/provider fidelity.
    if len(points) == 1:
        x, y = points[0].split(",")
        body.append('<circle cx="' + x + '" cy="' + y + '" r="1.5" fill="#164e95"/>')
    body.append('</svg>')
    return {
        "kind": "lfp", "channel": channel, "region_index": region,
        "sample_start": start, "sample_stop": stop,
        "svg": "".join(body),
    }


def _spike_page(values, regions, axes, slices):
    body = _header("Complete spike raster | retained unit/time slices", "unit ordinal")
    # Rows use the prospectively fixed page capacity, not query-derived ranges.
    row_height = (_BOTTOM - _TOP) / (axes["units_per_page"] + 1)
    for row, item in enumerate(slices, 1):
        y = _TOP + row_height * row
        label = "unit %d | %s | spikes %d:%d" % (
            item["unit"], regions[item["region_index"]], item["spike_start"], item["spike_stop"])
        body.append('<text x="100" y="' + _format(y - 7) +
                    '" font-family="sans-serif" font-size="11">' + html.escape(label) + '</text>')
        for index in range(item["spike_start"], item["spike_stop"]):
            x = _format(_time_x(values["spike_times"][index]))
            body.append('<path d="M' + x + ' ' + _format(y) + 'V' + _format(y + 5) +
                        '" fill="none" stroke="#111" stroke-width="1"/>')
        if item["spike_start"] == item["spike_stop"]:
            body.append('<text x="820" y="' + _format(y) +
                        '" font-family="sans-serif" font-size="11">0 spikes; unit retained</text>')
    body.append('</svg>')
    return {"kind": "spikes", "unit_slices": [dict(item) for item in slices], "svg": "".join(body)}


def render_epoch(epoch, regions, axes):
    """Return all pages; any invalid extent refuses the complete epoch."""
    axes = validate_axes(axes)
    values = _prepared(epoch, regions)
    # Check every voltage before materializing pages; no partly rendered epoch
    # is returned when a later channel exceeds the frozen physical extent.
    _need(all(axes["lfp_min_v"] <= value <= axes["lfp_max_v"]
              for row in values["lfp"] for value in row),
          "complete LFP lies outside preselected axes; refuse without clipping")
    pages = []
    for channel in range(len(values["lfp"])):
        for start in range(0, 1000, axes["samples_per_page"]):
            pages.append(_lfp_page(values, regions, axes, channel, start,
                                   min(1000, start + axes["samples_per_page"])))
    pending, count = [], 0
    for unit, (start, stop) in enumerate(zip(values["spike_offsets"], values["spike_offsets"][1:])):
        starts = range(start, stop, axes["spikes_per_page"]) if start < stop else (start,)
        for first in starts:
            last = min(stop, first + axes["spikes_per_page"])
            if pending and (len(pending) == axes["units_per_page"] or
                            count + last - first > axes["spikes_per_page"]):
                pages.append(_spike_page(values, regions, axes, pending))
                pending, count = [], 0
            pending.append({"unit": unit, "region_index": values["unit_region"][unit],
                            "spike_start": first, "spike_stop": last})
            count += last - first
    if pending:
        pages.append(_spike_page(values, regions, axes, pending))
    return pages
