"""Image metadata from RO-Crates, as OMERO key-value maps.

BIOMERO's importer and result scripts read the RO-Crates that come with an
image (with fair-metadata-integration's crate reader) and write what they say
onto the OMERO Image or Plate. These models validate the plain mappings that
reader returns and translate them into one key-value map per namespace, within
the limits below. This module reads no files and does not depend on the
reader; the namespaces and keys are described in ``docs/image-metadata.md``.
"""

import json
import re
from collections.abc import Iterator
from datetime import date, datetime, time
from typing import Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


IMAGE_METADATA_SCHEMA = 1
IMAGE_ACQUISITION_NAMESPACE = "biomero.metadata.acquisition"
IMAGE_DERIVATION_NAMESPACE = "biomero.metadata.derivation"
IMAGE_LICENSE_NAMESPACE = "biomero.metadata.license"
IMAGE_ISA_NAMESPACE = "biomero.metadata.isa"
IMAGE_CORRELATION_NAMESPACE = "biomero.metadata.correlation"
IMAGE_CRATE_NAMESPACE = "biomero.metadata.ro-crate"

DERIVATION_CONVERSION = "conversion"
DERIVATION_WORKFLOW_RUN = "workflow-run"

MAX_ANNOTATION_ENTRY_BYTES = 1024
MAX_ANNOTATION_KEYS = 128
PARAMETER_NAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,64}")
PARAMETER_NAME_MAX_LENGTH = 64
# UTF-8 cannot encode a lone surrogate (JSON can hold one, e.g. "\ud800")
LONE_SURROGATES = re.compile(r"[\ud800-\udfff]")
OMITTED_KEY = "omitted"
TRUNCATED_VALUE = "truncated ({size} bytes); see ro-crate-metadata.json"

AnnotationPairs = list[tuple[str, str]]
# Entries before bounding: a value of None is not stated and is left out
Entries = list[tuple[str, Optional[str]]]


class ImageMetadataModel(BaseModel):
    """Base configuration of the crate metadata models.

    The reader states each key only when the crate does, so every field is
    optional; keys these models do not know are ignored, so a newer reader
    does not break an older consumer.
    """

    model_config = ConfigDict(
        extra="ignore",
        frozen=True,
        populate_by_name=True,
        validate_by_alias=True,
        coerce_numbers_to_str=True,
    )


class Software(ImageMetadataModel):
    """Software that made or processed the data; a plain string is its name."""

    name: Optional[str] = None
    version: Optional[str] = None
    url: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def accept_name_only(cls, value: Any) -> Any:
        return {"name": value} if isinstance(value, str) else value


class Licence(ImageMetadataModel):
    """The licence of the crate's content."""

    url: Optional[str] = None
    name: Optional[str] = None


class IsaRecord(ImageMetadataModel):
    """The ISA record (e.g. a SEEK assay) the data belongs to."""

    url: Optional[str] = None
    name: Optional[str] = None
    source: Optional[str] = None


class Instrument(ImageMetadataModel):
    """The instrument that acquired the image."""

    name: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None


class Acquisition(ImageMetadataModel):
    """The crate's acquisition (``#acquisition``)."""

    start_time: Optional[str] = None
    end_time: Optional[str] = None
    instrument: Optional[Instrument] = None


class MetadataSchema(ImageMetadataModel):
    """The schema a metadata file conforms to."""

    url: Optional[str] = None
    name: Optional[str] = None
    version: Optional[str] = None


class MetadataFile(ImageMetadataModel):
    """A file in the crate that describes the data (e.g. acquisition-metadata.yaml)."""

    path: Optional[str] = None
    name: Optional[str] = None
    conforms_to: Optional[MetadataSchema] = Field(default=None, alias="schema")


class Derivation(ImageMetadataModel):
    """How the store was made (``#derivation``), e.g. by a conversion."""

    name: Optional[str] = None
    description: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    software: Optional[Software] = None
    sources: list[str] = Field(default_factory=list)


class CorrelationFile(ImageMetadataModel):
    """A file a correlation step names (landmarks, transform), or its text value."""

    name: Optional[str] = None
    path: Optional[str] = None
    url: Optional[str] = None
    value: Optional[str] = None

    def reference(self) -> Optional[str]:
        """Where the file is (its path, else URL), else its value or name.

        The store itself (path ``.``) is given by its name.
        """
        path = self.path if self.path != "." else None
        return path or self.url or self.value or self.name or self.path


