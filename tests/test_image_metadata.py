"""Tests for image metadata namespaces and their OMERO key-value maps."""

from datetime import date

import biomero_schema
from biomero_schema.image_metadata import (
    IMAGE_ACQUISITION_NAMESPACE,
    IMAGE_CORRELATION_NAMESPACE,
    IMAGE_CRATE_NAMESPACE,
    IMAGE_DERIVATION_NAMESPACE,
    IMAGE_ISA_NAMESPACE,
    IMAGE_LICENSE_NAMESPACE,
    MAX_ANNOTATION_ENTRY_BYTES,
    MAX_ANNOTATION_KEYS,
    ImageCrateMetadata,
)


# Shaped as fair-metadata-integration 0.19's store_metadata() returns them
STORE = {
    "license": {"url": "https://creativecommons.org/licenses/by/4.0/", "name": "CC BY 4.0"},
    "record": {"url": "https://seek.example.org/assays/46", "name": "Pancreas", "source": "isPartOf"},
    "acquisition": {
        "start_time": "2026-01-02T10:00:00",
        "end_time": "2026-01-02T11:00:00",
        "instrument": {
            "name": "LSM 900",
            "manufacturer": "Zeiss",
            "model": "LSM 900",
            "serial_number": "123",
        },
    },
    "derivation": {
        "name": "Conversion to OME-Zarr",
        "software": {"name": "biomero-converter", "version": "0.10.2"},
        "start_time": "2026-01-03T09:00:00",
        "sources": ["tile.czi", "tile2.czi"],
    },
    "metadata_files": [
        {
            "path": "acquisition-metadata.yaml",
            "name": "Acquisition metadata",
            "schema": {"url": "https://example.org/model", "name": "Microscopy model", "version": "1.2"},
        }
    ],
}

# Shaped as fair-metadata-integration 0.19's run_output_metadata() returns them
RUN_OUTPUT = {
    "output": "tile_cp_masks.ome.tif",
    "run": {"name": "Cellpose run", "start_time": "2026-01-04T08:00:00", "end_time": "2026-01-04T08:05:00"},
    "workflow": {"path": "config.yaml", "name": "Cellpose", "description": "Segment cells"},
    "software": {"name": "cellpose", "version": "3.1", "url": "https://github.com/MouseLand/cellpose"},
    "parameters": {"diameter": 30, "model": {"type": "cyto3"}, "use_gpu": False},
    "inputs": ["tile.ome.tif", "other.ome.tif"],
}

CORRELATION = [
    {
        "name": "Register EM to LM",
        "images": [
            {"role": "fixed", "name": "fib-sem", "path": "."},
            {"role": "moving", "name": "em", "url": "https://example.org/em.ome.zarr"},
        ],
        "landmarks": {"name": "points", "path": "landmarks.csv"},
        "transform": {"value": "affine 1 0 0 1 0 0"},
        "software": {"name": "ec-CLEM", "version": "2.0"},
        "method": "landmark registration",
        "error": {"name": "RMS", "value": 0.4, "unit": "micrometre", "unit_code": "UMT"},
    },
    {"name": "Refine", "images": [{"role": "moving", "path": "em2.ome.zarr"}]},
]


def annotations(store=None, run_output=None, **caller):
    return ImageCrateMetadata.from_reader(store, run_output, **caller).to_annotations()


def test_namespaces_are_fixed():
    assert IMAGE_ACQUISITION_NAMESPACE == "biomero.metadata.acquisition"
    assert IMAGE_DERIVATION_NAMESPACE == "biomero.metadata.derivation"
    assert IMAGE_LICENSE_NAMESPACE == "biomero.metadata.license"
    assert IMAGE_ISA_NAMESPACE == "biomero.metadata.isa"
    assert IMAGE_CORRELATION_NAMESPACE == "biomero.metadata.correlation"
    assert IMAGE_CRATE_NAMESPACE == "biomero.metadata.ro-crate"
    assert biomero_schema.ImageCrateMetadata is ImageCrateMetadata


def test_acquisition_map():
    pairs = annotations(STORE)[IMAGE_ACQUISITION_NAMESPACE]

    assert pairs == [
        ("schema", "1"),
        ("instrumentName", "LSM 900"),
        ("instrumentManufacturer", "Zeiss"),
        ("instrumentModel", "LSM 900"),
        ("instrumentSerialNumber", "123"),
        ("acquisitionStart", "2026-01-02T10:00:00"),
        ("acquisitionEnd", "2026-01-02T11:00:00"),
        ("metadataFile", "acquisition-metadata.yaml"),
        ("metadataModel", "Microscopy model"),
        ("metadataModelVersion", "1.2"),
        ("metadataModelUrl", "https://example.org/model"),
    ]


