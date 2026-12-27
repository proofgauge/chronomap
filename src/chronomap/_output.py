"""Keep previous exports intact until both the media and captions are ready."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory


def check_outputs(
    output: Path, inputs: tuple[Path, ...] = (), subtitle: Path | None = None
) -> None:
    seen = [(source, source.resolve()) for source in inputs]
    for target in (output, subtitle):
        if target is None:
            continue
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Choose a regular output file: {target}")
        resolved = target.resolve()
        for other, known in seen:
            if (
                resolved == known
                or known in resolved.parents
                or resolved in known.parents
                or (target.is_file() and other.is_file() and target.samefile(other))
            ):
                raise ValueError(f"Choose separate input and output files: {target} and {other}")
        seen.append((target, resolved))


def _prepare(target: Path, stack: ExitStack) -> Path:
    target.parent.mkdir(exist_ok=True, parents=True)
    folder = stack.enter_context(TemporaryDirectory(prefix=".chronomap-", dir=target.parent))
    return Path(folder) / target.name


def _validate(stage: Path, target: Path) -> None:
    if stage.is_symlink() or not stage.is_file() or not stage.stat().st_size:
        raise RuntimeError(f"No data produced for {target.name}")
    if target.is_file():
        stage.chmod(target.stat().st_mode & 0o777)


@contextmanager
def staged_files(
    destination: Path, subtitle: Path | None = None, *, inputs: tuple[Path, ...] = ()
) -> Iterator[tuple[Path, Path | None]]:
    destination = destination.absolute()
    subtitle = subtitle.absolute() if subtitle is not None else None
    inputs = tuple(path.absolute() for path in inputs)
    check_outputs(destination, inputs, subtitle)
    with ExitStack() as stack:
        stage = _prepare(destination, stack)
        captions = _prepare(subtitle, stack) if subtitle is not None else None
        yield stage, captions
        check_outputs(destination, inputs, subtitle)
        _validate(stage, destination)
        if subtitle is None or captions is None:
            stage.replace(destination)
            return

        _validate(captions, subtitle)
        # Each rename stays on its own filesystem. Restore the old SRT if
        # publishing the primary output fails after the caption rename.
        backup = None
        if subtitle.exists():
            backup = _prepare(subtitle, stack)
            copy2(subtitle, backup)
        captions.replace(subtitle)
        try:
            stage.replace(destination)
        except OSError:
            if backup is not None:
                backup.replace(subtitle)
            else:
                subtitle.unlink(missing_ok=True)
            raise


@contextmanager
def staged_output(destination: Path, *, inputs: tuple[Path, ...] = ()) -> Iterator[Path]:
    with staged_files(destination, inputs=inputs) as (stage, _):
        yield stage