class CorrelationImage(CorrelationFile):
    """An image in a correlation step, with its role (e.g. fixed, moving)."""

    role: Optional[str] = None


class CorrelationError(ImageMetadataModel):
    """The error a correlation step reports."""

    name: Optional[str] = None
    value: Optional[str] = None
    unit: Optional[str] = None
    unit_code: Optional[str] = None


class CorrelationStep(ImageMetadataModel):
    """One step of how images were correlated (``#correlation``)."""

    name: Optional[str] = None
    images: list[CorrelationImage] = Field(default_factory=list)
    landmarks: Optional[CorrelationFile] = None
    transform: Optional[CorrelationFile] = None
    software: Optional[Software] = None
    method: Optional[str] = None
    error: Optional[CorrelationError] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class StoreMetadata(ImageMetadataModel):
    """What a store's crate says of its data (the reader's ``store_metadata``)."""

    license: Optional[Licence] = None
    record: Optional[IsaRecord] = None
    acquisition: Optional[Acquisition] = None
    derivation: Optional[Derivation] = None
    correlation: list[CorrelationStep] = Field(default_factory=list)
    metadata_files: list[MetadataFile] = Field(default_factory=list)


class Run(ImageMetadataModel):
    """A workflow run (``#run``)."""

    name: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class Workflow(ImageMetadataModel):
    """The workflow a run executed (the crate's mainEntity)."""

    path: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None


class RunOutputMetadata(ImageMetadataModel):
    """What a run's crate says of one output (the reader's ``run_output_metadata``)."""

    output: Optional[str] = None
    run: Optional[Run] = None
    workflow: Optional[Workflow] = None
    software: Optional[Software] = None
    parameters: dict[Any, Any] = Field(default_factory=dict)
    inputs: list[str] = Field(default_factory=list)


class ImageCrateMetadata(ImageMetadataModel):
    """The crate metadata of one OMERO Image or Plate, and its key-value maps.

    ``input`` (the run input this output was made from) and ``workflow_id``
    (BIOMERO's id of the run) come from the caller, not the crate; both apply
    to a workflow-run derivation only.
    """

    store: Optional[StoreMetadata] = None
    run_output: Optional[RunOutputMetadata] = None
    input: Optional[str] = None
    workflow_id: Optional[str] = None

    @classmethod
    def from_reader(
        cls,
        store: Optional[Mapping[str, Any]] = None,
        run_output: Optional[Mapping[str, Any]] = None,
        *,
        input: Optional[str] = None,
        workflow_id: Optional[str] = None,
    ) -> "ImageCrateMetadata":
        """Validate what the crate reader returned for one object.

        Args:
            store: The reader's ``store_metadata(folder)``, or None.
            run_output: The reader's ``run_output_metadata(folder, path)``, or None.
            input: The run input the caller matched to this output.
            workflow_id: BIOMERO's id of the workflow run.

        Raises:
            pydantic.ValidationError: (a ``ValueError``) when the reader's
                output is malformed, e.g. ``license`` as a string or
                ``correlation`` as None. No map of the object can then be
                made; a caller that must not fail (such as an import) catches
                it.
        """
        return cls(
            store=store, run_output=run_output, input=input, workflow_id=workflow_id
        )

    def to_annotations(self) -> dict[str, AnnotationPairs]:
        """One ordered list of (key, value) pairs per namespace the crates fill.

        Each map starts with ``schema``, holds at most ``MAX_ANNOTATION_KEYS``
        keys, and no key and value together exceed
        ``MAX_ANNOTATION_ENTRY_BYTES`` in UTF-8. A namespace without metadata
        has no map.
        """
        store = self.store or StoreMetadata()
        derivation_entries, skipped_parameters = self.derivation_entries(store)
        maps = {
            IMAGE_ACQUISITION_NAMESPACE: (acquisition_entries(store), 0),
            IMAGE_DERIVATION_NAMESPACE: (derivation_entries, skipped_parameters),
            IMAGE_LICENSE_NAMESPACE: (licence_entries(store.license), 0),
            IMAGE_ISA_NAMESPACE: (record_entries(store.record), 0),
            IMAGE_CORRELATION_NAMESPACE: (correlation_entries(store.correlation), 0),
        }
        annotations = {}
        for namespace, (entries, omitted) in maps.items():
            pairs = annotation_pairs(entries, omitted)
            if pairs:
                annotations[namespace] = pairs
        return annotations

    def derivation_entries(self, store: StoreMetadata) -> tuple[Entries, int]:
        """The derivation entries and the number of parameters skipped.

        A run output's derivation takes precedence over the store's own
        (conversion) derivation: it is how this image was made last.
        """
        if self.run_output is not None:
            return self.workflow_run_entries(self.run_output)
        if store.derivation is not None:
            return conversion_entries(store.derivation), 0
        return [], 0

    def workflow_run_entries(self, output: RunOutputMetadata) -> tuple[Entries, int]:
        """The derivation entries of a workflow run's output."""
        run = output.run or Run()
        workflow = output.workflow or Workflow()
        input_count = (
            str(len(output.inputs)) if self.input is None and output.inputs else None
        )
        parameters, skipped_parameters = parameter_entries(output.parameters)
        entries = [
            ("kind", DERIVATION_WORKFLOW_RUN),
            ("name", run.name),
            ("description", workflow.description),
            ("workflow", workflow.name or workflow.path),
            ("workflowId", self.workflow_id),
            *software_entries(output.software),
            ("startTime", run.start_time),
            ("endTime", run.end_time),
            ("output", output.output),
            ("input", self.input),
            ("inputCount", input_count),
            *parameters,
        ]
        return entries, skipped_parameters