def test_further_metadata_files_are_numbered():
    store = {"metadata_files": [{"path": "a.yaml"}, {"path": "b.yaml", "schema": {"name": "B"}}]}

    pairs = annotations(store)[IMAGE_ACQUISITION_NAMESPACE]

    assert pairs == [
        ("schema", "1"),
        ("metadataFile", "a.yaml"),
        ("metadataFile2", "b.yaml"),
        ("metadataModel2", "B"),
    ]


def test_licence_and_isa_maps():
    result = annotations(STORE)

    assert result[IMAGE_LICENSE_NAMESPACE] == [
        ("schema", "1"),
        ("url", "https://creativecommons.org/licenses/by/4.0/"),
        ("name", "CC BY 4.0"),
    ]
    assert result[IMAGE_ISA_NAMESPACE] == [
        ("schema", "1"),
        ("url", "https://seek.example.org/assays/46"),
        ("name", "Pancreas"),
        ("source", "isPartOf"),
    ]


def test_conversion_derivation_map():
    pairs = annotations(STORE)[IMAGE_DERIVATION_NAMESPACE]

    assert pairs == [
        ("schema", "1"),
        ("kind", "conversion"),
        ("name", "Conversion to OME-Zarr"),
        ("software", "biomero-converter"),
        ("softwareVersion", "0.10.2"),
        ("startTime", "2026-01-03T09:00:00"),
        ("source", "tile.czi"),
        ("source", "tile2.czi"),
    ]


def test_workflow_run_derivation_map_takes_precedence():
    pairs = annotations(STORE, RUN_OUTPUT, input="tile.ome.tif", workflow_id="42")[
        IMAGE_DERIVATION_NAMESPACE
    ]

    assert pairs == [
        ("schema", "1"),
        ("kind", "workflow-run"),
        ("name", "Cellpose run"),
        ("description", "Segment cells"),
        ("workflow", "Cellpose"),
        ("workflowId", "42"),
        ("software", "cellpose"),
        ("softwareVersion", "3.1"),
        ("softwareUrl", "https://github.com/MouseLand/cellpose"),
        ("startTime", "2026-01-04T08:00:00"),
        ("endTime", "2026-01-04T08:05:00"),
        ("output", "tile_cp_masks.ome.tif"),
        ("input", "tile.ome.tif"),
        ("param.diameter", "30"),
        ("param.model.type", "cyto3"),
        ("param.use_gpu", "false"),
    ]


def test_run_without_matched_input_gives_input_count():
    pairs = dict(annotations(run_output=RUN_OUTPUT)[IMAGE_DERIVATION_NAMESPACE])

    assert pairs["inputCount"] == "2"
    assert "input" not in pairs
    assert "workflowId" not in pairs


def test_software_may_be_a_plain_name():
    run_output = {"run": {"name": "run"}, "software": "cellpose"}

    pairs = dict(annotations(run_output=run_output)[IMAGE_DERIVATION_NAMESPACE])

    assert pairs["software"] == "cellpose"


def test_parameter_values_are_text():
    run_output = {"parameters": {"day": date(2026, 1, 2), "sizes": [1, 2], "empty": None}}

    pairs = dict(annotations(run_output=run_output)[IMAGE_DERIVATION_NAMESPACE])

    assert pairs["param.day"] == "2026-01-02"
    assert pairs["param.sizes"] == "[1, 2]"
    assert pairs["param.empty"] == ""


def test_correlation_map_numbers_steps():
    pairs = annotations({"correlation": CORRELATION})[IMAGE_CORRELATION_NAMESPACE]

    assert pairs == [
        ("schema", "1"),
        ("step1.name", "Register EM to LM"),
        ("step1.method", "landmark registration"),
        ("step1.software", "ec-CLEM"),
        ("step1.softwareVersion", "2.0"),
        ("step1.image.fixed", "fib-sem"),
        ("step1.image.moving", "https://example.org/em.ome.zarr"),
        ("step1.landmarks", "landmarks.csv"),
        ("step1.transform", "affine 1 0 0 1 0 0"),
        ("step1.errorName", "RMS"),
        ("step1.error", "0.4"),
        ("step1.errorUnit", "micrometre"),
        ("step1.errorUnitCode", "UMT"),
        ("step2.name", "Refine"),
        ("step2.image.moving", "em2.ome.zarr"),
    ]


