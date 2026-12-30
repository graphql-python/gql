import io
import os
from contextlib import ExitStack, contextmanager
from typing import Any, AsyncGenerator, Dict, Iterator, List, Optional, Tuple


class FileVar:
    def __init__(
        self,
        f: Any,  # str | io.IOBase | aiohttp.StreamReader | AsyncGenerator
        *,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
        streaming: bool = False,
        streaming_block_size: int = 64 * 1024,
    ):
        self.f = f
        self.filename = filename
        self.content_type = content_type
        self.streaming = streaming
        self.streaming_block_size = streaming_block_size

        self._file_opened: bool = False
        self._file_path: Optional[str] = None

    def open_file(
        self,
        transport_supports_streaming: bool = False,
    ) -> None:
        assert self._file_opened is False

        if self.filename is None:
            # By default we set the filename to the basename of the file.
            # The name of an opened file is not always a string
            # (it can be a file descriptor)
            name = self.f if isinstance(self.f, str) else getattr(self.f, "name", None)
            if isinstance(name, str):
                self.filename = os.path.basename(name)

        if self.streaming:
            assert (
                transport_supports_streaming
            ), "streaming not supported on this transport"
            self._make_file_streamer()
        else:
            if isinstance(self.f, str):
                self._file_path = self.f
                self.f = open(self._file_path, "rb")
                self._file_opened = True

    def close_file(self) -> None:
        if self._file_opened:
            assert isinstance(self.f, io.IOBase)
            self.f.close()
            self._file_opened = False

        if self._file_path is not None:
            # Restore the path so that the file can be opened again
            # if the same FileVar is reused (for example for a retry)
            self.f = self._file_path
            self._file_path = None

    def _make_file_streamer(self) -> None:
        assert isinstance(self.f, str), "streaming option needs a filepath str"

        import aiofiles

        async def file_sender(file_name):
            async with aiofiles.open(file_name, "rb") as f:
                while chunk := await f.read(self.streaming_block_size):
                    yield chunk

        self._file_path = self.f
        self.f = file_sender(self._file_path)


def open_files(
    filevars: List[FileVar],
    transport_supports_streaming: bool = False,
) -> None:

    opened: List[FileVar] = []
    try:
        for filevar in filevars:
            filevar.open_file(transport_supports_streaming=transport_supports_streaming)
            opened.append(filevar)
    except BaseException as error:
        close_files(opened, error=error)
        raise


def close_files(
    filevars: List[FileVar], *, error: Optional[BaseException] = None
) -> None:
    # Attempt every close, even if a previous file could not be closed.
    try:
        with ExitStack() as stack:
            for filevar in filevars:
                stack.callback(filevar.close_file)
    except Exception as close_error:
        if error is not None:
            # Preserve any original transport exception chained as the cause.
            # The context is set explicitly because PyPy does not replace
            # an existing context when an exception is raised again.
            error.__context__ = close_error
            raise error
        raise


FileUpload = Tuple[Dict, Dict[str, FileVar]]


@contextmanager
def prepare_file_upload(
    variables: Optional[Dict],
    *,
    enabled: bool,
    transport_supports_streaming: bool = False,
) -> Iterator[Optional[FileUpload]]:
    """Keep files open for one request, including multipart preparation."""
    if not enabled:
        yield None
        return

    assert variables is not None
    nulled_variables, files = extract_files(variables)
    # The same file can be used multiple times in the variables
    filevars = list(dict.fromkeys(files.values()))
    open_files(filevars, transport_supports_streaming)
    try:
        yield nulled_variables, files
    except BaseException as error:
        close_files(filevars, error=error)
        raise
    else:
        close_files(filevars)


def get_file_map(
    files: Dict[str, FileVar],
) -> Tuple[Dict[str, List[str]], Dict[str, FileVar]]:
    """Return the file map and the files to send for a multipart request,
    with the same keys in both.

    For :code:`{"variables.a": file1, "variables.b": file2, "variables.c": file1}`,
    the file map is :code:`{"0": ["variables.a", "variables.c"], "1": ["variables.b"]}`
    and the files are :code:`{"0": file1, "1": file2}`.
    """
    keys: Dict[FileVar, str] = {}
    file_map: Dict[str, List[str]] = {}

    for path, file_var in files.items():
        key = keys.setdefault(file_var, str(len(keys)))
        file_map.setdefault(key, []).append(path)

    return file_map, {key: file_var for file_var, key in keys.items()}


FILE_UPLOAD_DOCS = "https://gql.readthedocs.io/en/latest/usage/file_upload.html"


def extract_files(variables: Dict) -> FileUpload:
    """Extract the FileVar objects from the variables.

    :return: the variables with the files replaced by None, and the files by path
    :raises TypeError: if a file is not inside a FileVar
    """
    files: Dict[str, FileVar] = {}

    def recurse_extract(path, obj):
        """
        recursively traverse obj, doing a deepcopy, but
        replacing any FileVar objects with nulls and
        shunting the originals off to the side.
        """
        if isinstance(obj, (list, tuple)):
            # Tuples are valid variable values (they serialize as JSON
            # arrays), so files nested in them must be extracted too.
            nulled_list = []
            for key, value in enumerate(obj):
                value = recurse_extract(f"{path}.{key}", value)
                nulled_list.append(value)
            return nulled_list
        elif isinstance(obj, dict):
            nulled_dict = {}
            for key, value in obj.items():
                value = recurse_extract(f"{path}.{key}", value)
                nulled_dict[key] = value
            return nulled_dict
        elif isinstance(obj, FileVar):
            # extract obj from its parent and put it into files instead.
            files[path] = obj
            return None
        elif hasattr(obj, "read") or isinstance(obj, AsyncGenerator):
            # opened file, aiohttp StreamReader or async generator
            raise TypeError(
                f"The file in {path} should be inside a FileVar object, "
                f"not {type(obj).__name__}. See {FILE_UPLOAD_DOCS} for details."
            )
        else:
            # base case: pass through unchanged
            return obj

    nulled_variables = recurse_extract("variables", variables)

    return nulled_variables, files