def numbered(key: str, number: int) -> str:
    """The key of the *number*-th of a group of keys: the first is unnumbered.

    Only groups are numbered (a metadata file with its model); a list of
    single values repeats its key, so a key search finds every value.
    """
    return key if number == 1 else f"{key}{number}"


def software_entries(software: Optional[Software]) -> Entries:
    """The software name, version and URL entries."""
    software = software or Software()
    return [
        ("software", software.name),
        ("softwareVersion", software.version),
        ("softwareUrl", software.url),
    ]


def acquisition_entries(store: StoreMetadata) -> Entries:
    """The instrument, times and metadata files of the acquisition map."""
    acquisition = store.acquisition or Acquisition()
    instrument = acquisition.instrument or Instrument()
    entries = [
        ("instrumentName", instrument.name),
        ("instrumentManufacturer", instrument.manufacturer),
        ("instrumentModel", instrument.model),
        ("instrumentSerialNumber", instrument.serial_number),
        ("acquisitionStart", acquisition.start_time),
        ("acquisitionEnd", acquisition.end_time),
    ]
    for number, metadata_file in enumerate(store.metadata_files, start=1):
        schema = metadata_file.conforms_to or MetadataSchema()
        entries += [
            (numbered("metadataFile", number), metadata_file.path or metadata_file.name),
            (numbered("metadataModel", number), schema.name),
            (numbered("metadataModelVersion", number), schema.version),
            (numbered("metadataModelUrl", number), schema.url),
        ]
    return entries


def conversion_entries(derivation: Derivation) -> Entries:
    """The derivation entries of a store made by a conversion."""
    entries = [
        ("kind", DERIVATION_CONVERSION),
        ("name", derivation.name),
        ("description", derivation.description),
        *software_entries(derivation.software),
        ("startTime", derivation.start_time),
        ("endTime", derivation.end_time),
    ]
    entries += [("source", source) for source in derivation.sources]
    return entries


def licence_entries(licence: Optional[Licence]) -> Entries:
    """The licence map entries."""
    if licence is None:
        return []
    return [("url", licence.url), ("name", licence.name)]


def record_entries(record: Optional[IsaRecord]) -> Entries:
    """The ISA record map entries."""
    if record is None:
        return []
    return [("url", record.url), ("name", record.name), ("source", record.source)]


def correlation_entries(steps: list[CorrelationStep]) -> Entries:
    """The correlation map entries: each step's keys prefixed ``step<n>.``."""
    entries = []
    for number, step in enumerate(steps, start=1):
        prefix = f"step{number}."
        entries += [(prefix + key, value) for key, value in correlation_step_entries(step)]
    return entries