def test_correlation_repeated_roles_repeat_the_key():
    step = {"images": [{"role": "moving", "path": "a"}, {"role": "moving", "path": "b"},
                       {"role": "no role!", "path": "c"}, {"path": "d"}]}

    pairs = annotations({"correlation": [step]})[IMAGE_CORRELATION_NAMESPACE]

    assert pairs[1:] == [
        ("step1.image.moving", "a"),
        ("step1.image.moving", "b"),
        ("step1.image", "c"),
        ("step1.image", "d"),
    ]


def test_missing_parts_give_no_map():
    assert annotations() == {}
    assert annotations({}) == {}
    assert set(annotations({"license": {"url": "https://example.org/l"}})) == {
        IMAGE_LICENSE_NAMESPACE
    }
    assert annotations({"license": {}, "record": {}}) == {}


def test_unknown_keys_are_ignored():
    store = {
        "license": {"url": "https://example.org/l", "extra": "x"},
        "future_part": {"anything": 1},
    }

    result = annotations(store)

    assert result == {IMAGE_LICENSE_NAMESPACE: [("schema", "1"), ("url", "https://example.org/l")]}


def truncated(size):
    return f"truncated ({size} bytes); see ro-crate-metadata.json"


def test_long_value_is_replaced_with_its_size():
    long_name = "é" * MAX_ANNOTATION_ENTRY_BYTES

    pairs = dict(annotations({"license": {"name": long_name}})[IMAGE_LICENSE_NAMESPACE])

    assert pairs["name"] == truncated(2 * MAX_ANNOTATION_ENTRY_BYTES)


def test_entry_limit_is_key_plus_value():
    # "url" is 3 bytes: 3 + 1021 = 1024 is kept, 3 + 1022 = 1025 is not
    kept = dict(annotations({"license": {"url": "u" * 1021}})[IMAGE_LICENSE_NAMESPACE])
    over = dict(annotations({"license": {"url": "u" * 1022}})[IMAGE_LICENSE_NAMESPACE])
    # "description" is 11 bytes: a value of 1020 bytes fits only without the key
    with_key = dict(annotations({"derivation": {"description": "d" * 1020}})[
        IMAGE_DERIVATION_NAMESPACE
    ])

    assert kept["url"] == "u" * 1021
    assert over["url"] == truncated(1022)
    assert with_key["description"] == truncated(1020)


def test_nul_and_lone_surrogates_are_made_storable():
    store = {"license": {"name": "a\x00b", "url": "x\ud800y"}}

    pairs = dict(annotations(store)[IMAGE_LICENSE_NAMESPACE])

    assert pairs == {"schema": "1", "name": "ab", "url": "x\ufffdy"}


def test_key_limit_counts_omitted_entries():
    parameters = {f"p{number}": number for number in range(200)}

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert len(pairs) == MAX_ANNOTATION_KEYS
    # schema, kind and 125 parameters are kept
    assert pairs[-2] == ("param.p124", "124")
    assert pairs[-1] == ("omitted", str(200 - 125))


def test_invalid_parameter_names_are_skipped_and_counted():
    parameters = {"good": 1, "bad name": 2, "x" * 65: 3, "section": {"y" * 70: 4}}

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert pairs == [("schema", "1"), ("kind", "workflow-run"), ("param.good", "1"), ("omitted", "3")]


def test_skipped_parameters_and_key_limit_stay_within_the_limit():
    parameters = {f"p{number}": number for number in range(126)} | {"bad name": 0}

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert len(pairs) == MAX_ANNOTATION_KEYS
    assert pairs[-1] == ("omitted", "2")


def test_repeated_parameter_names_keep_the_first():
    parameters = {"model.type": 1, "model": {"type": 2}}

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert pairs[2:] == [("param.model.type", "1"), ("omitted", "1")]


def test_deeply_nested_lists_and_sections_are_skipped():
    # deeper than json.dumps can write on any supported Python
    depth = 100_000
    deep_list = value = []
    for _ in range(depth):
        value.append([])
        value = value[0]
    deep_section = value = {}
    for _ in range(depth):
        value["s"] = {}
        value = value["s"]
    parameters = {"list": deep_list, "a" * 64: deep_section, "ok": 1}

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert pairs[2:] == [("param.ok", "1"), ("omitted", "2")]


def test_deep_parameter_sections_are_bounded():
    parameters = value = {}
    for _ in range(5000):
        value["s"] = {}
        value = value["s"]
    value["leaf"] = 1

    pairs = annotations(run_output={"parameters": parameters})[IMAGE_DERIVATION_NAMESPACE]

    assert pairs[-1] == ("omitted", "1")
