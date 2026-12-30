import io

import pytest

from gql.transport.file_upload import FileVar, extract_files


def test_extract_files_in_tuple():
    file_var = FileVar(io.BytesIO(b"content"), filename="file.txt")

    nulled_variables, files = extract_files({"files": (file_var,)})

    assert nulled_variables == {"files": [None]}
    assert files == {"variables.files.0": file_var}


def test_extract_files_raw_file_in_tuple_raises():
    with pytest.raises(TypeError, match="should be inside a FileVar"):
        extract_files({"files": (io.BytesIO(b"content"),)})
