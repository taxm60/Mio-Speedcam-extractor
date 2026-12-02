"""Decode the indexed GPS records in Speedcam_Data_TWN.bin."""

import argparse
import csv
import struct
from pathlib import Path


ROOT_INDEX_OFFSET = 0x24
GRID_INDEX = struct.Struct("<9I")
BLOCK_HEADER = struct.Struct("<5H")
RECORD = struct.Struct("<dd4B")
FIELDS = (
    "offset",
    "latitude",
    "longitude",
    "value_16",
    "value_17",
    "value_18",
    "value_19",
)


def block_ranges(data, index_start, end):
    starts = GRID_INDEX.unpack_from(data, index_start)
    bounds = (*starts, end)
    if starts[0] != index_start + GRID_INDEX.size or any(
        start >= stop for start, stop in zip(bounds, bounds[1:])
    ):
        raise ValueError(f"Invalid block index at 0x{index_start:X}")
    return zip(bounds, bounds[1:])


def decimal_degrees(value, maximum_degrees):
    degrees, minutes = divmod(value, 100)
    if not (
        0 <= degrees <= maximum_degrees
        and 0 <= minutes < 60
        and degrees + minutes / 60 <= maximum_degrees
    ):
        raise ValueError(f"Invalid degree-and-minute coordinate: {value}")
    return round(degrees + minutes / 60, 6)


def decode(data):
    for parent, parent_end in block_ranges(data, ROOT_INDEX_OFFSET, len(data)):
        parent_count, *_ = BLOCK_HEADER.unpack_from(data, parent)
        total = 0
        for block, block_end in block_ranges(
            data, parent + BLOCK_HEADER.size, parent_end
        ):
            count, *_ = BLOCK_HEADER.unpack_from(data, block)
            start = block + BLOCK_HEADER.size
            if block_end - start != count * RECORD.size:
                raise ValueError(f"Invalid record count at 0x{block:X}")
            total += count
            for offset in range(start, block_end, RECORD.size):
                latitude, longitude, *values = RECORD.unpack_from(data, offset)
                yield (
                    f"0x{offset:06X}",
                    decimal_degrees(latitude, 90),
                    decimal_degrees(longitude, 180),
                    *values,
                )
        if total != parent_count:
            raise ValueError(f"Invalid aggregate count at 0x{parent:X}")


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(FIELDS)
        for offset, latitude, longitude, *values in rows:
            writer.writerow((offset, f"{latitude:.6f}", f"{longitude:.6f}", *values))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=Path("Speedcam_Data_TWN.bin"))
    source = parser.parse_args().source
    rows = list(decode(source.read_bytes()))
    taiwan = [
        row for row in rows if 21.8 <= row[1] <= 26.4 and 118.0 <= row[2] <= 122.1
    ]
    for suffix, selection in (("decoded", rows), ("taiwan", taiwan)):
        path = source.with_name(f"{source.stem}_{suffix}.csv")
        write_csv(path, selection)
        print(f"{path}  ({len(selection)} records)")


if __name__ == "__main__":
    main()
