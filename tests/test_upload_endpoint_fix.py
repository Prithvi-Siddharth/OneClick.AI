from types import SimpleNamespace
from unittest.mock import patch
import pytest

@pytest.mark.parametrize("name", ["sample", "sample.csv"])
def test_upload_extension(client, name):
    with patch("app.routers.data_catalog.process_and_save_dataset") as process:
        process.return_value = SimpleNamespace(id=1, filename="sample.csv", row_count=1, file_size=3)
        response = client.post("/upload_dataset", data={"datasetFilename": name, "datasetDescription": "example"},
                    files={"dataset_file": ("sample.csv", b"x\n1", "text/csv")})
        assert response.status_code == 200, response.text
        assert process.call_args.kwargs["filename"] == "sample.csv"