def correlation_step_entries(step: CorrelationStep) -> Entries:
    """The entries of one correlation step, without its prefix."""
    error = step.error or CorrelationError()
    entries = [
        ("name", step.name),
        ("method", step.method),
        *software_entries(step.software),
        *correlation_image_entries(step.images),
        ("landmarks", step.landmarks.reference() if step.landmarks else None),
        ("transform", step.transform.reference() if step.transform else None),
        ("errorName", error.name),
        ("error", error.value),
        ("errorUnit", error.unit),
        ("errorUnitCode", error.unit_code),
        ("startTime", step.start_time),
        ("endTime", step.end_time),
    ]
    return entries


def correlation_image_entries(images: list[CorrelationImage]) -> Entries:
    """One ``image.<role>`` entry per image; a repeated role repeats the key."""
    entries = []
    for image in images:
        role = image.role if image.role and PARAMETER_NAME_PATTERN.fullmatch(image.role) else None
        entries.append((f"image.{role}" if role else "image", image.reference()))
    return entries


def parameter_entries(parameters: Mapping[Any, Any]) -> tuple[Entries, int]:
    """The ``param.<name>`` entries and the number of parameters skipped.

    Nested sections are joined with dots (``param.<section>.<name>``). A
    parameter is skipped and counted when its name does not match
    ``PARAMETER_NAME_PATTERN``, repeats an earlier name (the first wins, e.g.
    ``model.type`` and ``model: {type: ...}``), or its value is nested too
    deeply to write as text.
    """
    entries, names, skipped = [], set(), 0
    for name, value in flattened_parameters(parameters):
        text = parameter_text(value)
        if not PARAMETER_NAME_PATTERN.fullmatch(name) or name in names or text is None:
            skipped += 1
            continue
        names.add(name)
        entries.append((f"param.{name}", text))
    return entries, skipped


def flattened_parameters(
    values: Mapping[Any, Any], prefix: str = ""
) -> Iterator[tuple[str, Any]]:
    """The leaf values of nested parameter sections, with dotted names.

    A section is descended into only while its name is shorter than
    ``PARAMETER_NAME_MAX_LENGTH``, which bounds the depth; beyond that it is
    one parameter, written as JSON (see :func:`parameter_text`).
    """
    for key, value in values.items():
        name = f"{prefix}{key}"
        is_section = isinstance(value, Mapping) and value
        if is_section and len(name) < PARAMETER_NAME_MAX_LENGTH:
            yield from flattened_parameters(value, f"{name}.")
        else:
            yield name, value


def parameter_text(value: Any) -> Optional[str]:
    """A parameter value as text: ISO dates, lowercase booleans, JSON lists.

    None for a list or section nested too deeply to write.
    """
    if isinstance(value, bool):
        return str(value).lower()
    if value is None:
        return ""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (str, int, float)):
        return str(value)
    try:
        return json.dumps(value, default=str, ensure_ascii=False)
    except RecursionError:
        return None


def storable_text(text: str) -> str:
    """*text* without NUL, and with each lone surrogate replaced by U+FFFD.

    OMERO stores map entries as PostgreSQL text in UTF-8, which holds neither.
    """
    return LONE_SURROGATES.sub("\ufffd", text.replace("\x00", ""))


def bounded_value(key: str, value: str) -> str:
    """*value*, or a truncation note if key and value exceed the entry limit."""
    size = len(value.encode("utf-8"))
    if len(key.encode("utf-8")) + size <= MAX_ANNOTATION_ENTRY_BYTES:
        return value
    return TRUNCATED_VALUE.format(size=size)


def annotation_pairs(entries: Entries, omitted: int = 0) -> AnnotationPairs:
    """The map of the stated *entries*, bounded; empty when none is stated.

    The map starts with ``schema``. Keys and values are made storable (see
    :func:`storable_text`) before they are bounded. Beyond ``MAX_ANNOTATION_KEYS`` keys, the
    last entries are left out and counted, with *omitted*, in ``omitted``.
    """
    stated = [
        (storable_text(key), storable_text(str(value)))
        for key, value in entries
        if value is not None
    ]
    if not stated:
        return []
    pairs = [("schema", str(IMAGE_METADATA_SCHEMA))]
    pairs += [(key, bounded_value(key, value)) for key, value in stated]
    if len(pairs) > MAX_ANNOTATION_KEYS - (1 if omitted else 0):
        kept = MAX_ANNOTATION_KEYS - 1
        omitted += len(pairs) - kept
        pairs = pairs[:kept]
    if omitted:
        pairs.append((OMITTED_KEY, str(omitted)))
    return pairs
