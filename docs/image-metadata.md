# Image metadata in OMERO

BIOMERO writes what an image's RO-Crates say about it onto the OMERO Image or
Plate, as key-value maps (map annotations) in the namespaces below. This page
is the single reference for those namespaces, their keys and their limits.

The crates are read by
[fair-metadata-integration](https://github.com/NL-BioImaging/fair-metadata-integration)'s
crate reader: `store_metadata(folder)` for the crate in a store (as the
converter writes it) and `run_output_metadata(folder, path)` for a workflow
run's crate and one of its outputs. `biomero_schema.image_metadata` validates
the plain mappings that reader returns and translates them; it reads no files
and does not depend on the reader. The BIOMERO importer finds the crates and
writes the maps.

```python
from biomero_schema import ImageCrateMetadata

metadata = ImageCrateMetadata.from_reader(
    store_metadata(store),                      # or None
    run_output_metadata(run_folder, output),    # or None
    input="tile.ome.tif",                       # the run input matched to this output
    workflow_id="1f0c…",                        # BIOMERO's id of the run
)
for namespace, pairs in metadata.to_annotations().items():
    ...  # one map annotation per namespace, pairs in order
```

`to_annotations()` returns one ordered list of `(key, value)` string pairs per
namespace that has metadata; a namespace the crates say nothing about has no
map. Keys the reader returns that the models do not know are ignored, and a
missing key leaves its entry out. Malformed reader output (for example
`license` as a string) raises `pydantic.ValidationError`; no map of that object
can then be made, so a caller that must not fail, such as an import, catches
it.

## Namespaces

| Constant | Namespace | What it holds |
| --- | --- | --- |
| `IMAGE_ACQUISITION_NAMESPACE` | `biomero.metadata.acquisition` | The instrument and times of the acquisition, and the acquisition metadata file |
| `IMAGE_DERIVATION_NAMESPACE` | `biomero.metadata.derivation` | How the image was made: a conversion, or a workflow run with its parameters |
| `IMAGE_LICENSE_NAMESPACE` | `biomero.metadata.license` | The licence of the data |
| `IMAGE_ISA_NAMESPACE` | `biomero.metadata.isa` | The ISA record (e.g. a SEEK assay) the data belongs to |
| `IMAGE_CORRELATION_NAMESPACE` | `biomero.metadata.correlation` | How images were correlated (registered), step by step |
| `IMAGE_CRATE_NAMESPACE` | `biomero.metadata.ro-crate` | Not a map: the namespace of the file annotation holding the crate itself |

Every map starts with `schema`, the version of these keys (currently `1`,
`IMAGE_METADATA_SCHEMA`). Values are text; times are ISO 8601 as the crate
states them.

**Repeated keys.** A map annotation is an ordered list that may repeat a key.
A list of single values repeats its key (`source`, `source`), so a key search
such as `source:tile.czi` finds every value. Only keys that belong together are
numbered, so they stay paired: the second metadata file is `metadataFile2` with
`metadataModel2`, and correlation steps are `step1.`, `step2.`.

### `biomero.metadata.acquisition`

| Key | Value |
| --- | --- |
| `instrumentName` | Name of the instrument |
| `instrumentManufacturer` | Its manufacturer |
| `instrumentModel` | Its model (the reader gives the name when the crate states no model) |
| `instrumentSerialNumber` | Its serial number |
| `acquisitionStart`, `acquisitionEnd` | Start and end of the acquisition |
| `metadataFile` | Path in the crate of the acquisition metadata file (e.g. `acquisition-metadata.yaml`); the file itself is not read |
| `metadataModel`, `metadataModelVersion`, `metadataModelUrl` | Name, version and URL of the model that file conforms to |

### `biomero.metadata.derivation`

One derivation per image. When a workflow run's crate lists the image, the map
describes that run (`kind` `workflow-run`); otherwise the store's own
derivation (`kind` `conversion`). The store's derivation is then still in the
attached crate.

| Key | Conversion | Workflow run |
| --- | --- | --- |
| `kind` | `conversion` | `workflow-run` |
| `name` | Name of the derivation | Name of the run |
| `description` | Its description | The workflow's description |
| `workflow` | | The workflow's name, else its path in the crate |
| `workflowId` | | BIOMERO's id of the run, when the caller gives it |
| `software`, `softwareVersion`, `softwareUrl` | The converter | The software implementing the workflow |
| `startTime`, `endTime` | Times of the conversion | Times of the run |
| `source` | Name of a file it is based on, once per file | |
| `output` | | Path of this output in the run's crate |
| `input` | | The run input this output was made from, when the caller matched one |
| `inputCount` | | Number of run inputs, when no input was matched |
| `param.<name>` | | Each parameter value of the run |

Parameters are repeated on each output image, so an image describes itself
wherever it moves. Nested parameter sections are joined with dots
(`param.<section>.<name>`). Values are text: booleans `true` / `false`, dates
ISO 8601, an empty value for a parameter without one, and lists as JSON.

### `biomero.metadata.license`

| Key | Value |
| --- | --- |
| `url` | URL of the licence |
| `name` | Its name |

### `biomero.metadata.isa`

| Key | Value |
| --- | --- |
| `url` | URL of the ISA record |
| `name` | Its name |
| `source` | Where the crate states it: `isPartOf` (the crate is part of it) or `record file` (a packaged `fame.json` / `seek.json`) |

### `biomero.metadata.correlation`

A correlation has one or more steps, in order. One map holds them all: each
step's keys carry the prefix `step<n>.`, numbered from 1.

| Key | Value |
| --- | --- |
| `step<n>.name` | Name of the step |
| `step<n>.method` | The method (e.g. `landmark registration`) |
| `step<n>.software`, `step<n>.softwareVersion`, `step<n>.softwareUrl` | The software used |
| `step<n>.image.<role>` | Each image by its role (e.g. `fixed`, `moving`): its path, else URL, else name; the store itself is given by its name |
| `step<n>.landmarks` | The landmarks: a file's path or URL, or their description |
| `step<n>.transform` | The transform: a file's path or URL, or its value |
| `step<n>.errorName`, `step<n>.error`, `step<n>.errorUnit`, `step<n>.errorUnitCode` | The error reported: its name, value, unit and unit code |
| `step<n>.startTime`, `step<n>.endTime` | Times of the step |

A role that is not a valid name (see the limits) gives `step<n>.image`; images
with the same role repeat the key.

### `biomero.metadata.ro-crate`

The crate's `ro-crate-metadata.json` attached as a file annotation in this
namespace, so the full crate stays with the image.

## Limits

Crate content is untrusted input; the limits keep every map readable in OMERO.

| Limit | Constant | Behaviour |
| --- | --- | --- |
| Key plus value at most 1024 bytes in UTF-8 | `MAX_ANNOTATION_ENTRY_BYTES` | A longer value becomes `truncated (<N> bytes); see ro-crate-metadata.json`, where `<N>` is the value's size; the key stays |
| At most 128 keys per map, `schema` included | `MAX_ANNOTATION_KEYS` | The last entries (in practice parameters, which come last) are left out; the last key, `omitted`, counts them |
| Parameter names match `[A-Za-z0-9_.-]{1,64}` (the dotted name, without `param.`) | `PARAMETER_NAME_PATTERN` | Other parameters are skipped and counted in `omitted` |
| Parameter names are unique | | A name that repeats an earlier one (e.g. `model.type: 1` and `model: {type: 2}`) is skipped and counted in `omitted`; the first wins |
| Nesting is bounded | | Sections are joined into names only while the name is shorter than 64 characters; a deeper section is one parameter, its value written as JSON. A value nested too deeply to write is skipped and counted in `omitted` |
| Text PostgreSQL can store | | NUL (U+0000) is removed from keys and values, and a lone surrogate (which UTF-8 cannot encode) becomes U+FFFD, before the other limits apply |

`omitted` is present only when something was left out; it counts every reason
together. The left-out values are still in the attached crate.

## Compatibility

The namespaces, keys and `schema` value are the wire format for consumers that
read the maps back. Adding a key is additive; renaming or removing one raises
`schema`. See [Versioning and compatibility](versioning.md).
